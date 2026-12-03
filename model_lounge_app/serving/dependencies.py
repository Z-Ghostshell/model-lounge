"""Deployment dependency model: roles a deployment requires and how they're satisfied.

A multiplier model (target_column="log_rate_multiplier") predicts a multiplier, not
dollars, so it *requires* a ``rate_base`` provider deployment to scale against. The
artifact declares the required roles (derived from its training target); the deployment
declares which other deployment satisfies each role:

    [{"role": "rate_base", "target_deployment": "weather_temp_lgbm"}]

Model Lounge resolves these at serving time by name (to the active deployment), so a
base model can be re-versioned without touching the multiplier deployment unless the
name itself changes.
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from model_lounge_app.database.enums import DeploymentStatus
from model_lounge_app.database.models.inference_deployment import InferenceDeployment
from model_lounge_app.database.models.model_artifact import ModelArtifact

RATE_BASE_ROLE = "rate_base"
LOG_RATE_MULTIPLIER_TARGET = "log_rate_multiplier"

# Maps a model's training target to the dependency roles it requires at serving time.
_REQUIRED_ROLES_BY_TARGET: dict[str, tuple[str, ...]] = {
    LOG_RATE_MULTIPLIER_TARGET: (RATE_BASE_ROLE,),
}


def required_roles_for_metadata(metadata: dict | None) -> list[str]:
    target = str((metadata or {}).get("target_column") or "")
    return list(_REQUIRED_ROLES_BY_TARGET.get(target, ()))


def required_roles_for_artifact(artifact: ModelArtifact | None) -> list[str]:
    return required_roles_for_metadata(artifact.metadata_ if artifact else None)


def normalize_dependencies(raw: object) -> list[dict[str, str]]:
    out: list[dict[str, str]] = []
    if not isinstance(raw, list):
        return out
    for item in raw:
        if not isinstance(item, dict):
            continue
        role = str(item.get("role") or "").strip()
        target = str(item.get("target_deployment") or "").strip()
        if role and target:
            out.append({"role": role, "target_deployment": target})
    return out


def dependency_for_role(deployment: InferenceDeployment, role: str) -> dict[str, str] | None:
    for dep in normalize_dependencies(deployment.dependencies):
        if dep["role"] == role:
            return dep
    return None


def _active_deployment(db: Session, name: str) -> InferenceDeployment | None:
    return (
        db.query(InferenceDeployment)
        .filter(InferenceDeployment.name == name, InferenceDeployment.active.is_(True))
        .order_by(InferenceDeployment.updated_at.desc())
        .first()
    )


def dependency_status(
    db: Session,
    deployment: InferenceDeployment,
    artifact: ModelArtifact | None,
) -> list[dict]:
    """Per-role view: what's required, what satisfies it, and whether it resolves."""
    required = set(required_roles_for_artifact(artifact))
    declared = normalize_dependencies(deployment.dependencies)
    declared_roles = {d["role"] for d in declared}

    statuses: list[dict] = []
    for dep in declared:
        target = _active_deployment(db, dep["target_deployment"])
        if target is None:
            satisfied, detail = False, f"no active deployment named {dep['target_deployment']!r}"
        elif target.status != DeploymentStatus.READY.value:
            satisfied, detail = False, f"target not ready (status={target.status})"
        else:
            satisfied, detail = True, None
        statuses.append(
            {
                "role": dep["role"],
                "target_deployment": dep["target_deployment"],
                "required": dep["role"] in required,
                "satisfied": satisfied,
                "detail": detail,
            }
        )

    for role in sorted(required - declared_roles):
        statuses.append(
            {
                "role": role,
                "target_deployment": None,
                "required": True,
                "satisfied": False,
                "detail": "no dependency declared",
            }
        )
    return statuses


def dependents(db: Session, name: str) -> list[dict]:
    """Deployments that declare a dependency targeting ``name`` (reverse lookup)."""
    rows = db.query(InferenceDeployment).filter(InferenceDeployment.dependencies.isnot(None)).all()
    out: list[dict] = []
    for row in rows:
        for dep in normalize_dependencies(row.dependencies):
            if dep["target_deployment"] == name:
                out.append({"id": row.id, "name": row.name, "version": row.version, "role": dep["role"]})
    return out
