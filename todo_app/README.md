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
kubectl apply -f manifests/deployment.yaml
kubectl logs deployment/todo-app-dep
```

The port is set with the `PORT` env var in `manifests/deployment.yaml`.

Check it from your machine with a port-forward (stop it with Ctrl+C afterwards):

```sh
kubectl port-forward deployment/todo-app-dep 3003:3000
# open http://localhost:3003
```
