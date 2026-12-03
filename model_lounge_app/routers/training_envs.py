from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session

from model_lounge_app.config_keys import SECRET_KEYS, TRAINING_ENV_KEYS
from model_lounge_app.config_resolver import mask_secret
from model_lounge_app.crud import training_env as training_env_crud
from model_lounge_app.database.connection import get_db
from model_lounge_app.deps.admin import require_admin_key
from model_lounge_app.schemas.training_env import (
    TrainingEnvCreateRequest,
    TrainingEnvDetail,
    TrainingEnvSummary,
    TrainingEnvUpdateRequest,
    TrainingEnvVariableItem,
    TrainingEnvVariablesBulkUpdate,
)

router = APIRouter(prefix="/api/v1/training-envs", tags=["training-envs"])


def _variable_items(variables: list) -> list[TrainingEnvVariableItem]:
    by_key = {v.key: v for v in variables}
    items: list[TrainingEnvVariableItem] = []
    for key in TRAINING_ENV_KEYS:
        row = by_key.get(key)
        value = row.value if row else ""
        is_secret = key in SECRET_KEYS
        items.append(
            TrainingEnvVariableItem(
                key=key,
                value="" if is_secret else value,
                value_masked=mask_secret(value) if is_secret and value.strip() else None,
                is_secret=is_secret,
            )
        )
    return items


def _to_summary(row) -> TrainingEnvSummary:
    return TrainingEnvSummary(
        id=row.id,
        name=row.name,
        description=row.description,
        variable_count=len([v for v in row.variables if v.value.strip()]),
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


@router.get("", response_model=list[TrainingEnvSummary])
def list_training_envs(db: Session = Depends(get_db)) -> list[TrainingEnvSummary]:
    return [_to_summary(r) for r in training_env_crud.list_all(db)]


@router.post("", response_model=TrainingEnvDetail, status_code=status.HTTP_201_CREATED)
def create_training_env(
    payload: TrainingEnvCreateRequest,
    db: Session = Depends(get_db),
    _: None = Depends(require_admin_key),
) -> TrainingEnvDetail:
    name = payload.name.strip()
    if training_env_crud.get_by_name(db, name):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Profile {name!r} already exists")
    row = training_env_crud.create(db, name=name, description=payload.description)
    db.commit()
    row = training_env_crud.get_by_id(db, row.id)
    assert row is not None
    return TrainingEnvDetail(**_to_summary(row).model_dump(), variables=_variable_items(row.variables))


@router.get("/{env_id}", response_model=TrainingEnvDetail)
def get_training_env(env_id: str, db: Session = Depends(get_db)) -> TrainingEnvDetail:
    row = training_env_crud.get_by_id(db, env_id)
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Training environment not found")
    return TrainingEnvDetail(**_to_summary(row).model_dump(), variables=_variable_items(row.variables))


@router.patch("/{env_id}", response_model=TrainingEnvDetail)
def update_training_env(
    env_id: str,
    payload: TrainingEnvUpdateRequest,
    db: Session = Depends(get_db),
    _: None = Depends(require_admin_key),
) -> TrainingEnvDetail:
    row = training_env_crud.get_by_id(db, env_id)
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Training environment not found")
    if payload.description is not None:
        row.description = payload.description
    db.commit()
    row = training_env_crud.get_by_id(db, env_id)
    assert row is not None
    return TrainingEnvDetail(**_to_summary(row).model_dump(), variables=_variable_items(row.variables))


@router.put("/{env_id}/variables", response_model=TrainingEnvDetail)
def update_training_env_variables(
    env_id: str,
    payload: TrainingEnvVariablesBulkUpdate,
    db: Session = Depends(get_db),
    _: None = Depends(require_admin_key),
) -> TrainingEnvDetail:
    updates = {item.key: item.value for item in payload.variables if item.key in TRAINING_ENV_KEYS}
    row = training_env_crud.update_variables(db, env_id, updates)
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Training environment not found")
    db.commit()
    row = training_env_crud.get_by_id(db, env_id)
    assert row is not None
    return TrainingEnvDetail(**_to_summary(row).model_dump(), variables=_variable_items(row.variables))


@router.delete("/{env_id}", status_code=status.HTTP_204_NO_CONTENT, response_model=None)
def delete_training_env(
    env_id: str,
    db: Session = Depends(get_db),
    _: None = Depends(require_admin_key),
) -> Response:
    if not training_env_crud.delete(db, env_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Training environment not found")
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
