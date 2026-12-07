# Ping-pong

Answers `GET /pingpong` with `pong N`, where N counts the earlier requests (`pong 0` first).
After every request the count is written to `COUNTER_FILE` (default `/usr/src/app/shared/pingpong-count.txt`),
which lives on a PersistentVolume shared with the Log output app; on startup the app continues from the saved count.
Port from env `PORT` (default 3000).

## Build and run locally

```sh
docker build -t ping-pong:1.11 .
docker run --rm -p 3000:3000 ping-pong:1.11
curl localhost:3000/pingpong
```

## Deploy to the k3d cluster

On a real setup the image would be pushed to Docker Hub; here it is imported into the k3d nodes.
The PersistentVolume and claim are in `../volumes/` and must exist first.

```sh
docker exec k3d-k3s-default-agent-0 mkdir -p /tmp/kube
kubectl apply -f ../volumes/
k3d image import ping-pong:1.11 -c k3s-default
kubectl apply -f manifests/
```

The app has no Ingress of its own: it shares the Ingress of the Log output app
(`../log_output/manifests/ingress.yaml`), which routes `/pingpong` here and `/` to Log output.

```sh
kubectl apply -f ../log_output/manifests/ingress.yaml
curl localhost:8081/pingpong
```
