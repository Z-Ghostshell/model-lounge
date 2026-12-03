from __future__ import annotations

import uuid

from sqlalchemy.orm import Session, joinedload

from model_lounge_app.database.models.training_env import TrainingEnv
from model_lounge_app.database.models.training_env_variable import TrainingEnvVariable


def list_all(db: Session) -> list[TrainingEnv]:
    return db.query(TrainingEnv).options(joinedload(TrainingEnv.variables)).order_by(TrainingEnv.name).all()


def get_by_id(db: Session, env_id: str) -> TrainingEnv | None:
    return db.query(TrainingEnv).options(joinedload(TrainingEnv.variables)).filter(TrainingEnv.id == env_id).first()


def get_by_name(db: Session, name: str) -> TrainingEnv | None:
    return db.query(TrainingEnv).filter(TrainingEnv.name == name).first()


def get_by_name_with_variables(db: Session, name: str) -> TrainingEnv | None:
    return db.query(TrainingEnv).options(joinedload(TrainingEnv.variables)).filter(TrainingEnv.name == name).first()


def create(db: Session, *, name: str, description: str | None = None) -> TrainingEnv:
    row = TrainingEnv(id=str(uuid.uuid4()), name=name.strip(), description=description)
    db.add(row)
    db.flush()
    return row


def update_variables(db: Session, env_id: str, variables: dict[str, str]) -> TrainingEnv | None:
    row = get_by_id(db, env_id)
    if row is None:
        return None
    by_key = {v.key: v for v in row.variables}
    for key, value in variables.items():
        if key in by_key:
            by_key[key].value = value
        else:
            db.add(TrainingEnvVariable(id=str(uuid.uuid4()), training_env_id=env_id, key=key, value=value))
    db.flush()
    return row


def delete(db: Session, env_id: str) -> bool:
    row = db.query(TrainingEnv).filter(TrainingEnv.id == env_id).first()
    if row is None:
        return False
    db.delete(row)
    return True
