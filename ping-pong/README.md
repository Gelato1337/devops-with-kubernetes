# Ping-pong

Answers `GET /pingpong` with `pong N`, where N counts the earlier requests (`pong 0` first).
The counter is kept in memory, so it resets when the container restarts. Port from env `PORT` (default 3000).

## Build and run locally

```sh
docker build -t ping-pong:1.9 .
docker run --rm -p 3000:3000 ping-pong:1.9
curl localhost:3000/pingpong
```

## Deploy to the k3d cluster

On a real setup the image would be pushed to Docker Hub; here it is imported into the k3d nodes.

```sh
k3d image import ping-pong:1.9 -c k3s-default
kubectl apply -f manifests/
```

The app has no Ingress of its own: it shares the Ingress of the Log output app
(`../log_output/manifests/ingress.yaml`), which routes `/pingpong` here and `/` to Log output.

```sh
kubectl apply -f ../log_output/manifests/ingress.yaml
curl localhost:8081/pingpong
```
