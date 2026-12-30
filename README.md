# TruvaLens · Python Analysis Worker

[![Worker contracts](https://github.com/alikorogluts/truvalens-worker/actions/workflows/ci.yml/badge.svg)](https://github.com/alikorogluts/truvalens-worker/actions/workflows/ci.yml)

**Stack:** Python 3.11 · RabbitMQ 3.13 · Docker Compose  
**Version:** 3.0.0 | **Architecture:** Clean Architecture (Async Event-Driven)

---

## Overview

This service consumes analysis tasks published by the .NET Web API to `analysis_queue`, runs four analysis modules in parallel, and publishes their results to `result_queue`. It does not host an HTTP server: it operates exclusively as an asynchronous, RabbitMQ-based background worker. The worker forms the image-analysis layer of the wider TruvaLens graduation project for AI-generated image detection.

```mermaid
flowchart TD
    Q[analysis_queue] --> D[Download image]
    D --> M[SwinV2 Tiny]
    D --> E[ELA]
    D --> F[FFT]
    D --> X[EXIF]
    M --> R[Analysis result]
    E --> R
    F --> R
    X --> R
    R --> T[result_queue]
    T --> L[.NET result listener]
```

[API](https://github.com/alikorogluts/truvalens-api) · [Web client](https://github.com/alikorogluts/truvalens-web)

## Project structure (Clean Architecture)

```
truvalens-worker/
│
├── src/
│   │
│   ├── domain/                         ← INNER LAYER (no external dependencies)
│   │   ├── entities/
│   │   │   ├── analysis_request.py     ← Incoming message entity
│   │   │   └── analysis_result.py      ← Outgoing entities + AnalysisStatus enum
│   │   └── interfaces/
│   │       └── __init__.py             ← All abstract contracts (ABC)
│   │
│   ├── application/                    ← BUSINESS LOGIC LAYER
│   │   └── use_cases/
│   │       └── analyze_image_use_case.py  ← Coordinates the end-to-end workflow
│   │
│   ├── infrastructure/                 ← OUTER LAYER (concrete implementations)
│   │   ├── analysis/
│   │   │   ├── ela_service.py          ← ELA analysis
│   │   │   ├── fft_service.py          ← FFT analysis
│   │   │   ├── metadata_service.py     ← EXIF analysis
│   │   │   └── model_service.py        ← SwinV2 Tiny and visualization layer
│   │   ├── http/
│   │   │   └── http_image_downloader.py  ← Downloads an image from its URL
│   │   ├── messaging/
│   │   │   └── rabbitmq.py             ← Consumer + Publisher (pika)
│   │   └── orchestrator/
│   │       └── parallel_analysis_orchestrator.py  ← ThreadPool parallel executor
│   │
│   └── worker/                         ← ENTRY POINT (Composition Root)
│       ├── config.py                   ← Centralizes environment variables
│       └── main.py                     ← Dependency injection wiring + main loop
│
├── benchmark.py                        ← Performance test through RabbitMQ
├── healthcheck.py                      ← Docker HEALTHCHECK script
├── Dockerfile                          ← Multi-stage build
├── docker-compose.yml                  ← RabbitMQ + python-worker
├── requirements.txt                    ← Minimal dependencies
└── .env                                ← Environment variables (example below)
```

### Dependency rule

```
Worker/Main → Application → Domain ← Infrastructure
```

- **Domain** has no dependencies on external packages.  
- **Application** depends only on the domain.  
- **Infrastructure** implements domain interfaces.  
- **Worker/Main** (Composition Root) wires the components together.

---

## Getting started

### Prerequisites

| Tool        | Version  |
|-------------|----------|
| Docker      | 24+      |
| Python      | 3.11+    |
| RabbitMQ    | 3.13     |

### Run with Docker Compose

This repository contains the Python worker and RabbitMQ configuration. The [ASP.NET Core API](https://github.com/alikorogluts/truvalens-api) runs separately. Model weights are not included in the repository and must be provided separately.

```sh
git clone https://github.com/alikorogluts/truvalens-worker.git
cd truvalens-worker
cp .env.example .env
mkdir -p models
```

1. Place a trusted SwinV2 Tiny weights file at `models/best_swinv2.pth`. [Compose](docker-compose.yml) mounts this directory into the container as read-only.
2. Choose new development values for `RABBITMQ_USER` and `RABBITMQ_PASS` in `.env`. Configure the API to connect to the same broker and queues. When running locally, check the connection settings if `RABBITMQ_URL` is defined.
3. Expose RabbitMQ ports only in a trusted development environment.

```sh
docker compose up -d --build
docker compose ps
docker compose logs --tail 50 python-worker
```

Use `docker compose down` to stop the services while retaining queue data.

### Local development

Install the [dependencies](requirements.txt) in a Python 3.11 environment. For the local worker process, point `MODEL_PATH` to the model file on your computer.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
docker compose up -d rabbitmq
MODEL_PATH="$PWD/models/best_swinv2.pth" python -m src.worker.main
```

### Message contract tests

The command `python3 -m unittest discover -s tests -v` validates incoming message contracts without running RabbitMQ or loading the model. The [model service](src/infrastructure/analysis/model_service.py) produces the result visualization with `_simple_overlay`. The `GradcamImageBase64` field is retained for backward compatibility. The visualization must not be interpreted as a genuine Grad-CAM explanation of the model's decision.

## Message contracts

### analysis_queue → Python Worker (Incoming)

```json
{
  "id": "550e8400-e29b-41d4-a716-446655440000",
  "image_url": "https://api.example.com/uploads/img123.jpg"
}
```

### result_queue → .NET BackgroundSvc (Outgoing — Success)

The example preserves the original response property names and localized diagnostic strings so that consumers can refer to the actual message contract.

```json
{
  "Id": "550e8400-e29b-41d4-a716-446655440000",
  "IsDeepfake": true,
  "CnnConfidence": 0.8756,
  "ElaScore": 0.6234,
  "FftAnomalyScore": 0.7123,
  "ExifHasMetadata": false,
  "ExifCameraInfo": null,
  "ExifSuspiciousIndicators": "EXIF verisi yok;Kamera bilgisi eksik",
  "GradcamImageBase64": "<base64 JPEG>",
  "ElaImageBase64":     "<base64 JPEG>",
  "FftImageBase64":     "<base64 JPEG>",
  "ProcessingTimeSeconds": 1.87,
  "Status": "Completed",
  "ErrorMessage": null
}
```

### result_queue → .NET (Outgoing — Failure)

```json
{
  "Id": "550e8400-e29b-41d4-a716-446655440000",
  "Status": "Failed",
  "ErrorMessage": "Görsel indirilemedi: 404 Not Found"
}
```

---

## Testing

### 1. Manual test from the RabbitMQ management UI

`http://localhost:15672` → **Queues** → `analysis_queue` → **Publish message**:

```json
{
  "id": "550e8400-e29b-41d4-a716-446655440000",
  "image_url": "https://blogger.googleusercontent.com/img/b/R29vZ2xl/AVvXsEgI8hbyGkUDAF7hItsu4gTbLgrcM7YJLvTEL494jT4TR_fK3YKb9FRiWd0ZZOWUFFB20ZsAkGAYDvcxR5d9WC7WTy29BnOCobwqhNlfSaDjam8POajCwHVRIJaC9pitYr9Zu1x4h30uWEbE/s1600/The_Last_Supper_Jacopo_Bassano_1542.jpg"
}
```

### 2. Expected worker log output

The following sample illustrates the original localized runtime messages and the sequence of parallel tasks. The log text is kept unchanged as a troubleshooting reference.

```
2024-01-15 10:23:01 [INFO] worker.main – [*] Dinleniyor → 'analysis_queue'
2024-01-15 10:23:05 [INFO] use_case.analyze_image – ▶ Yeni görev | ID: 550e8400-...
2024-01-15 10:23:05 [INFO] use_case.analyze_image –   ↓ İndiriliyor: https://...
2024-01-15 10:23:06 [INFO] orchestrator.parallel –   ⚡ Paralel analiz başlatıldı (4 thread)...
2024-01-15 10:23:06 [INFO] orchestrator.parallel –   ✓ FFT tamamlandı
2024-01-15 10:23:06 [INFO] orchestrator.parallel –   ✓ META tamamlandı
2024-01-15 10:23:07 [INFO] orchestrator.parallel –   ✓ ELA tamamlandı
2024-01-15 10:23:07 [INFO] orchestrator.parallel –   ✓ MODEL tamamlandı
2024-01-15 10:23:07 [INFO] use_case.analyze_image – ✔ Tamamlandı | ID: 550e8400-... | Süre: 2.1s
```

### 3. Benchmark

```bash
python benchmark.py --n 5
```

### 4. Horizontal scaling

The fixed `container_name` in the Compose definition prevents multiple replicas. Before attempting horizontal scaling, remove this field from the worker service definition and account for the model memory required by each individual replica.

### Check a deployment before interpreting scores

Training notebooks assign real = 0 and fake = 1. The current service uses index 0 as its fake score. The filename alone cannot establish that the same checkpoint is deployed. Do not interpret a score as proof of authenticity or transfer training metrics to the live system.

Use **trusted local files only** in the worker environment. Keep weights and labeled samples outside Git:

```sh
python check_checkpoint.py --weights /local/deployed.pth --reference /local/training.pth \
  --real /local/camera.jpg --fake /local/generated.png
```

Provide multiple known examples per class. The script checks file identity, rejects identical images across labels, and prints both raw class probabilities using the worker preprocessing. A mismatch stops the check. Omitting the reference permits inspection only. Review provenance and label metadata before changing the service; a few predictions are not an evaluation set.

## Production considerations

The following snippets are recommendations for strengthening production queue handling, not a claim that every example is implemented in this version of the worker.

### Dead Letter Queue (DLX)

```python
channel.queue_declare(
    queue     = "analysis_queue",
    durable   = True,
    arguments = {
        "x-dead-letter-exchange":    "dlx.direct",
        "x-dead-letter-routing-key": "analysis.failed",
        "x-message-ttl":             86_400_000,  # 24 hours
    },
)
```

### Idempotency (on the .NET side)

```sql
UPDATE AnalysisResults
SET    Status = 'Completed', ...
WHERE  Id = @Id AND Status = 'Processing'
-- Update only when the status is 'Processing'
```

### Retry Header

```python
retry_count = int(properties.headers.get("x-retry-count", 0))
if retry_count >= 3:
    ch.basic_nack(delivery_tag=method.delivery_tag, requeue=False)
    return
```

---

## Troubleshooting

```bash
# Queue status
docker compose exec rabbitmq rabbitmqctl list_queues name messages consumers

# Worker logs
docker compose logs -f python-worker

# Restart worker
docker compose restart python-worker

# Stop services
docker compose down
```

---

## Contact

**Project maintainers:** [alikorogluts](https://github.com/alikorogluts) · [cihanoren](https://github.com/cihanoren)  
**Report an issue:** [GitHub Issues](https://github.com/alikorogluts/truvalens-worker/issues)
