# Wikipedia with an init container and a sidecar (exercise 5.4)

One pod, three containers, one shared `emptyDir` volume (nginx's public www directory `/usr/share/nginx/html`):

| Container | Kind | What it does |
|---|---|---|
| `fetch-kubernetes-page` | init container | `curl` saves https://en.wikipedia.org/wiki/Kubernetes as `index.html`, then exits |
| `random-page-fetcher` | sidecar (init container with `restartPolicy: Always`) | forever: wait a random 5–15 min, save https://en.wikipedia.org/wiki/Special:Random as `index.html` |
| `nginx` | main container | serves the directory |

Kubernetes runs them in this order: the init container must finish successfully, then the sidecar is started, then
nginx. The sidecar keeps running next to nginx (and is restarted if it exits). The sidecar writes to a temporary file
and renames it, so nginx never serves a half-downloaded page. Both use the image `curlimages/curl` and send a
User-Agent, which Wikipedia requires.

```sh
kubectl apply -f manifests/
kubectl get pod -n exercises -l app=wikipedia                      # READY 2/2 (nginx + sidecar)
curl -s http://wikipedia.localhost:8081/ | grep '<title>'           # Kubernetes - Wikipedia, later a random article
kubectl logs -n exercises deploy/wikipedia-dep -c random-page-fetcher -f   # "next random page in N s", "now serving ..."
```
