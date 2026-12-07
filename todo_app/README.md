# Todo app (course project)

A FastAPI web server that serves a simple HTML page at `/`. It prints `Server started in port NNNN` on startup.
The port is chosen with the environment variable `PORT` (default 3000).

## Build and run locally

```sh
docker build -t todo-app:1.5 .
docker run --rm -e PORT=8000 -p 8000:8000 todo-app:1.5
```

## Deploy to the k3d cluster

On a real setup the image would be pushed to Docker Hub; here it is imported into the k3d nodes.

```sh
k3d image import todo-app:1.5 -c k3s-default
kubectl apply -f manifests/
kubectl logs deployment/todo-app-dep
```

The port is set with the `PORT` env var in `manifests/deployment.yaml`.

The app is exposed through an Ingress (`manifests/ingress.yaml`, path `/`) that routes to a ClusterIP service
(`manifests/service.yaml`, port 2345 -> 3000). The cluster must be created with
`k3d cluster create --port 8082:30080@agent:0 -p 8081:80@loadbalancer --agents 2`; host port 8081 reaches the
Traefik ingress controller. The Ingress has the host rule `todo.localhost` so that the project can run side by side
with the Log output app (which owns plain `localhost:8081/`): open http://todo.localhost:8081
(`*.localhost` resolves to 127.0.0.1; if your browser does not, use `curl -H 'Host: todo.localhost' localhost:8081`).

For debugging, a port-forward also works (stop it with Ctrl+C afterwards):

```sh
kubectl port-forward deployment/todo-app-dep 3003:3000
# open http://localhost:3003
```
