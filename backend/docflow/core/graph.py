"""Static pipeline validation and topological ordering."""

from __future__ import annotations

from collections import defaultdict, deque
from dataclasses import dataclass, field

from pydantic import BaseModel, ValidationError

from docflow.core.ports import is_compatible
from docflow.core.registry import PluginRegistry
from docflow.schemas.pipeline import (
    EdgeSpec,
    PipelineSpec,
    ValidationIssue,
    ValidationResult,
)


class PipelineValidationError(Exception):
    def __init__(self, issues: list[ValidationIssue]) -> None:
        self.issues = issues
        super().__init__("; ".join(i.message for i in issues))


@dataclass
class CompiledPipeline:
    """A validated pipeline ready for execution."""

    spec: PipelineSpec
    order: list[str]
    configs: dict[str, BaseModel]
    # node_id -> input port -> (source node, source port)
    incoming: dict[str, dict[str, tuple[str, str]]] = field(default_factory=dict)

    batch_provider: str | None = None  # node id of the batch-providing source node, if any

    def plugin_of(self, node_id: str) -> str:
        return next(n.plugin for n in self.spec.nodes if n.id == node_id)


def topological_order(node_ids: list[str], edges: list[EdgeSpec]) -> list[str] | None:
    """Kahn's algorithm. Stable w.r.t. ``node_ids`` order. Returns ``None`` on a cycle."""
    indegree = {n: 0 for n in node_ids}
    children: dict[str, list[str]] = defaultdict(list)
    for e in edges:
        if e.source in indegree and e.target in indegree:
            children[e.source].append(e.target)
            indegree[e.target] += 1
    queue = deque(n for n in node_ids if indegree[n] == 0)
    order: list[str] = []
    while queue:
        node = queue.popleft()
        order.append(node)
        for child in children[node]:
            indegree[child] -= 1
            if indegree[child] == 0:
                queue.append(child)
    return order if len(order) == len(node_ids) else None


def compile_pipeline(spec: PipelineSpec, registry: PluginRegistry) -> CompiledPipeline:
    """Validate ``spec`` and return a :class:`CompiledPipeline`, or raise with all issues."""
    issues: list[ValidationIssue] = []
    nodes = {}
    configs: dict[str, BaseModel] = {}

    if not spec.nodes:
        issues.append(ValidationIssue(message="Pipeline has no nodes."))

    for node in spec.nodes:
        if node.id in nodes:
            issues.append(
                ValidationIssue(message=f"Duplicate node id {node.id!r}.", node_id=node.id)
            )
            continue
        nodes[node.id] = node
        if node.plugin not in registry:
            issues.append(
                ValidationIssue(message=f"Unknown plugin {node.plugin!r}.", node_id=node.id)
            )
            continue
        proc = registry.get(node.plugin)
        try:
            configs[node.id] = proc.parse_config(node.config)
        except ValidationError as exc:
            for err in exc.errors():
                loc = ".".join(str(p) for p in err["loc"])
                issues.append(
                    ValidationIssue(
                        message=f"{proc.name}: invalid config {loc!r}: {err['msg']}",
                        node_id=node.id,
                        field=loc or None,
                    )
                )

    incoming: dict[str, dict[str, tuple[str, str]]] = defaultdict(dict)
    for idx, edge in enumerate(spec.edges):
        src, dst = nodes.get(edge.source), nodes.get(edge.target)
        if src is None or dst is None:
            issues.append(
                ValidationIssue(message="Edge references a missing node.", edge_index=idx)
            )
            continue
        if src.plugin not in registry or dst.plugin not in registry:
            continue  # already reported
        src_proc, dst_proc = registry.get(src.plugin), registry.get(dst.plugin)
        out_port = src_proc.output_port(edge.source_port)
        in_port = dst_proc.input_port(edge.target_port)
        if out_port is None:
            issues.append(
                ValidationIssue(
                    message=f"{src_proc.name} has no output {edge.source_port!r}.",
                    node_id=src.id,
                    edge_index=idx,
                )
            )
            continue
        if in_port is None:
            issues.append(
                ValidationIssue(
                    message=f"{dst_proc.name} has no input {edge.target_port!r}.",
                    node_id=dst.id,
                    edge_index=idx,
                )
            )
            continue
        if not is_compatible(out_port.type, in_port.type):
            issues.append(
                ValidationIssue(
                    message=(
                        f"Type mismatch: {src_proc.name}.{out_port.name} ({out_port.type}) "
                        f"cannot feed {dst_proc.name}.{in_port.name} ({in_port.type})."
                    ),
                    node_id=dst.id,
                    edge_index=idx,
                )
            )
            continue
        if edge.target_port in incoming[dst.id]:
            issues.append(
                ValidationIssue(
                    message=f"{dst_proc.name}.{in_port.name} has more than one connection.",
                    node_id=dst.id,
                    edge_index=idx,
                )
            )
            continue
        incoming[dst.id][edge.target_port] = (src.id, edge.source_port)

    for node in nodes.values():
        if node.plugin not in registry:
            continue
        proc = registry.get(node.plugin)
        for port in proc.inputs:
            if not port.optional and port.name not in incoming[node.id]:
                issues.append(
                    ValidationIssue(
                        message=f"{proc.name}: required input {port.label or port.name!r} "
                        "is not connected.",
                        node_id=node.id,
                    )
                )

    providers = [
        n.id
        for n in nodes.values()
        if n.plugin in registry and registry.get(n.plugin).provides_batch
    ]
    if len(providers) > 1:
        issues.append(
            ValidationIssue(
                message="Only one batch-providing source node (e.g. IIIF importer) is allowed.",
                node_id=providers[1],
            )
        )

    order = topological_order(list(nodes), spec.edges)
    if order is None:
        issues.append(ValidationIssue(message="Pipeline contains a cycle."))
        order = []

    if issues:
        raise PipelineValidationError(issues)
    return CompiledPipeline(
        spec=spec,
        order=order,
        configs=configs,
        incoming=dict(incoming),
        batch_provider=providers[0] if providers else None,
    )


def validate_pipeline(spec: PipelineSpec, registry: PluginRegistry) -> ValidationResult:
    try:
        compiled = compile_pipeline(spec, registry)
    except PipelineValidationError as exc:
        return ValidationResult(valid=False, issues=exc.issues)
    return ValidationResult(valid=True, order=compiled.order)
