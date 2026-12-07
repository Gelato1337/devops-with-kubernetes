# Log output

Generates a random string (UUID) on startup and prints it with a timestamp every 5 seconds.

## Build and run locally

```sh
docker build -t log-output:1.1 .
docker run --rm log-output:1.1
```

## Deploy to the k3d cluster

There is no registry in this setup, so the image is imported straight into the k3d nodes.
On a real setup the image would be pushed to Docker Hub (`docker push <user>/log-output:1.1`) instead.

```sh
k3d image import log-output:1.1 -c k3s-default
kubectl create deployment log-output-dep --image=log-output:1.1
kubectl logs -f deployment/log-output-dep
```

Because the tag is not `latest`, Kubernetes uses `imagePullPolicy: IfNotPresent` by default and finds the imported image.
