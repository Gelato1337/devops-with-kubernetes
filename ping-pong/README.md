# Ping-pong

- `GET /` answers `pong N`, where N counts the earlier requests (`pong 0` first). Until 3.3 this was at
  `/pingpong`; since 3.4 the app serves at its root and the cluster's HTTPRoute rewrites the public `/pingpong` to `/`.
- `GET /pings` returns the current count as JSON, `{"pongs": N}`, without increasing it. The Log output app calls
  this endpoint over HTTP (`http://ping-pong-svc:2345/pings`, found through the cluster DNS).
- `GET /healthz` answers `ok` (200) only while the database can be reached and the counter read, otherwise 500
  (since 4.1). It is the **readiness probe** of the local Deployment, and on GKE the load balancer's health check
  (see `manifests/gke/healthcheck.yaml`). In 3.2–3.3 `GET /` answered `ok` (a GKE load balancer health-checks `/` by
  default).

**Local k3d (since 4.1):** the local manifests run the image `ping-pong:4.1` (game at `/`). The local Traefik Ingress
strips the `/pingpong` prefix with a Traefik `Middleware` (`../log_output/manifests/ingress.yaml`), the same effect
as the URL rewrite on GKE. Until 4.1 the local manifests ran `ping-pong:2.7` (game at `/pingpong`).

**Serverless (5.7):** on the separate k3d cluster `knative`, Ping-pong runs as a Knative Service
(`../serverless/log-output/ping-pong-ksvc.yaml`, same image as `dev.local/ping-pong:4.1`), scaled to zero when idle.
See `../serverless/README.md`.

The count is kept in a Postgres database (table `pingpong`, one row), so it survives restarts. Each request runs one
atomic `UPDATE ... RETURNING`, so parallel requests never get the same number. On startup the HTTP server starts at
once, and a background thread waits until the database accepts connections, then creates the table if it is missing.

## Readiness probe (4.1)

`manifests/deployment.yaml` has a `readinessProbe` (`GET /healthz` every 5 s). While Postgres is missing, the pod runs
but is `0/1` READY, so the Service sends it no traffic. When the database comes up, the probe passes and the pod
becomes `1/1` by itself. There is no livenessProbe: restarting Ping-pong would not bring the database back.

```sh
kubectl delete -n exercises statefulset/postgres-ss deploy/ping-pong-dep deploy/log-output-dep   # the PVC (data) stays
kubectl apply -f manifests/deployment.yaml -f manifests/service.yaml -f ../log_output/manifests/   # (tag 4.1; since
#   4.4 the file is manifests/rollout.yaml + manifests/analysistemplate.yaml)
kubectl get po -n exercises          # log-output 1/2, ping-pong 0/1
kubectl apply -f manifests/postgres.yaml
kubectl get po -n exercises -w       # after ~10 s: log-output 2/2, ping-pong 1/1
```

Configuration (env): `PORT` (default 3000) and the standard Postgres client variables `PGHOST`, `PGPORT`, `PGUSER`,
`PGDATABASE`, `PGPASSWORD`, which psycopg reads by itself.

## Canary releases with Argo Rollouts (4.4)

Since 4.4 Ping-pong is not a Deployment but an Argo Rollouts **Rollout** (`manifests/rollout.yaml`) with a canary
strategy: on an update, 1 of the 2 pods gets the new version (`setWeight: 50`), then the **AnalysisTemplate**
`cpu-usage` (`manifests/analysistemplate.yaml`) asks Prometheus every 30 s, 10 times (5 minutes):

```promql
scalar(sum(rate(container_cpu_usage_seconds_total{namespace="exercises", container!="", container!="POD"}[2m])))
```

= CPU cores used by all containers of the namespace. The analysis succeeds while the result is `< 0.1` (100m; the
namespace idles at ~0.01–0.02). The first measurement over the limit fails the analysis (`failureLimit: 0`), and the
rollout is **aborted**: the canary pod is removed and the old version keeps running. After a successful analysis the
rest of the pods are updated.

Prometheus is the one of `../monitoring` (`prom-prometheus-server.monitoring`); the Argo Rollouts controller and the
kubectl plugin are installed as in the material:

```sh
kubectl create namespace argo-rollouts
kubectl apply --server-side -n argo-rollouts -f https://github.com/argoproj/argo-rollouts/releases/download/v1.10.2/install.yaml
# kubectl plugin: kubectl-argo-rollouts-darwin-arm64 from the same release, saved as kubectl-argo-rollouts on PATH
kubectl delete -n exercises deploy/ping-pong-dep       # the old Deployment, if it is still there
kubectl apply -f manifests/analysistemplate.yaml -f manifests/rollout.yaml
```

Test (an "update" = a new image tag; `ping-pong:4.4` is the same image as 4.1 with another tag):

```sh
docker tag ping-pong:4.1 ping-pong:4.4 && k3d image import ping-pong:4.4 -c k3s-default
kubectl argo rollouts set image ping-pong-rollout -n exercises ping-pong=ping-pong:4.4
kubectl argo rollouts get rollout ping-pong-rollout -n exercises -w    # canary + AnalysisRun, ~5.5 min to Healthy
# limit too low: the update must not go through
kubectl patch analysistemplate cpu-usage -n exercises --type json \
  -p '[{"op":"replace","path":"/spec/metrics/0/successCondition","value":"result < 0.001"}]'
kubectl argo rollouts set image ping-pong-rollout -n exercises ping-pong=ping-pong:4.1
kubectl argo rollouts get rollout ping-pong-rollout -n exercises -w    # AnalysisRun Failed -> Degraded, stable kept
kubectl get analysisrun -n exercises
kubectl apply -f manifests/analysistemplate.yaml       # back to 0.1
kubectl argo rollouts retry rollout ping-pong-rollout -n exercises   # try the aborted update again
```

## Manifests

All in the namespace `exercises`.

| File | What |
|---|---|
| `manifests/postgres.yaml` | headless Service `postgres-svc` + StatefulSet `postgres-ss` (1 replica, `postgres:18.7-alpine`, 100 Mi volume from k3s' `local-path` class through `volumeClaimTemplates`) |
| `manifests/rollout.yaml` | Ping-pong as an Argo Rollouts `Rollout` (canary, 2 replicas; was `deployment.yaml` until 4.3); `PG*` env, password from the Secret, readiness probe on `/healthz` |
| `manifests/analysistemplate.yaml` | `AnalysisTemplate` `cpu-usage`: the canary check, CPU usage of the namespace from Prometheus (4.4) |
| `manifests/service.yaml` | ClusterIP `ping-pong-svc`, port 2345 -> 3000 |
| `secrets/postgres-secret.enc.yaml` | Secret `ping-pong-postgres` (`POSTGRES_PASSWORD`), **encrypted with SOPS + age** |

The Secret is kept outside `manifests/` because `kubectl apply -f manifests/` cannot apply the encrypted file; it
is decrypted and piped to kubectl instead. Only the holder of the age private key can decrypt it.

## Deploy to the k3d cluster

```sh
kubectl create namespace exercises      # once
export SOPS_AGE_KEY_FILE=/path/to/key.txt   # the age private key, never in this repo
sops --decrypt secrets/postgres-secret.enc.yaml | kubectl apply -f -
docker build -t ping-pong:4.1 .
k3d image import ping-pong:4.1 -c k3s-default
kubectl apply -f manifests/
kubectl get pods,pvc -n exercises
```

The app has no Ingress of its own: it shares the Ingress of the Log output app
(`../log_output/manifests/ingress.yaml`), which routes `/pingpong` here and `/` to Log output.

```sh
kubectl apply -f ../log_output/manifests/ingress.yaml
curl localhost:8081/pingpong
```

Look at the database (the `postgres` image trusts local connections inside its own container):

```sh
kubectl exec -n exercises postgres-ss-0 -- psql -U postgres -c 'SELECT * FROM pingpong;'
```

Calling the Service from inside the cluster with a throwaway debugging pod:

```sh
kubectl run -n exercises -i --rm --restart=Never --image busybox:1.37 bb -- wget -qO - http://ping-pong-svc:2345/pings
```

## Deploy to GKE (chapter 4)

The GKE versions of the manifests are in `manifests/gke/`, separate from the local ones, so `kubectl apply -f
manifests/` (not recursive, it skips the subfolder) still deploys the k3d version unchanged. Differences:

| File | Local (`manifests/`) | GKE (`manifests/gke/`) |
|---|---|---|
| `deployment.yaml` | image `ping-pong:4.1` (2.7 before 4.1), imported with `k3d image import` | image `ping-pong:3.4` (game at `/`, `/healthz`), built for amd64 and pulled from Artifact Registry |
| `healthcheck.yaml` | | GKE `HealthCheckPolicy`: the load balancer checks `/healthz`, not `/` (which would count as a ping) |
| `postgres.yaml` | `storageClassName: local-path` (k3s) | no storage class: GKE's default class creates a Compute Engine persistent disk |
| `service.yaml` | ClusterIP, reached through the shared Ingress | ClusterIP, reached through the shared Gateway in `../log_output/manifests/gke/` (3.3) |

In 3.1 the GKE `service.yaml` was `type: LoadBalancer` (port 80), which gives the Service its own L4 load balancer
and external IP (`curl http://<EXTERNAL-IP>/pingpong`); see the tag `3.1`. In 3.2 it was NodePort, behind a GKE Ingress (tag `3.2`).

The images are built for `linux/amd64` (GKE nodes) on an arm64 Mac and pushed to the Artifact Registry repository
`europe-north1-docker.pkg.dev/<project>/dwk`:

```sh
R=europe-north1-docker.pkg.dev/<project>/dwk
gcloud auth configure-docker europe-north1-docker.pkg.dev       # once
docker buildx build --platform linux/amd64 --load -t $R/ping-pong:3.4 .
docker push $R/ping-pong:3.4
```

The nodes pull as the project's default Compute Engine service account, which in new projects has no roles, so the
first pull failed with `403 Forbidden`. It was given read access to this one repository:

```sh
gcloud artifacts repositories add-iam-policy-binding dwk --location=europe-north1 \
  --member=serviceAccount:<project number>-compute@developer.gserviceaccount.com --role=roles/artifactregistry.reader
```

Deploy (the current kubectl context must be the GKE cluster: `kubectl config current-context`):

```sh
kubectl create namespace exercises
sops --decrypt secrets/postgres-secret.enc.yaml | kubectl apply -f -
kubectl apply -f manifests/gke/ -f ../log_output/manifests/gke/   # the Gateway API must be enabled, see Log output
kubectl get gateway -n exercises --watch     # wait for ADDRESS, then a few minutes more
curl http://<ADDRESS>/pingpong               # pong 0, pong 1, ...
```

Without `healthcheck.yaml`, the count rose by about 12 a minute with nobody calling the app: the load balancer's
health checkers ask `GET /` every 15 s, from several places. Check which path the health check uses with
`gcloud compute health-checks list`.

The 100 Mi claim gets a 1 GB disk (the smallest Compute Engine persistent disk). The disk is deleted with the claim
(reclaim policy `Delete`), but **not** when the cluster is deleted: delete the namespace (or the PVC) first, or remove
the leftover disk with `gcloud compute disks delete`.

## Making a new encrypted Secret

```sh
age-keygen -o key.txt                         # once; keep key.txt out of git
cat > /tmp/secret.yaml <<'YAML'               # plaintext only outside the repo
apiVersion: v1
kind: Secret
metadata:
  namespace: exercises
  name: ping-pong-postgres
data:
  POSTGRES_PASSWORD: <base64 of the password>
YAML
sops --encrypt --age <public key age1...> --encrypted-regex '^(data|stringData)$' /tmp/secret.yaml \
  > secrets/postgres-secret.enc.yaml
rm /tmp/secret.yaml
```
