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
