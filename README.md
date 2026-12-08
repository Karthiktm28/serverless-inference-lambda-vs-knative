# serverless-inference-lambda-vs-knative

![CI](https://github.com/Karthiktm28/serverless-inference-lambda-vs-knative/actions/workflows/ci.yml/badge.svg)
# serverless-inference-lambda-vs-knative

![CI](https://github.com/Karthiktm28/serverless-inference-lambda-vs-knative/actions/workflows/ci.yml/badge.svg)

A small, hands-on comparison of the same 3-stage AI inference pipeline (preprocess → inference → postprocess) deployed two ways:

- **AWS Lambda** behind API Gateway, provisioned with Terraform
- **Knative Serving** on a local Minikube cluster

Both deployments run identical application code and are benchmarked the same way (cold vs warm, p50/p95), then observed with Prometheus and Grafana.

> **About this project.** This is a new, practical project *inspired by* my dissertation, *AI Workflows with Multi-Cloud Portability Using AWS Lambda and Knative* (Technological University of the Shannon: Midlands Midwest). The dissertation was a literature- and design-based study with no live system, and its latency figures were ranges taken from papers and vendor documentation. This repository is not the dissertation. It builds the system and produces my own measurements. See [Comparison with the dissertation](#comparison-with-the-dissertation).

---

## Architecture

```
client ──► preprocess ──► inference ──► postprocess ──► response
```

The three stages are plain Python functions in `app/pipeline.py`, with no framework dependencies. Each platform wraps them thinly:

| | AWS Lambda | Knative on Minikube |
|---|---|---|
| Entry point | `aws_lambda/handler.py` | `app/main.py` (FastAPI: `/health`, `/predict`) |
| Packaging | Zip, deployed with Terraform | Docker image |
| Trigger | API Gateway | Kourier ingress |
| Scaling | Per invocation | Knative autoscaler (scale to zero) |
| Observability | CloudWatch | Prometheus + Grafana |

The model is deliberately tiny, so the comparison measures the platform rather than the model.

## Repository layout

```
app/            shared pipeline code and FastAPI wrapper
aws_lambda/     Lambda handler
terraform/      Lambda + API Gateway infrastructure
knative/        Knative Service manifest
benchmarks/     benchmark and analysis scripts, raw CSVs, charts
monitoring/     Helm values, PodMonitors, Grafana dashboard JSON
docs/           screenshots
tests/          pytest tests for the pipeline and API
.github/        CI workflow
Dockerfile      image for the Knative service
```

## Results

All latency is measured **client-side** (what a caller experiences, including network and ingress overhead). Cold means the request arrived after the service had scaled to zero. Warm means requests sent in quick succession after a warm-up call.

### Knative on Minikube

5 cold samples, 50 warm samples (`benchmarks/knative_results.csv`).

| | n | min (ms) | p50 (ms) | p95 (ms) | max (ms) | mean (ms) |
|---|---|---|---|---|---|---|
| Cold | 5 | 1002.0 | 1177.2 | 1291.5 | 1299.2 | 1180.3 |
| Warm | 50 | 6.9 | 30.5 | 36.2 | 43.0 | 26.8 |

![Knative cold vs warm latency](benchmarks/knative_chart.png)

### AWS Lambda

20 cold samples, 100 warm samples (`benchmarks/lambda_results.csv`).

| | n | min (ms) | p50 (ms) | p95 (ms) | max (ms) | mean (ms) |
|---|---|---|---|---|---|---|
| Cold | 20 | 273.0 | 388.7 | 433.9 | 454.5 | 374.0 |
| Warm | 100 | 63.6 | 80.5 | 97.3 | 108.5 | 80.9 |

![Lambda cold vs warm latency](benchmarks/lambda_chart.png)

### Side by side

| | Lambda | Knative (Minikube) |
|---|---|---|
| Cold p50 | 389 ms | 1177 ms |
| Cold p95 | 434 ms | 1292 ms |
| Warm p50 | 80.5 ms | 30.5 ms |
| Warm p95 | 97.3 ms | 36.2 ms |
| Cold / warm ratio (p50) | about 4.8x | about 38.6x |

The two platforms win on different sides. Lambda's cold start was about 3x faster, while Knative's warm requests were about 2.6x faster. Neither result should be read as a pure platform difference. See the caveats below, especially the network path.

### Caveats

- **Knative ran on a laptop.** Minikube with the Docker driver on Windows 11, with the image preloaded (no registry pull). Absolute numbers are not comparable to a cloud-hosted cluster.
- **Different network paths.** Lambda was called over the internet in a real AWS region through API Gateway, while Knative was called on localhost through a tunnel. Most of Knative's warm advantage is likely the missing network round trip, so the warm comparison is not like for like.
- **Different cold-start mechanisms.** A Lambda cold start provisions a small function environment. A Knative cold start schedules a pod, starts a container and brings up the queue-proxy on a laptop cluster, so it is slower here partly because of the local hardware.
- **Unequal cold samples.** Lambda has 20 cold samples and Knative only 5, so the Knative cold p95 is effectively "close to the slowest run". A 20-run Knative rerun on an idle cluster would make the comparison fairer.
- **Cluster load matters a lot.** A cold-start check run while Prometheus and Grafana were still settling after a cluster restart measured **8998 ms and 3777 ms**, against about 1.2 s on the clean run. The headline numbers above come from the clean run.
- **Tiny model.** A larger model would change cold-start behaviour on both platforms, especially Lambda packaging and model loading.

## Comparison with the dissertation

The dissertation estimated these ranges from literature:

| Stage (dissertation estimate) | Knative cold | Knative warm | Lambda cold | Lambda warm |
|---|---|---|---|---|
| Inference | 800–1400 ms | 70–100 ms | 1100–1600 ms | 80–120 ms |

My measurements are for a whole request to a single service, not a per-stage figure, so they are not a direct validation of those ranges. Two points stand out:

- **The cold-start ordering was reversed.** The dissertation expected Lambda's cold start to be worse than Knative's (it cited large model dependencies and no pre-warmed containers). Here Lambda cold was about 389 ms against about 1177 ms for Knative. The most likely reason is that this project uses a tiny model with a small package, so Lambda has little to load, while the dissertation's estimates assumed heavier models. It does not show that Lambda cold starts are faster in general. A larger model would be the right test.
- **The warm ordering matched, but for a doubtful reason.** Knative was faster warm (30.5 ms against 80.5 ms), as the dissertation expected. However, Knative ran on localhost and Lambda over the internet, so the gap is mostly the network path.

What did hold up is the qualitative point: cold starts cost far more than warm requests on both platforms, and Knative's scale-to-zero cycle is especially visible (about 39x on this setup).

## Running it yourself

### Prerequisites

Python 3, Docker Desktop, Minikube, `kubectl`, the Knative `kn` CLI, Helm, Terraform and the AWS CLI (for the Lambda side).

### 1. App and tests

```
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
pytest
```

### 2. Knative on Minikube

```
minikube start -p knative
docker build -t inference-api .
docker tag inference-api dev.local/inference-api:latest
minikube image load dev.local/inference-api:latest -p knative
kubectl apply -f knative/service.yaml
kn service list
```

Knative and Kourier were installed with the Knative quickstart plugin for Minikube. Check the current Knative docs for exact commands, as they change between versions.

In a separate terminal, keep the tunnel open:

```
minikube tunnel -p knative
```

Test it. If `*.sslip.io` DNS is blocked on your network, send the Host header straight to the tunnel:

```
curl.exe -X POST -H "Host: inference-api.default.127.0.0.1.sslip.io" -H "Content-Type: application/json" -d "{\"text\": \"this is a great product\"}" http://127.0.0.1/predict
```

### 3. Lambda

```
cd terraform
terraform init
terraform apply
```

Note the API URL that Terraform outputs and use it in `benchmarks/benchmark_lambda.py`.

> Set an AWS Budget alert before deploying, and run `terraform destroy` when you are finished.

### 4. Benchmarks

```
python benchmarks/benchmark.py --cold-runs 5 --warm-runs 50
python benchmarks/analyze.py
```

Cold runs wait for the service to scale to zero (roughly 60–90 seconds each). `benchmarks/benchmark.py` uses the Host-header approach, so it works without DNS.

For Lambda, use `benchmarks/benchmark_lambda.py` and analyse with:

```
python benchmarks/analyze.py --csv benchmarks/lambda_results.csv --chart benchmarks/lambda_chart.png
```

## Monitoring

Prometheus and Grafana run on Minikube via `kube-prometheus-stack`, trimmed for a laptop (Alertmanager and node-exporter disabled, 6-hour retention).

```
helm repo add prometheus-community https://prometheus-community.github.io/helm-charts
helm repo update
helm install monitoring prometheus-community/kube-prometheus-stack --namespace monitoring --create-namespace -f monitoring/values.yaml
```

Knative metrics are off by default, so enable the Prometheus exporters and add the PodMonitors:

```
kubectl patch configmap config-observability -n knative-serving --patch-file monitoring/observability-patch.yaml
kubectl rollout restart deployment activator autoscaler controller -n knative-serving
kubectl apply -f monitoring/knative-servicemonitors.yaml
```

- `knative-control-plane` scrapes the activator, autoscaler and controller.
- `knative-queue-proxy` scrapes request metrics from the service pods (`http-usermetric` port).

Open Grafana and import `monitoring/knative-dashboard.json`:

```
kubectl port-forward -n monitoring svc/monitoring-grafana 3000:80
```

![Grafana Knative autoscaling dashboard](docs/grafana-knative-autoscaling.png)

The dashboard shows the pod count going 0 → 1 → 0 as the benchmark triggers cold starts, plus autoscaler concurrency, request rate and latency. Knative 1.24 uses OpenTelemetry-style names, for example `kn_revision_pods_count` and `kn_serving_invocation_duration_seconds`.

Note that `kn_serving_invocation_duration_seconds` is measured inside the pod, so it reflects handling time and not the cold-start wait while the activator holds the request. Cold-start cost is visible in the benchmark script and the pod-count panel instead.

For Lambda, use the CloudWatch metrics for the function.

## CI

GitHub Actions runs on every push (see `.github/workflows/ci.yml`).

## Cleanup

```
terraform destroy          # in terraform/
minikube stop -p knative
```

Avoid `minikube delete` unless you want to wipe Knative, the loaded image and the monitoring stack.

## What I learned

- Scale to zero makes the cold-start cost very visible: roughly 1.2 s versus about 30 ms warm on Knative, against about 390 ms versus 80 ms on Lambda.
- Literature-based expectations do not always survive measurement. The dissertation expected Lambda to cold-start slower, but with a tiny model it was faster.
- Benchmark numbers depend heavily on how loaded the cluster is, so state the conditions alongside the results.
- Knative metrics changed to OpenTelemetry-style names and settings in newer versions, so older guides do not match.
- Running a local cluster means handling restarts: port-forwards, tunnels and API ports all reset.

## Future work

- Rerun with more cold samples (20+) on an idle cluster
- A hybrid pipeline (Lambda for pre/post-processing, Knative for inference), as proposed in the dissertation. It needs Minikube exposed publicly, for example through a tunnel.
- A larger model, and GPU-backed inference on the Knative side
- Deploying to Lambda from CI using OIDC role assumption