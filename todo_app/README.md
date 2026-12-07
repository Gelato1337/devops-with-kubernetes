# Todo app (course project)

> **Since 4.8** the project's Kubernetes manifests (this app's included) are deployed by ArgoCD (GitOps): since 4.10
> they live in the configuration repository
> [Gelato1337/devops-with-kubernetes-config](https://github.com/Gelato1337/devops-with-kubernetes-config) (4.8–4.9:
> `../project-gitops/`). The `manifests/` paths and `kubectl apply` commands below describe the setup up to 4.7 (see
> the tag `4.7`).

A FastAPI web server. It prints `Server started in port NNNN` on startup.

- `GET /` serves the HTML page: the image, a form for a new todo (at most `TODO_MAX_LENGTH` = 140 characters,
  enforced with `maxlength` and shown with a counter) and the list of todos. The page is rendered on the server: the todos are fetched from the
  todo backend (`../todo_backend`, `GET /todos`) for every page load.
- `POST /todos` receives the form, passes the todo to the backend as JSON (`POST /todos`) and redirects back to `/`
  (Post/Redirect/Get, so reloading the page does not send the todo again). If the backend refuses the todo (e.g.
  longer than 140 characters, which the backend checks too), its `400` and message are passed on.
- `GET /image` serves a random image from `IMAGE_URL` ([Lorem Picsum](https://picsum.photos/1200)). The image is cached in
  `CACHE_DIR` (a PersistentVolume in Kubernetes) and kept for `IMAGE_TTL_SECONDS` (600 s = 10 min). After that the old
  image is served once more, and the next request fetches a new one. Because the cache is on a PersistentVolume, the
  image survives container crashes and pod restarts.
- The todos are shown in two lists, **Todo** and **Done** (4.5). Each open todo has a **Mark as done** button; an
  HTML form can only send GET or POST, so the button posts to `POST /todos/<id>/done`, and the todo app sends the
  backend the real update, `PUT /todos/<id>` with `{"done": true}`, then redirects back to `/`.
- `GET /healthz` (**livenessProbe**) answers 200, or 500 after the app was broken. `GET /readyz` (**readinessProbe**)
  answers 200 only if the app is not broken and the backend's `/healthz` answers (= the backend is connected to the
  database). The probe requests are kept out of the access log.
- `POST /break` (the **Break the app** button at the bottom of the page, 4.2) makes the app unhealthy on purpose: every
  normal request then gets a 500 "The app is broken" page. The livenessProbe fails 3 times 5 s apart, the kubelet
  restarts the container (RESTARTS +1), and the new process is healthy again (the flag lives only in memory).

Configuration: environment variables only, all required (the code has no defaults and stops with
`Missing required environment variable ...` if one is missing). In Kubernetes they come from the ConfigMap
`todo-app-config` (`manifests/configmap.yaml`) through `envFrom`.

| Variable | Value in the ConfigMap | Meaning |
|---|---|---|
| `PORT` | `3000` | port to listen on |
| `CACHE_DIR` | `/usr/src/app/files` | where `image.jpg` and `image-meta.json` are kept |
| `IMAGE_URL` | `https://picsum.photos/1200` | image source |
| `IMAGE_TTL_SECONDS` | `600` | how long one image is kept |
| `TODO_BACKEND_URL` | `http://todo-backend-svc:2345` | where the todo backend is |
| `TODO_MAX_LENGTH` | `140` | longest todo the form accepts |

## Build and run locally

```sh
docker build -t todo-app:4.5 .
docker run --rm -p 3000:3000 -e PORT=3000 -e CACHE_DIR=/tmp/cache -e IMAGE_URL=https://picsum.photos/1200 \
  -e IMAGE_TTL_SECONDS=10 -e TODO_BACKEND_URL=http://host.docker.internal:3001 -e TODO_MAX_LENGTH=140 todo-app:4.5
# short TTL for testing; without a backend at TODO_BACKEND_URL the page says that the todo list is not available
# open http://localhost:3000
```

## Deploy to the k3d cluster

On a real setup the image would be pushed to Docker Hub; here it is imported into the k3d nodes.

The cluster must be created with `k3d cluster create --port 8082:30080@agent:0 -p 8081:80@loadbalancer --agents 2`.
The PersistentVolume and claim for the image cache are in `../volumes/`.

Everything of the project (todo app, todo backend, the image-cache claim) is in the namespace `project`.

```sh
kubectl create namespace project                              # once
docker exec k3d-k3s-default-agent-0 mkdir -p /tmp/kube-todo   # local path for the PersistentVolume
kubectl apply -f ../volumes/
k3d image import todo-app:4.5 -c k3s-default
kubectl apply -f ../todo_backend/manifests/   # the backend
kubectl apply -f manifests/
kubectl get all,ing -n project
kubectl logs -n project deployment/todo-app-dep
```

Manifests: `configmap.yaml` (all settings), `deployment.yaml` (env from the ConfigMap; mounts claim
`todo-app-claim` at `/usr/src/app/files`), `service.yaml` (ClusterIP, port 2345 -> 3000), `ingress.yaml`. The Ingress has the host rule `todo.localhost` so that the project can run side by
side with the Log output app (which owns plain `localhost:8081/`): open http://todo.localhost:8081
(`*.localhost` resolves to 127.0.0.1; if your browser does not, use `curl -H 'Host: todo.localhost' localhost:8081`).

### Testing the image cache

```sh
curl -s todo.localhost:8081/image | md5                 # note the hash
kubectl exec -n project deploy/todo-app-dep -- sh -c 'kill 1'      # crash the container (RESTARTS goes to 1)
kubectl delete pod -n project -l app=todo-app                      # or replace the whole pod
curl -s todo.localhost:8081/image | md5                 # same hash: the image came from the volume
kubectl logs -n project deployment/todo-app-dep         # "Fetched a new image" only when it really fetched
```

For debugging, a port-forward also works (stop it with Ctrl+C afterwards):

```sh
kubectl port-forward -n project deployment/todo-app-dep 3003:3000
# open http://localhost:3003
```

### Testing the probes (4.2)

```sh
curl -X POST todo.localhost:8081/break                 # or press "Break the app"
curl -s -o /dev/null -w '%{http_code}\n' todo.localhost:8081/      # 500
kubectl get po -n project -l app=todo-app -w            # ~15 s later RESTARTS 1, then READY 1/1 again
kubectl describe pod -n project -l app=todo-app | grep -E 'Unhealthy|Killing'
kubectl scale -n project statefulset/todo-postgres-ss --replicas=0   # database down:
kubectl get po -n project                               # backend 0/1 and todo app 0/1 (not restarted)
kubectl scale -n project statefulset/todo-postgres-ss --replicas=1   # both ready again by themselves
```

### The "done" field (4.5)

![The page with the Todo and Done lists](todo-done.jpg)

```sh
curl -X POST todo.localhost:8081/todos/1/done           # what the button does (303 back to /)
kubectl run -n project -i --rm --restart=Never --image curlimages/curl:8.17.0 c -- \
  curl -s -X PUT -H 'Content-Type: application/json' -d '{"done": true}' http://todo-backend-svc:2345/todos/1
```
