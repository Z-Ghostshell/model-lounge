# Data Concierge integration

Model Lounge reads signals and feature rows from Data Concierge over HTTP.

## Settings

| Env var | Default | Purpose |
|---------|---------|---------|
| `DATA_CONCIERGE_BASE_URL` | `http://localhost:8030` | DC API base |
| `DATA_CONCIERGE_ADMIN_API_KEY` | (empty) | Optional admin header for protected endpoints |

## Endpoints used

| DC path | Model Lounge usage |
|---------|-------------------|
| `GET /api/v1/signals/entities` | Catalog browse (`source.dc_signal_list`, UI `/features`) |
| `GET /api/v1/signals/entities/{slug}/rows` | Sample/export steps |

## Client module

`model_lounge_app/dc_client/client.py` — async httpx wrapper.

## UI proxy

`GET /api/v1/features/*` proxies DC reads so the frontend can use a single origin in production (Istio routes `/api` to Model Lounge).
