# Log output

Generates a random string (UUID) on startup and prints it with a timestamp every 5 seconds.

## Build and run locally

```sh
docker build -t log-output:1.1 .
docker run --rm log-output:1.1
```

## Deploy to the k3d cluster

There is no registry in this setup, so the image is imported straight into the k3d nodes.
On a real setup the image would be pushed to Docker Hub (`docker push <user>/log-output:1.1`) and the manifest
would refer to `<user>/log-output:1.1`.

```sh
k3d image import log-output:1.1 -c k3s-default
kubectl apply -f manifests/deployment.yaml
kubectl logs -f deployment/log-output-dep
```

`imagePullPolicy: IfNotPresent` makes Kubernetes use the imported image instead of pulling from a registry.
