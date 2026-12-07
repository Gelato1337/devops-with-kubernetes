# Todo backend

A FastAPI service that keeps the project's todos. The todo app (`../todo_app`) calls it; the browser never does.

| Endpoint | Body | Answer |
|---|---|---|
| `GET /todos` | | `[{"id": 1, "content": "..."}, ...]` |
| `POST /todos` | `{"content": "..."}` | `201` + the new todo |

The todos are kept in memory, so they disappear when the pod restarts. Port from env `PORT` (default 3000).

## Build and run locally

```sh
docker build -t todo-backend:2.2 .
docker run --rm -p 3001:3000 todo-backend:2.2
curl -X POST -H 'Content-Type: application/json' -d '{"content":"Buy milk"}' localhost:3001/todos
curl localhost:3001/todos
```

## Deploy to the k3d cluster

The backend is in the namespace `project`, together with the todo app.

```sh
kubectl create namespace project      # once
k3d image import todo-backend:2.2 -c k3s-default
kubectl apply -f manifests/
kubectl logs -n project deploy/todo-backend-dep
```

Manifests: `deployment.yaml`, `service.yaml` (ClusterIP `todo-backend-svc`, port 2345 -> 3000). There is no Ingress:
the service is reached only from inside the cluster, e.g. with a debugging pod:

```sh
kubectl run -n project -i --rm --restart=Never --image busybox:1.37 bb -- wget -qO - http://todo-backend-svc:2345/todos
```
