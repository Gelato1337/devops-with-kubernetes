# Istio service mesh in ambient mode (exercises 5.2, 5.3)

Istio runs on its own k3d cluster `mesh` (Traefik disabled, as Istio's k3d instructions say), next to the course's
main cluster `k3s-default`. Host ports: 9080 → 80 and 9443 → 443 of the cluster's load balancer.

Versions (December 2026): Istio **1.32.1** (`istioctl` 1.32.1), Gateway API CRDs **v1.7.0** (experimental channel),
Kiali v2.34.1 (Istio's sample addon), Prometheus chart `prometheus-community/prometheus` 31.0.2 with
`../monitoring/prom-values.yaml`.

## 5.2 Getting started with Istio

### Install

```sh
k3d cluster create mesh --api-port 6550 -p '9080:80@loadbalancer' -p '9443:443@loadbalancer' --agents 2 \
  --k3s-arg '--disable=traefik@server:*'
kubectl apply --server-side -f https://github.com/kubernetes-sigs/gateway-api/releases/download/v1.7.0/experimental-install.yaml
istioctl install --set profile=ambient --set values.global.platform=k3d \
  --set values.cni.cniBinDir=/var/lib/rancher/k3s/data/cni --skip-confirmation
kubectl get pods -n istio-system      # istiod, istio-cni-node x3, ztunnel x3

# Prometheus in the namespace monitoring (the material's setup), then Kiali reading from it
helm upgrade --install prom prometheus-community/prometheus --version 31.0.2 \
  --namespace monitoring --create-namespace --values ../monitoring/prom-values.yaml
kubectl apply -f kiali.yaml
```

- `values.global.platform=k3d` is what Istio's k3d page asks for. With k3s **1.35** (k3d 5.9's default) it is not
  enough: that setting installs the `istio-cni` plugin into `/bin` of the node, but this k3s version looks for CNI
  plugins in `/var/lib/rancher/k3s/data/cni`. ztunnel then hangs in `ContainerCreating` with
  `failed to find plugin "istio-cni" in path [/var/lib/rancher/k3s/data/cni]`; hence `values.cni.cniBinDir`.
  Fixing it with a second `istioctl install` on the same cluster does not work (the old CNI pod cannot be removed
  without the plugin); the cluster had to be created again.
- `kiali.yaml` is Istio 1.32.1's `samples/addons/kiali.yaml` with one added line, the Prometheus URL
  `http://prom-prometheus-server.monitoring:80` (instead of Istio's own sample Prometheus).

### The Bookinfo sample (Istio's ambient "Getting started", steps up to "Clean up")

Run from the unpacked Istio release (`istio-1.32.1/`):

```sh
kubectl apply -f samples/bookinfo/platform/kube/bookinfo.yaml -f samples/bookinfo/platform/kube/bookinfo-versions.yaml
kubectl apply -f samples/bookinfo/gateway-api/bookinfo-gateway.yaml
kubectl annotate gateway bookinfo-gateway networking.istio.io/service-type=ClusterIP --namespace=default
kubectl port-forward svc/bookinfo-gateway-istio 8080:80        # http://localhost:8080/productpage
kubectl label namespace default istio.io/dataplane-mode=ambient # the namespace joins the mesh (no restarts)
istioctl dashboard kiali                                        # Kiali UI; send traffic:
for i in $(seq 1 100); do curl -sSI -o /dev/null http://localhost:8080/productpage; done
# authorization policies, the waypoint and the 90/10 split of reviews: commands as on the Istio pages
```

Results on the `mesh` cluster:
- `istioctl ztunnel-config workloads`: the Bookinfo pods have protocol `HBONE` (mTLS through ztunnel) after the
  namespace label; nothing was restarted and no sidecars were added.
- Kiali's graph (namespace `default`, versioned app graph): gateway → productpage (HTTP) and the TCP edges
  productpage → details, reviews v1/v2/v3, reviews v2/v3 → ratings.
- L4 policy (only the gateway may reach productpage): `kubectl exec deploy/curl -- curl productpage:9080` failed
  (exit 56). After the waypoint and the L7 policy: `DELETE` from curl → `RBAC: access denied`, `GET` from
  reviews-v1 → `RBAC: access denied`, `GET` from curl → `Simple Bookstore App`.
- 90/10 HTTPRoute on the `reviews` Service: 100 product pages → 90 from reviews-v1, 10 from reviews-v2.
