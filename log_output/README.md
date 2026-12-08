# Log output

Two containers in one pod, sharing an `emptyDir` volume mounted at `/usr/src/app/files`:

- `writer/` generates a random string (UUID) on startup and appends `<timestamp>: <random string>` to
  `files/log.txt` every 5 seconds (and prints the same line to stdout).
- `reader/` serves at `GET /` the content of `information.txt` and the env variable `MESSAGE` (both from the ConfigMap
  `log-output-config`), the latest line of that file, and the Ping-pong request count, which it asks from the
  Ping-pong app over HTTP (`PINGPONG_URL`, default `http://ping-pong-svc:2345/pings`), e.g.

  ```
  file content: this text is from file
  env variable: MESSAGE=hello world
  2026-12-07T20:26:25.357Z: 9ca03d5e-e63f-44ec-a40d-4a2c49fd5eb8.
  Ping / Pongs: 3
  ```

  Port from env `PORT` (default 3000). Since 5.3, when `GREETER_URL` is set (only in the service mesh setup,
  `../service-mesh/`), a last line `greetings: <answer of the greeter>` is added.

  `GET /healthz` answers 200 only when the count can be fetched from Ping-pong, otherwise 500 (4.1).

## Readiness probe (4.1)

The reader container has a `readinessProbe` on `/healthz` (every 5 s); the writer has none. Ping-pong is ready only
with a working database, so without Postgres the chain is: Ping-pong `0/1` → `ping-pong-svc` has no endpoints → the
reader's probe fails → Log output `1/2`. When the database is applied, both become ready by themselves (`2/2`, `1/1`)
in about 10 s. The test is in `../ping-pong/README.md`.

## Build

```sh
docker build -t log-output-writer:1.10 writer/
docker build -t log-output-reader:4.1 reader/
```

## Deploy to the k3d cluster by hand (before 4.7)

There is no registry in this setup, so the images are imported straight into the k3d nodes.
On a real setup the images would be pushed to Docker Hub (`docker push <user>/log-output-writer:1.10`, ...) and the
manifest would refer to them by that name.

The cluster is created with `k3d cluster create --port 8082:30080@agent:0 -p 8081:80@loadbalancer --agents 2`
(host port 8081 goes to the Traefik ingress controller).

All objects are in the namespace `exercises` (set in each manifest's `metadata.namespace`), shared with Ping-pong.

```sh
kubectl create namespace exercises      # once
k3d image import log-output-writer:1.10 log-output-reader:4.1 -c k3s-default
kubectl apply -f manifests/
kubectl apply -f ../ping-pong/manifests/
kubectl get all,ing -n exercises
kubectl logs -f -n exercises deployment/log-output-dep -c writer   # pick the container with -c
curl localhost:8081/pingpong
curl localhost:8081    # through the Ingress
```

Manifests: `configmap.yaml` (`log-output-config`: the file `information.txt` and the value `MESSAGE`),
`deployment.yaml` (mounts `information.txt` at `/usr/src/app/config/`, sets `MESSAGE` with `configMapKeyRef`),
`service.yaml` (ClusterIP, port 2345 -> 3000 of the reader), `ingress.yaml`.
The Ingress is shared with the Ping-pong app (`../ping-pong`): `/pingpong` goes to `ping-pong-svc`, everything else
to `log-output-svc`. Since 4.1 the same file has a Traefik `Middleware` that strips the `/pingpong` prefix, because
Ping-pong serves at its root since 3.4.

## GitOps with ArgoCD (4.7)

Since 4.7 Log output is deployed by **ArgoCD** running in the k3d cluster, which pulls its state from this
repository. Nobody (and no CI) runs `kubectl apply` for it any more:

1. A push to `main` that changes `writer/` or `reader/` starts the workflow `../.github/workflows/log-output.yaml`:
   it builds both images for amd64 + arm64, pushes them to GitHub Container Registry
   (`ghcr.io/gelato1337/log-output-writer:<commit sha>`, `...-reader:<commit sha>`; public, like the repository),
   runs `kustomize edit set image` and commits the new tags to `kustomization.yaml` ("Release log output <sha>").
2. ArgoCD polls the repository (every 3 minutes), sees that `log_output/` on `main` changed, and syncs: it runs
   `kustomize build log_output` and applies the result to the namespace `exercises`.
3. A change to the manifests only (e.g. the ConfigMap) needs no new image: ArgoCD applies it directly.

| File | What |
|---|---|
| `kustomization.yaml` | the four manifests + the namespace + the images (tags written by the workflow) |
| `argocd-application.yaml` | the ArgoCD `Application` `log-output`: repo, path `log_output`, branch `main`, automated sync with prune and self-heal |
| `../.github/workflows/log-output.yaml` | build, push, commit the tags (permissions: `contents: write`, `packages: write`, only the built-in `GITHUB_TOKEN`) |

The workflow never touches the cluster (a pull deployment): the cluster can be a laptop that GitHub cannot reach.
The `GITHUB_TOKEN` push of the tag commit does not start another workflow run, so there is no loop.

Install ArgoCD and the Application once:

```sh
kubectl create namespace argocd
kubectl apply -n argocd --server-side --force-conflicts \
  -f https://raw.githubusercontent.com/argoproj/argo-cd/v3.6.4/manifests/install.yaml
kubectl apply -n argocd -f argocd-application.yaml
kubectl get application -n argocd                     # log-output  Synced  Healthy
```

ArgoCD's web UI (the material uses a LoadBalancer Service; on k3d that would fight Traefik for ports 80/443, so use a
port-forward):

```sh
kubectl get secret -n argocd argocd-initial-admin-secret -o jsonpath='{.data.password}' | base64 -d; echo
kubectl port-forward svc/argocd-server -n argocd 8080:443   # https://localhost:8080, user admin; Ctrl+C after
```

Without waiting for the 3-minute poll:
`kubectl annotate application log-output -n argocd argocd.argoproj.io/refresh=normal --overwrite`.

## Deploy to GKE (chapter 4)

The GKE versions of the manifests are in `manifests/gke/`, separate from the local ones, so `kubectl apply -f
manifests/` (not recursive, it skips the subfolder) still deploys the k3d version unchanged. Differences:

| File | Local (`manifests/`) | GKE (`manifests/gke/`) |
|---|---|---|
| `deployment.yaml` | images imported with `k3d image import` | the same images built for amd64 and pulled from Artifact Registry |
| `service.yaml` | ClusterIP | ClusterIP (was NodePort with the Ingress in 3.2) |
| `ingress.yaml` | Traefik (k3s) | replaced by `gateway.yaml` + `route.yaml` (3.3) |
| `gateway.yaml` | | Gateway `exercises-gateway`, class `gke-l7-global-external-managed`, HTTP port 80 |
| `route.yaml` | | HTTPRoute: `/pingpong` to `ping-pong-svc` with the prefix rewritten to `/` (3.4), `/` to `log-output-svc` |
| `configmap.yaml` | | identical |

History: in 3.2 the GKE folder had `ingress.yaml` (same rules as the local one; GKE's Ingress controller builds a
Google Cloud L7 HTTP load balancer from it) and NodePort Services; see the tag `3.2`.

The Gateway API must be enabled on the cluster once (it is not on by default):

```sh
gcloud container clusters update dwk-cluster --location=europe-north1-b --gateway-api=standard
kubectl get gatewayclass
```

```sh
R=europe-north1-docker.pkg.dev/<project>/dwk
docker buildx build --platform linux/amd64 --load -t $R/log-output-writer:1.10 writer/
docker buildx build --platform linux/amd64 --load -t $R/log-output-reader:2.5 reader/
docker push $R/log-output-writer:1.10; docker push $R/log-output-reader:2.5
kubectl create namespace exercises      # once (Ping-pong's README has the Secret and Artifact Registry steps)
kubectl apply -f manifests/gke/ -f ../ping-pong/manifests/gke/
kubectl get gateway -n exercises --watch     # ADDRESS, then PROGRAMMED True; 404/502 for a few minutes more
curl http://<ADDRESS>/            # Log output
curl http://<ADDRESS>/pingpong    # Ping-pong
```

The load balancer's health check asks `GET /` from every backend and only sends traffic to those answering 200.
Log output does at `/`. Ping-pong serves the game at `/` since 3.4, so its health check is moved to `/healthz` with a
`HealthCheckPolicy` (`../ping-pong/manifests/gke/healthcheck.yaml`).
