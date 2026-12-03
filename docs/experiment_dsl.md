# Experiment YAML DSL

Experiments mirror Data Concierge pipeline YAML ergonomics.

## Top-level fields

| Field | Required | Description |
|-------|----------|-------------|
| `name` | yes | Unique experiment name |
| `description` | no | Human-readable summary |
| `groups` | no | List of labels for UI filter |
| `default_training_env` | no | Training env profile name |
| `default_load_env` | no | Load env profile name |
| `context_schema` | no | Run parameter schema (UI + CLI) |
| `nodes` | yes | Step definitions |
| `edges` | no | DAG edges (`from` / `to`) |

## Templating

Use `{{ ctx.param }}` in step `params`; resolved at run time from merged context.

## Example

See `examples/experiments/weather_temp_lgbm.yaml` for a production template.

## CLI

```bash
model-lounge experiment validate /path/to/examples/experiments/weather_temp_lgbm.yaml
model-lounge experiment load examples/experiments/ --confirm
model-lounge run trigger weather_temp_lgbm -c '{"signal_slug":"weather"}'
```

In Kubernetes, experiment templates ship via config-assets and auto-load into Postgres on API startup.
