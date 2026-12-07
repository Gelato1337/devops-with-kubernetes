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

## Exercise 4.3: pods created by StatefulSets

Prometheus UI through the Service (as the exercise asks):

```sh
kubectl -n monitoring get svc prom-prometheus-server                 # ClusterIP, port 80
kubectl port-forward svc/prom-prometheus-server -n monitoring 9090:80   # open http://localhost:9090, Ctrl+C after
```

The query: number of pods in a namespace that were created by a StatefulSet. `kube_pod_info` (from
kube-state-metrics) has one series per pod with the labels `namespace` and `created_by_kind` (`ReplicaSet`,
`StatefulSet`, `DaemonSet`, `Job`, ...), so filter on both and count the series:

```promql
count(kube_pod_info{namespace="prometheus", created_by_kind="StatefulSet"})
```

In the material's setup (kube-prometheus-stack in the namespace `prometheus`) this gives **3**. Here the stack is in
the namespace `monitoring` and installed from the `prometheus` chart, whose Prometheus server is a Deployment, so the
only StatefulSet pod there is `loki-0`:

```promql
count(kube_pod_info{namespace="monitoring", created_by_kind="StatefulSet"})     # 1 (loki-0)
count by (namespace) (kube_pod_info{created_by_kind="StatefulSet"})             # monitoring 1, exercises 1, project 1
```

`prometheus-statefulset-pods.png`: both queries in the Prometheus UI (headless Chrome screenshot through the
port-forward, 2026-12-08).

![The two queries in the Prometheus UI](prometheus-statefulset-pods.png)

The same from the command line (Prometheus' HTTP API, through the same port-forward):

```sh
curl -s --get localhost:9090/api/v1/query \
  --data-urlencode 'query=count(kube_pod_info{namespace="monitoring", created_by_kind="StatefulSet"})'
```

## Remove

```sh
helm uninstall grafana k8smon loki prom -n monitoring
kubectl delete namespace monitoring     # also deletes the Prometheus and Loki volumes
```
