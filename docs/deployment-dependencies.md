# Deployment dependencies

A deployment can declare typed dependencies on other deployments. This makes cross-model
relationships (e.g. a multiplier model that must be scaled by a base-rate model) explicit,
visible in the UI, and enforced at serving time — instead of being a hidden, hardcoded name.

## The concept

Two facts are kept separate:

- **What's required** is intrinsic to the model and derived from its training target
  (artifact metadata). A model with `target_column = log_rate_multiplier` *requires* a
  `rate_base` provider.
- **How it's satisfied** is a deploy-time choice stored on the deployment: which other
  deployment fills each role.

```json
// inference_deployments.dependencies
[{ "role": "rate_base", "target_deployment": "weather_temp_lgbm" }]
```

Resolution is **by name → active deployment** (same indirection as `resolve_endpoint`), so a
base model can be re-trained/re-deployed without touching the dependent — unless the name
itself changes.

```mermaid
flowchart LR
  M4["calendar_property_m4<br/>artifact requires [rate_base]<br/>dependency: rate_base → weather_temp_lgbm"]
  M1["weather_temp_lgbm (active, ready)"]
  M4 -- "resolve rate_base by name → active" --> M1
  M4 -. "unresolved ⇒ 424 fail fast" .-> caller[(scoring caller)]
```

## Roles

| Role | Required by | Meaning |
|------|-------------|---------|
| `rate_base` | models with `target_column = log_rate_multiplier` (e.g. M4) | Model (M1) deployment that supplies the property base rate the multiplier is scaled against. |

Add new roles in `serving/dependencies.py` (`_REQUIRED_ROLES_BY_TARGET`).

## Lifecycle

- **Create:** `POST /api/v1/deployments` accepts an optional `dependencies` list.
- **Edit:** `PUT /api/v1/deployments/{id}/dependencies` repoints without redeploying the
  dependent (needed because base-model names are versioned, e.g. `…_m1_v3` → `…_m1_v4`).
- **Omitted on a multiplier model:** the deployment is created **UNSATISFIED** (red badge);
  the model page suggests candidates you confirm. No silent wiring.

## Runtime

`score_rate_calendar` reads the M4 deployment's `rate_base` dependency, resolves the active
target, and predicts the base rate. If the dependency is missing or its target isn't active
— and the property payload has no `extracted_rate_per_night` fallback — it raises **`424`**
with a message naming the model and the unresolved target, instead of silently returning
null rates. (Comp scoring that already supplies a `base_rate_override` skips this.)

## UI

- **Deployments table:** a chip under the model name — green `rate_base → weather_temp_lgbm`
  or red `rate_base: UNSATISFIED`.
- **Model detail:** a Dependencies section to repoint each role inline, plus a reverse
  **Used as base by** list. Deleting a deployment that others depend on warns first.
