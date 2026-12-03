"""Experiment group labels for list/filter."""

from __future__ import annotations

from sqlalchemy.orm import Query, Session

from model_lounge_app.database.models.experiment import Experiment

UNGROUPED = "__ungrouped__"


def normalize_groups(groups: list[str] | None) -> list[str]:
    if not groups:
        return []
    seen: set[str] = set()
    out: list[str] = []
    for g in groups:
        if not isinstance(g, str):
            continue
        trimmed = g.strip()
        if trimmed and trimmed not in seen:
            seen.add(trimmed)
            out.append(trimmed)
    return out


def experiment_groups_from_db(groups: list[str] | None) -> list[str]:
    return list(groups or [])


def list_distinct_groups(db: Session) -> list[str]:
    rows = db.query(Experiment.groups).all()
    seen: set[str] = set()
    for (groups,) in rows:
        for g in experiment_groups_from_db(groups):
            seen.add(g)
    return sorted(seen)


def apply_group_filter(query: Query, group: str | None) -> Query:
    if not group:
        return query
    if group == UNGROUPED:
        return query.filter((Experiment.groups == []) | (Experiment.groups.is_(None)))
    return query.filter(Experiment.groups.contains([group]))
