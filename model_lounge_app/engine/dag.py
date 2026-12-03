"""DAG resolution utilities."""

from __future__ import annotations

from collections import defaultdict

from model_lounge_app.schemas.experiment import EdgeDefinition, StepDefinition


class DAGError(Exception):
    pass


def build_adjacency(nodes: list[StepDefinition], edges: list[EdgeDefinition]) -> tuple[dict[str, list[str]], dict[str, list[str]]]:
    node_ids = {n.id for n in nodes}
    forward: dict[str, list[str]] = defaultdict(list)
    reverse: dict[str, list[str]] = defaultdict(list)

    for edge in edges:
        if edge.source not in node_ids or edge.target not in node_ids:
            continue
        forward[edge.source].append(edge.target)
        reverse[edge.target].append(edge.source)

    return dict(forward), dict(reverse)


def topological_sort(nodes: list[StepDefinition], edges: list[EdgeDefinition]) -> list[str]:
    node_ids = [n.id for n in nodes]
    forward, _ = build_adjacency(nodes, edges)

    in_degree: dict[str, int] = dict.fromkeys(node_ids, 0)
    for _src, targets in forward.items():
        for tgt in targets:
            in_degree[tgt] += 1

    queue = [nid for nid in node_ids if in_degree[nid] == 0]
    result: list[str] = []

    while queue:
        queue.sort()
        node = queue.pop(0)
        result.append(node)
        for neighbor in forward.get(node, []):
            in_degree[neighbor] -= 1
            if in_degree[neighbor] == 0:
                queue.append(neighbor)

    if len(result) != len(node_ids):
        raise DAGError("Cycle detected in experiment DAG")

    return result


def get_execution_plan(
    nodes: list[StepDefinition],
    edges: list[EdgeDefinition],
    target_step_id: str | None = None,
) -> list[str]:
    full_order = topological_sort(nodes, edges)

    if target_step_id is None:
        return full_order

    _, reverse = build_adjacency(nodes, edges)
    needed: set[str] = set()

    def _collect_upstream(nid: str) -> None:
        if nid in needed:
            return
        needed.add(nid)
        for dep in reverse.get(nid, []):
            _collect_upstream(dep)

    _collect_upstream(target_step_id)
    return [nid for nid in full_order if nid in needed]


def get_parallel_groups(
    nodes: list[StepDefinition],
    edges: list[EdgeDefinition],
    execution_plan: list[str],
) -> list[list[str]]:
    plan_set = set(execution_plan)
    forward, _ = build_adjacency(nodes, edges)

    in_degree: dict[str, int] = dict.fromkeys(execution_plan, 0)
    for src in execution_plan:
        for tgt in forward.get(src, []):
            if tgt in plan_set:
                in_degree[tgt] += 1

    groups: list[list[str]] = []
    remaining = set(execution_plan)

    while remaining:
        layer = sorted(nid for nid in remaining if in_degree[nid] == 0)
        if not layer:
            raise DAGError("Cycle detected during parallel grouping")
        groups.append(layer)
        for nid in layer:
            remaining.remove(nid)
            for tgt in forward.get(nid, []):
                if tgt in remaining:
                    in_degree[tgt] -= 1

    return groups


def build_edge_map(edges: list[EdgeDefinition]) -> dict[str, list[EdgeDefinition]]:
    result: dict[str, list[EdgeDefinition]] = defaultdict(list)
    for edge in edges:
        result[edge.target].append(edge)
    return dict(result)


def get_downstream_step_ids(
    nodes: list[StepDefinition],
    edges: list[EdgeDefinition],
    step_id: str,
    execution_plan: list[str] | None = None,
) -> set[str]:
    forward, _ = build_adjacency(nodes, edges)
    downstream: set[str] = set()
    queue = list(forward.get(step_id, []))
    while queue:
        nid = queue.pop(0)
        if nid in downstream:
            continue
        downstream.add(nid)
        queue.extend(forward.get(nid, []))
    if execution_plan is not None:
        downstream &= set(execution_plan)
    return downstream


def get_cancel_step_ids(
    nodes: list[StepDefinition],
    edges: list[EdgeDefinition],
    step_id: str,
    execution_plan: list[str],
) -> set[str]:
    return {step_id} | get_downstream_step_ids(nodes, edges, step_id, execution_plan)
