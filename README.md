# DevOps with Kubernetes 2026 – exercise submissions

Each exercise has a GitHub release tagged with its number; the link points to the app directory in that release.

Since 4.10 the course project's deployment configuration (Kustomize base + staging/production overlays, ArgoCD
Applications) is in a separate repository,
[Gelato1337/devops-with-kubernetes-config](https://github.com/Gelato1337/devops-with-kubernetes-config); this
repository has the code and the workflow `.github/workflows/project-gitops.yaml` that builds the images and commits
their tags there. Log output (4.7) is still deployed with ArgoCD from `log_output/` here.

Releasing the project (4.9, 4.10): a push to `main` that changes the code deploys **staging**
(http://staging.todo.localhost:8081); pushing a tag `v*` (e.g. `git tag v1.1.1 && git push origin v1.1.1`) deploys
**production** (http://todo.localhost:8081). The exercise tags (`4.10`, ...) release nothing. The images are in
GitHub Container Registry (`ghcr.io/gelato1337/<image>`).

Secrets (database passwords) are committed only as SOPS + age encrypted files (`*/secrets/*.enc.yaml`); the age private
key is not in this repository. Apply them with `sops --decrypt <file> | kubectl apply -f -`.

| Exercise | Title | Link |
|---|---|---|
| 1.1 | Getting started | [1.1](https://github.com/Gelato1337/devops-with-kubernetes/tree/1.1/log_output) |
| 1.2 | The project, step 1 | [1.2](https://github.com/Gelato1337/devops-with-kubernetes/tree/1.2/todo_app) |
| 1.3 | Declarative approach | [1.3](https://github.com/Gelato1337/devops-with-kubernetes/tree/1.3/log_output) |
| 1.4 | The project, step2 | [1.4](https://github.com/Gelato1337/devops-with-kubernetes/tree/1.4/todo_app) |
| 1.5 | The project, step 3 | [1.5](https://github.com/Gelato1337/devops-with-kubernetes/tree/1.5/todo_app) |
| 1.6 | The project, step 4 | [1.6](https://github.com/Gelato1337/devops-with-kubernetes/tree/1.6/todo_app) |
| 1.7 | External access with Ingress | [1.7](https://github.com/Gelato1337/devops-with-kubernetes/tree/1.7/log_output) |
| 1.8 | The project, step 5 | [1.8](https://github.com/Gelato1337/devops-with-kubernetes/tree/1.8/todo_app) |
| 1.9 | More services | [1.9](https://github.com/Gelato1337/devops-with-kubernetes/tree/1.9/ping-pong) |
| 1.10 | Even more services | [1.10](https://github.com/Gelato1337/devops-with-kubernetes/tree/1.10/log_output) |
| 1.11 | Persisting data | [1.11](https://github.com/Gelato1337/devops-with-kubernetes/tree/1.11/log_output) |
| 1.12 | The project, step 6 | [1.12](https://github.com/Gelato1337/devops-with-kubernetes/tree/1.12/todo_app) |
| 1.13 | The project, step 7 | [1.13](https://github.com/Gelato1337/devops-with-kubernetes/tree/1.13/todo_app) |
| 2.1 | Connecting pods | [2.1](https://github.com/Gelato1337/devops-with-kubernetes/tree/2.1/log_output) |
| 2.2 | The project, step 8 | [2.2](https://github.com/Gelato1337/devops-with-kubernetes/tree/2.2/todo_backend) |
| 2.3 | Keep them separated | [2.3](https://github.com/Gelato1337/devops-with-kubernetes/tree/2.3/log_output) |
| 2.4 | The project, step 9 | [2.4](https://github.com/Gelato1337/devops-with-kubernetes/tree/2.4/todo_app) |
| 2.5 | Documentation and ConfigMaps | [2.5](https://github.com/Gelato1337/devops-with-kubernetes/tree/2.5/log_output) |
| 2.6 | The project, step 10 | [2.6](https://github.com/Gelato1337/devops-with-kubernetes/tree/2.6/todo_app) |
| 2.7 | Stateful applications | [2.7](https://github.com/Gelato1337/devops-with-kubernetes/tree/2.7/ping-pong) |
| 2.8 | The project, step 11 | [2.8](https://github.com/Gelato1337/devops-with-kubernetes/tree/2.8/todo_backend) |
| 2.9 | The project, step 12 | [2.9](https://github.com/Gelato1337/devops-with-kubernetes/tree/2.9/todo_cronjob) |
| 2.10 | The project, step 13 | [2.10](https://github.com/Gelato1337/devops-with-kubernetes/tree/2.10/todo_backend) |
| 3.1 | Pingpong GKE | [3.1](https://github.com/Gelato1337/devops-with-kubernetes/tree/3.1/ping-pong) |
| 3.2 | Back to Ingress | [3.2](https://github.com/Gelato1337/devops-with-kubernetes/tree/3.2/log_output) |
| 3.3 | To the Gateway | [3.3](https://github.com/Gelato1337/devops-with-kubernetes/tree/3.3/log_output) |
| 3.4 | Rewritten routing | [3.4](https://github.com/Gelato1337/devops-with-kubernetes/tree/3.4/ping-pong) |
| 3.5 | The project, step 14 | [3.5](https://github.com/Gelato1337/devops-with-kubernetes/tree/3.5/project) |
| 3.6 | The project, step 15 | [3.6](https://github.com/Gelato1337/devops-with-kubernetes/tree/3.6/.github/workflows) |
| 3.7 | The project, step 16 | [3.7](https://github.com/Gelato1337/devops-with-kubernetes/tree/3.7/.github/workflows) |
| 3.8 | The project, step 17 | [3.8](https://github.com/Gelato1337/devops-with-kubernetes/tree/3.8/.github/workflows) |
| 3.9 | DBaaS vs DIY | [3.9](https://github.com/Gelato1337/devops-with-kubernetes/tree/3.9/todo_backend) |
| 3.10 | The project, step 18 | [3.10](https://github.com/Gelato1337/devops-with-kubernetes/tree/3.10/todo_backup) |
| 3.11 | The project, step 19 | [3.11](https://github.com/Gelato1337/devops-with-kubernetes/tree/3.11/project) |
| 3.12 | The project, step 20 | [3.12](https://github.com/Gelato1337/devops-with-kubernetes/tree/3.12/project) |
| 4.1 | Readines probe | [4.1](https://github.com/Gelato1337/devops-with-kubernetes/tree/4.1/ping-pong) |
| 4.2 | The project, step 21 | [4.2](https://github.com/Gelato1337/devops-with-kubernetes/tree/4.2/todo_app) |
| 4.3 | Prometheus | [4.3](https://github.com/Gelato1337/devops-with-kubernetes/tree/4.3/monitoring) |
| 4.4 | Your canary | [4.4](https://github.com/Gelato1337/devops-with-kubernetes/tree/4.4/ping-pong) |
| 4.5 | The project, step 22 | [4.5](https://github.com/Gelato1337/devops-with-kubernetes/tree/4.5/todo_backend) |
| 4.6 | The project, step 23 | [4.6](https://github.com/Gelato1337/devops-with-kubernetes/tree/4.6/broadcaster) |
| 4.7 | Baby steps to GitOps | [4.7](https://github.com/Gelato1337/devops-with-kubernetes/tree/4.7/log_output) |
| 4.8 | The project, step 24 | [4.8](https://github.com/Gelato1337/devops-with-kubernetes/tree/4.8/project-gitops) |
| 4.9 | The project, step 25 | [4.9](https://github.com/Gelato1337/devops-with-kubernetes/tree/4.9/project-gitops) |
| 4.10 | The project, the grande finale | [4.10](https://github.com/Gelato1337/devops-with-kubernetes-config/tree/4.10) (configuration; code + workflow: [4.10](https://github.com/Gelato1337/devops-with-kubernetes/tree/4.10/.github/workflows)) |
| 5.1 | DIY CRD & Controller | [5.1](https://github.com/Gelato1337/devops-with-kubernetes/tree/5.1/dummysite) |
| 5.2 | Getting started with Istio service mesh | [5.2](https://github.com/Gelato1337/devops-with-kubernetes/tree/5.2/service-mesh) |
| 5.3 | Log app, the Service Mesh Edition | [5.3](https://github.com/Gelato1337/devops-with-kubernetes/tree/5.3/service-mesh) |
| 5.4 | Wikipedia with init and sidecar | [5.4](https://github.com/Gelato1337/devops-with-kubernetes/tree/5.4/wikipedia) |
| 5.5 | Platform comparison | written answer (submitted on the course page) |
| 5.6 | Trying serverless | [5.6](https://github.com/Gelato1337/devops-with-kubernetes/tree/5.6/serverless) |
| 5.7 | Deploy to serverless | [5.7](https://github.com/Gelato1337/devops-with-kubernetes/tree/5.7/serverless) |
| 5.8 | Landscape | picture + list (submitted on the course page) |
| 5.9 | The end | this repository |
