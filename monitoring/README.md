# Monitoring: Prometheus, Loki, Alloy, Grafana

Helm values for the monitoring stack of the course material (chapter 3, "Monitoring"), all in the namespace
`monitoring`. Chart versions used (December 2026):

| Release | Chart | Version | Values |
|---|---|---|---|
| `prom` | `prometheus-community/prometheus` | 31.0.2 | `prom-values.yaml` |
| `loki` | `grafana/loki` | 7.7.0 | `loki-values.yaml` |
| `k8smon` | `grafana/k8s-monitoring` | 4.6.2 | `k8smon-values.yaml` |
| `grafana` | `grafana/grafana` | 10.5.15 | `grafana-values.yaml` |

Differences from the material's values (each marked `(added)` / `(changed)` in the files):

- **Prometheus**: the Pushgateway key is `prometheus-pushgateway:` in chart 31 (the material's `pushgateway:` is
  ignored); 2-day retention and a 2 Gi volume; node-exporter does not mount the node's `/` (fails on k3d).
- **Loki**: the memcached chunk and result caches, the canary and the test pod are switched off. The chunk cache alone
  requests 8 GB of memory by default and could not be scheduled on a 6 GB machine. 2 Gi volume.
- **Grafana**: no `adminPassword: admin` (this repository is public); the chart generates a random one.

With these settings the whole stack used about 1 GB of memory on the k3d cluster.

## Install

```sh
helm repo add prometheus-community https://prometheus-community.github.io/helm-charts
helm repo add grafana https://grafana.github.io/helm-charts
helm repo update

# order matters: storage first (Prometheus, Loki), then the log collector, then Grafana
helm upgrade --install prom prometheus-community/prometheus --version 31.0.2 \
  --namespace monitoring --create-namespace --values prom-values.yaml
helm upgrade --install loki grafana/loki --version 7.7.0 --namespace monitoring --values loki-values.yaml
helm upgrade --install k8smon grafana/k8s-monitoring --version 4.6.2 --namespace monitoring --values k8smon-values.yaml
helm upgrade --install grafana grafana/grafana --version 10.5.15 --namespace monitoring --values grafana-values.yaml

helm list -n monitoring
kubectl get pods -n monitoring
```

## Use

```sh
kubectl get secret -n monitoring grafana -o jsonpath='{.data.admin-password}' | base64 -d; echo   # password
kubectl port-forward -n monitoring svc/grafana 3000:80     # stop with Ctrl+C when done
# open http://localhost:3000, user admin, then Explore
```

- Prometheus: `count by (namespace) (kube_pod_info)`
- Loki, the todos the backend refused (exercise 2.10):
  `{namespace="project", container="todo-backend"} | logfmt | reason="too_long"`
- Loki, every todo sent to the backend: `{namespace="project", container="todo-backend"} |~ "todo_(created|rejected)"`

## Remove

```sh
helm uninstall grafana k8smon loki prom -n monitoring
kubectl delete namespace monitoring     # also deletes the Prometheus and Loki volumes
```
