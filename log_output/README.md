# Log output

Generates a random string (UUID) on startup and prints it with a timestamp every 5 seconds.
It also serves the current status (timestamp and the random string) at `GET /`, port from env `PORT` (default 3000).

## Build and run locally

```sh
docker build -t log-output:1.7 .
docker run --rm -p 3000:3000 log-output:1.7
curl localhost:3000
```

## Deploy to the k3d cluster

There is no registry in this setup, so the image is imported straight into the k3d nodes.
On a real setup the image would be pushed to Docker Hub (`docker push <user>/log-output:1.7`) and the manifest
would refer to `<user>/log-output:1.7`.

The cluster is created with `k3d cluster create --port 8082:30080@agent:0 -p 8081:80@loadbalancer --agents 2`
(host port 8081 goes to the Traefik ingress controller).

```sh
k3d image import log-output:1.7 -c k3s-default
kubectl apply -f manifests/
kubectl logs -f deployment/log-output-dep
curl localhost:8081    # through the Ingress
```

Manifests: `deployment.yaml`, `service.yaml` (ClusterIP, port 2345 -> 3000), `ingress.yaml`.
The Ingress is shared with the Ping-pong app (`../ping-pong`): `/pingpong` goes to `ping-pong-svc`, everything else
to `log-output-svc`.
