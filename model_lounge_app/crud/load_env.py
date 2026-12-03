from __future__ import annotations

import uuid

from sqlalchemy.orm import Session, joinedload

from model_lounge_app.database.models.load_env import LoadEnv
from model_lounge_app.database.models.load_env_variable import LoadEnvVariable


def list_all(db: Session) -> list[LoadEnv]:
    return db.query(LoadEnv).options(joinedload(LoadEnv.variables)).order_by(LoadEnv.name).all()


def get_by_id(db: Session, env_id: str) -> LoadEnv | None:
    return db.query(LoadEnv).options(joinedload(LoadEnv.variables)).filter(LoadEnv.id == env_id).first()


def get_by_name(db: Session, name: str) -> LoadEnv | None:
    return db.query(LoadEnv).filter(LoadEnv.name == name).first()


def get_by_name_with_variables(db: Session, name: str) -> LoadEnv | None:
    return db.query(LoadEnv).options(joinedload(LoadEnv.variables)).filter(LoadEnv.name == name).first()


def create(db: Session, *, name: str, description: str | None = None) -> LoadEnv:
    row = LoadEnv(id=str(uuid.uuid4()), name=name.strip(), description=description)
    db.add(row)
    db.flush()
    return row


def update_variables(db: Session, env_id: str, variables: dict[str, str]) -> LoadEnv | None:
    row = get_by_id(db, env_id)
    if row is None:
        return None
    by_key = {v.key: v for v in row.variables}
    for key, value in variables.items():
        if key in by_key:
            by_key[key].value = value
        else:
            db.add(LoadEnvVariable(id=str(uuid.uuid4()), load_env_id=env_id, key=key, value=value))
    db.flush()
    return row


def delete(db: Session, env_id: str) -> bool:
    row = db.query(LoadEnv).filter(LoadEnv.id == env_id).first()
    if row is None:
        return False
    db.delete(row)
    return True
