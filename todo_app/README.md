# Todo app (course project)

A FastAPI web server. It prints `Server started in port NNNN` on startup.
The port is chosen with the environment variable `PORT` (default 3000).

## Build and run locally

```sh
docker build -t todo-app:1.2 .
docker run --rm -e PORT=8000 -p 8000:8000 todo-app:1.2
```

## Deploy to the k3d cluster

On a real setup the image would be pushed to Docker Hub; here it is imported into the k3d nodes.

```sh
k3d image import todo-app:1.2 -c k3s-default
kubectl create deployment todo-app-dep --image=todo-app:1.2
kubectl set env deployment/todo-app-dep PORT=8000   # optional: pick another port
kubectl logs deployment/todo-app-dep
```

The port is not reachable from outside the cluster yet (networking comes later).
