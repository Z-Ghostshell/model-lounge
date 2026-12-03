from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session

from model_lounge_app.config_keys import LOAD_ENV_KEYS, SECRET_KEYS
from model_lounge_app.config_resolver import mask_secret
from model_lounge_app.crud import load_env as load_env_crud
from model_lounge_app.database.connection import get_db
from model_lounge_app.deps.admin import require_admin_key
from model_lounge_app.schemas.load_env import (
    LoadEnvCreateRequest,
    LoadEnvDetail,
    LoadEnvSummary,
    LoadEnvUpdateRequest,
    LoadEnvVariableItem,
    LoadEnvVariablesBulkUpdate,
)

router = APIRouter(prefix="/api/v1/load-envs", tags=["load-envs"])


def _variable_items(variables: list) -> list[LoadEnvVariableItem]:
    by_key = {v.key: v for v in variables}
    items: list[LoadEnvVariableItem] = []
    for key in LOAD_ENV_KEYS:
        row = by_key.get(key)
        value = row.value if row else ""
        is_secret = key in SECRET_KEYS
        items.append(
            LoadEnvVariableItem(
                key=key,
                value="" if is_secret else value,
                value_masked=mask_secret(value) if is_secret and value.strip() else None,
                is_secret=is_secret,
            )
        )
    return items


def _to_summary(row) -> LoadEnvSummary:
    return LoadEnvSummary(
        id=row.id,
        name=row.name,
        description=row.description,
        variable_count=len([v for v in row.variables if v.value.strip()]),
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


@router.get("", response_model=list[LoadEnvSummary])
def list_load_envs(db: Session = Depends(get_db)) -> list[LoadEnvSummary]:
    return [_to_summary(r) for r in load_env_crud.list_all(db)]


@router.post("", response_model=LoadEnvDetail, status_code=status.HTTP_201_CREATED)
def create_load_env(
    payload: LoadEnvCreateRequest,
    db: Session = Depends(get_db),
    _: None = Depends(require_admin_key),
) -> LoadEnvDetail:
    name = payload.name.strip()
    if load_env_crud.get_by_name(db, name):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Profile {name!r} already exists")
    row = load_env_crud.create(db, name=name, description=payload.description)
    db.commit()
    row = load_env_crud.get_by_id(db, row.id)
    assert row is not None
    return LoadEnvDetail(**_to_summary(row).model_dump(), variables=_variable_items(row.variables))


@router.get("/{env_id}", response_model=LoadEnvDetail)
def get_load_env(env_id: str, db: Session = Depends(get_db)) -> LoadEnvDetail:
    row = load_env_crud.get_by_id(db, env_id)
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Load environment not found")
    return LoadEnvDetail(**_to_summary(row).model_dump(), variables=_variable_items(row.variables))


@router.patch("/{env_id}", response_model=LoadEnvDetail)
def update_load_env(
    env_id: str,
    payload: LoadEnvUpdateRequest,
    db: Session = Depends(get_db),
    _: None = Depends(require_admin_key),
) -> LoadEnvDetail:
    row = load_env_crud.get_by_id(db, env_id)
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Load environment not found")
    if payload.description is not None:
        row.description = payload.description
    db.commit()
    row = load_env_crud.get_by_id(db, env_id)
    assert row is not None
    return LoadEnvDetail(**_to_summary(row).model_dump(), variables=_variable_items(row.variables))


@router.put("/{env_id}/variables", response_model=LoadEnvDetail)
def update_load_env_variables(
    env_id: str,
    payload: LoadEnvVariablesBulkUpdate,
    db: Session = Depends(get_db),
    _: None = Depends(require_admin_key),
) -> LoadEnvDetail:
    updates = {item.key: item.value for item in payload.variables if item.key in LOAD_ENV_KEYS}
    row = load_env_crud.update_variables(db, env_id, updates)
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Load environment not found")
    db.commit()
    row = load_env_crud.get_by_id(db, env_id)
    assert row is not None
    return LoadEnvDetail(**_to_summary(row).model_dump(), variables=_variable_items(row.variables))


@router.delete("/{env_id}", status_code=status.HTTP_204_NO_CONTENT, response_model=None)
def delete_load_env(
    env_id: str,
    db: Session = Depends(get_db),
    _: None = Depends(require_admin_key),
) -> Response:
    if not load_env_crud.delete(db, env_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Load environment not found")
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
