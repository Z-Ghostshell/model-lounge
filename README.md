# Model Lounge

Model Lounge trains tabular models, keeps the artifacts, and serves predictions. It reads signal rows from [Data Concierge](https://github.com/Z-Ghostshell/data-concierge) and can run next to it.

The example experiment `examples/experiments/weather_temp_lgbm.yaml` trains a small LightGBM model on the weather signal that the Data Concierge weather pipeline writes (`temp_max_c` from `temp_min_c` and `precip_mm`).

## Quickstart

```sh
make up
```

That starts Postgres on port 5438, applies migrations, loads the example experiment, and serves the UI at http://localhost:3042. The API is at http://localhost:8031.

To run Data Concierge in the same compose project, check out that repo next to this one and:

```sh
make up-dc
```

`DATA_CONCIERGE_DIR` overrides the path (the default is `../data-concierge`). Load and trigger the weather pipeline in Data Concierge first, then trigger `weather_temp_lgbm` from the Model Lounge UI or:

```sh
docker compose exec api run trigger weather_temp_lgbm
```

## Local Python and Node

Requires Python 3.11 or 3.12, [uv](https://docs.astral.sh/uv/), and Node 20.

```sh
make install
make test
make lint
make fe-dev
```

`make fe-dev` serves the UI at http://localhost:3042 and proxies `/api` to http://localhost:8031.

```sh
docker compose up postgres -d
export DATABASE_URL=postgresql://postgres:postgres@localhost:5438/model_lounge
uv run model-lounge database upgrade
uv run model-lounge server start
```

## Configuration

See `.env.example`.

| Variable | Purpose |
| --- | --- |
| `DATABASE_URL` | Model Lounge database. |
| `DATA_CONCIERGE_BASE_URL` | Data Concierge API used by `source.dc_*` steps. |
| `DATA_CONCIERGE_ADMIN_API_KEY` | Optional admin key for Concierge writes. |
| `EXPERIMENTS_CONFIG_DIR` | Experiments loaded on startup. Default in the image is `/app/examples/experiments`. |
| `ARTIFACT_LOCAL_ROOT` | Where training artifacts are written. |
| `MODEL_LOUNGE_ADMIN_API_KEY` | Protects admin routes. Empty allows local use. |

## Layout

```text
model_lounge_app/     API, steps, serving
alembic/              schema migrations
examples/experiments/ experiments you can load
frontend/             React UI
tests/
```

## License

MIT. See [LICENSE](LICENSE).
