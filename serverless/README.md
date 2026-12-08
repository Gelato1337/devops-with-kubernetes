# Knative Serving on k3d (exercises 5.6, 5.7)

Knative runs on its own k3d cluster `knative` (Traefik disabled, as the material says), next to the course's main
cluster `k3s-default`. Host ports: **9081** → 80 of the cluster's load balancer (Kourier), 9082 → nodePort 30080 (the
material uses 8081/8082, which `k3s-default` already holds).

Versions (December 2026): Knative Serving **knative-v1.24.1**, Kourier **knative-v1.24.2**, k3s **v1.35.5**.

## 5.6 Trying serverless

### Install

```sh
k3d cluster create knative --port 9082:30080@agent:0 -p 9081:80@loadbalancer --agents 2 \
  --k3s-arg "--disable=traefik@server:0" --image rancher/k3s:v1.35.5-k3s1
kubectl apply -f https://github.com/knative/serving/releases/download/knative-v1.24.1/serving-crds.yaml
kubectl apply -f https://github.com/knative/serving/releases/download/knative-v1.24.1/serving-core.yaml
kubectl apply -f https://github.com/knative-extensions/net-kourier/releases/download/knative-v1.24.2/kourier.yaml
kubectl patch configmap/config-network --namespace knative-serving --type merge \
  --patch '{"data":{"ingress-class":"kourier.ingress.networking.knative.dev"}}'
kubectl get pods -n knative-serving   # activator, autoscaler, controller, net-kourier-controller, webhook: Running
kubectl apply -f https://github.com/knative/serving/releases/download/knative-v1.24.1/serving-default-domain.yaml  # sslip.io
```

**The crash the material mentions:** with the material's `--image rancher/k3s:v1.34.1-k3s1`, `controller`,
`webhook` and `net-kourier-controller` went into `CrashLoopBackOff`. Their logs said:
`kubernetes version "1.34.1+k3s1" is not compatible, need at least "1.35.0-0" (this can be overridden with the env
var "KUBERNETES_MIN_VERSION")`. Knative 1.24 needs Kubernetes 1.35, so the cluster was created again with
`rancher/k3s:v1.35.5-k3s1` (instead of overriding the check with `KUBERNETES_MIN_VERSION` on an unsupported version).

### The getting-started examples

`hello.yaml` (first Service), `hello-knative.yaml` (a new Revision), `hello-split.yaml` (50/50 between Revisions):

```sh
kubectl apply -f hello.yaml
kubectl get ksvc                     # URL http://hello.default.172.19.0.3.sslip.io
curl -H "Host: hello.default.172.19.0.3.sslip.io" http://localhost:9081      # Hello World!

kubectl get pod -l serving.knative.dev/service=hello -w   # autoscaling: the pod goes away when idle, comes back on a request

kubectl apply -f hello-knative.yaml  # Revision hello-00002 gets all traffic: Hello Knative!
kubectl get revisions
kubectl apply -f hello-split.yaml    # 50 % hello-00002, 50 % hello-00001
for i in $(seq 1 100); do curl -s -H "Host: hello.default.172.19.0.3.sslip.io" http://localhost:9081; done | sort | uniq -c
```

Results:
- `curl` → `Hello World!`; the pod is `2/2` (the app + Knative's `queue-proxy` sidecar).
- **Scale to zero**: 89 s after the last request no pod was left; the next request started one and was answered in
  about 2 s (cold start; the activator holds the request until the pod is ready).
- **Revisions**: `hello-00001` (TARGET=World), `hello-00002` (TARGET=Knative). With the split, 100 requests → 57
  `Hello Knative!`, 43 `Hello World!`; `status.traffic`: hello-00002 50 %, hello-00001 50 %.

## 5.7 Deploy to serverless: Ping-pong as a Knative Service

`log-output/` is a Kustomize configuration for the `knative` cluster. It takes Log output as ArgoCD deploys it on
`k3s-default` (`../log_output`, GHCR images) and changes it:

- `ping-pong-ksvc.yaml`: Ping-pong as a Knative `Service` (same image and Postgres settings as the Rollout in
  `../ping-pong/manifests/rollout.yaml`; Knative sets `PORT` itself). Knative scales it with the requests and down
  to zero; the count stays in Postgres (`../ping-pong/manifests/postgres.yaml`, applied as is).
- The reader calls `http://ping-pong.exercises.svc.cluster.local/pings` (the full DNS name, as the material's tip
  says).
- The reader has **no readiness probe** here: the probe (4.1) asks Ping-pong for the count every 5 s, so Ping-pong
  would never scale to zero.
- No Traefik on this cluster: the Ingress and its Middleware are removed and `log-output-svc` is a NodePort (30080),
  which k3d maps to http://localhost:9082/.
- The image is tagged `dev.local/ping-pong:4.1`: Knative resolves image tags to digests by asking the registry,
  which fails for an image that exists only in the k3d nodes; `dev.local` is one of the registries it skips.

```sh
docker tag ping-pong:4.1 dev.local/ping-pong:4.1 && k3d image import dev.local/ping-pong:4.1 -c knative
export SOPS_AGE_KEY_FILE=/Users/laatojoo/coding/devops-k8s/keys/key.txt
kubectl apply -k serverless/log-output
sops --decrypt ping-pong/secrets/postgres-secret.enc.yaml | kubectl apply -f -
kubectl apply -f ping-pong/manifests/postgres.yaml

kubectl get ksvc -n exercises        # ping-pong  http://ping-pong.exercises.172.19.0.3.sslip.io  READY True
curl -H "Host: ping-pong.exercises.172.19.0.3.sslip.io" http://localhost:9081/       # pong N (the game)
curl http://localhost:9082/          # Log output: ... Ping / Pongs: N
kubectl get pods -n exercises -w     # the ping-pong-00001-deployment-... pod goes away when idle
```

The address `ping-pong.exercises.172.19.0.3.sslip.io` resolves to the cluster's Docker network, which the Mac
cannot reach (Colima), hence `curl -H "Host: ..."` against the k3d load balancer port 9081. The material's tip
(an HTTPRoute that rewrites `/pingpong` to this host name) needs a Gateway API implementation in the cluster, which
this cluster does not have (Traefik is disabled, Kourier only routes Knative Services).

Results: `pong 0`, `pong 1`, `/pings` → `{"pongs": 2}`; Log output showed `Ping / Pongs: 2`. 94 s after the last
request there was no Ping-pong pod (only Log output and Postgres); the next Log output request started one and was
answered in about 2 s with the count still `2`.
