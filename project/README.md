# The project on GKE (Kustomize)

The whole course project (todo app, todo backend, its Postgres, the hourly Wikipedia CronJob) as one Kustomize
configuration for Google Kubernetes Engine. The code and the local (k3d) manifests stay in `../todo_app`,
`../todo_backend` and `../todo_cronjob`; this folder only holds the GKE version of the manifests.

| File | What |
|---|---|
| `kustomization.yaml` | which manifests belong to the project, the namespace (`project`) and the images |
| `manifests/todo-app-*.yaml` | todo app: ConfigMap, Deployment, image-cache PVC, `LoadBalancer` Service (port 80) |
| `manifests/todo-backend-*.yaml` | todo backend: ConfigMap, Deployment, ClusterIP Service |
| `manifests/postgres.yaml` | Postgres StatefulSet + headless Service (1 Gi persistent disk) |
| `manifests/wiki-todo-*.yaml` | the hourly CronJob and its ConfigMap |

Differences from the local manifests: no `namespace:` in the files (Kustomize sets it), the deployments name only
`todo-app`, `todo-backend` and `wiki-todo` as their image and `kustomization.yaml` replaces them with the amd64 images
in Artifact Registry, the volumes use GKE's default storage class (`standard-rwo`, a persistent disk), and the todo
app is exposed with a `LoadBalancer` Service instead of an Ingress.

The Secret `todo-postgres` (the database password) is not part of the kustomization: it is applied from the
SOPS-encrypted file in `../todo_backend/secrets/`.

## Deploy

```sh
kubectl create namespace project
sops --decrypt ../todo_backend/secrets/postgres-secret.enc.yaml | kubectl apply -f -
kubectl kustomize .          # what would be applied
kubectl apply -k .
kubectl get svc -n project todo-app-svc --watch    # EXTERNAL-IP after about a minute
```

Then open `http://<EXTERNAL-IP>/`.

## Automatic deployment (GitHub Actions)

`../.github/workflows/project.yaml` runs on every push to a branch that changes the project (`todo_app/`,
`todo_backend/`, `todo_cronjob/`, `project/` or the workflow itself). It

1. logs in to Google Cloud with Workload Identity Federation (no key: GitHub's OIDC token is exchanged for a short
   token of the service account `github-actions-sa`),
2. builds the three images and pushes them to Artifact Registry, tagged `<branch>-<commit sha>`,
3. runs `kustomize edit set image ...` so the kustomization points at the new images, and
   `kustomize build . | kubectl apply -f -`,
4. waits for the rollouts (`kubectl rollout status`).

The repository secrets it needs: `GKE_PROJECT` (project id), `WORKLOAD_IDENTITY_PROVIDER`
(`projects/<number>/locations/global/workloadIdentityPools/github-pool/providers/github-provider`) and
`SERVICE_ACCOUNT` (`github-actions-sa@<project id>.iam.gserviceaccount.com`).

### One environment per branch

Branch `main` is deployed to the namespace `project`; every other branch to a namespace with the branch's name
(`kustomize edit set namespace`), with its own database, disks and external IP. A new environment gets a Secret
`todo-postgres` with a random password, created by the workflow (only if the namespace has none).

```sh
git switch -c feature-x && git commit ... && git push -u origin feature-x
kubectl get svc -n feature-x todo-app-svc        # the branch environment's EXTERNAL-IP
```

Deleting the branch deletes its environment: `../.github/workflows/delete-environment.yaml` runs on GitHub's
`delete` event and runs `kubectl delete namespace <branch>` (never `main`/`project` or system namespaces). The
namespace takes its load balancer and disks with it. The branch's images stay in Artifact Registry.

```sh
git push origin --delete feature-x
kubectl get namespaces                           # feature-x is Terminating, then gone
```

The todo app's Deployment uses `strategy: Recreate`, because its image cache is a ReadWriteOnce disk.

## Resource requests and limits

Measured with `kubectl top pods -n project --containers`, idle and under a load of 10 parallel clients
(`seq 3000 | xargs -P 10 -I{} curl -s -o /dev/null http://<EXTERNAL-IP>/`):

| Container | Idle | Under load | Requests | Limits |
|---|---|---|---|---|
| todo-app | 3m CPU, 36-39 Mi | ~220m CPU, 39 Mi | 10m, 64 Mi | 250m, 128 Mi |
| todo-backend | 3m CPU, 40-43 Mi | ~590m CPU, 43 Mi | 10m, 64 Mi | 500m, 128 Mi |
| postgres | 1m CPU, 41-54 Mi | ~690m CPU, 45-54 Mi | 20m, 64 Mi | 500m, 256 Mi |
| wiki-todo (CronJob) | runs a few seconds | | 10m, 32 Mi | 100m, 64 Mi |

Requests are what the scheduler reserves on a node (close to the idle use, so the small e2-small nodes are not filled
with unused reservations); limits are the most a container may use: above the CPU limit it is throttled, above the
memory limit it is killed (`OOMKilled`). Memory hardly moves with load, so its limits are about 2-3 times the use.

## Logs in Google Cloud (Cloud Logging)

GKE clusters send their logs to Cloud Logging by default (cluster setting `loggingConfig`: `SYSTEM_COMPONENTS`,
`WORKLOADS`; check with `gcloud container clusters describe dwk-cluster --zone=europe-north1-b
--format='yaml(loggingConfig,monitoringConfig)'`). Everything a container writes to stdout/stderr becomes a log entry
of the resource type `k8s_container`, labelled with the cluster, namespace, pod and container.

Finding the project's logs: Google Cloud console → **Logging → Logs Explorer** (or Kubernetes Engine → Workloads →
a deployment → Logs), with the query

```
resource.type="k8s_container"
resource.labels.cluster_name="dwk-cluster"
resource.labels.namespace_name="project"
```

(add `resource.labels.container_name="todo-backend"` or `textPayload:"todo_created"` to narrow it). The same from the
command line:

```sh
gcloud logging read 'resource.type="k8s_container" AND resource.labels.namespace_name="project" AND textPayload:"todo_created"' \
  --freshness=1h --format='table(timestamp,resource.labels.container_name,textPayload)'
```

`todo-created-logs.png`: the log entries when a new todo was created through the app. The todo backend logs
`todo_created` and the request (`POST /todos` 201), the todo app the browser's `POST /todos` (303 redirect back to
the page).

![The project's logs in Cloud Logging when a new todo is created](todo-created-logs.png)
