"""Configurable Schema / Rule Mapper.

Turns a flat list of detected elements (e.g. the Glyph Extractor's boxes) into a structured
document: every element is classified with simple geometric rules (CSV or JSON), elements are
grouped spatially into lines / rows / staves (or columns) and emitted as JSON and XML.

Mapping rules - first matching rule wins, unmatched elements get ``default_label``.
CSV (header required; omit unused columns; empty cells = no limit). Columns:
``label, min_width, max_width, min_height, max_height, min_aspect, max_aspect, min_area,
max_area``::

    label,min_aspect,max_area
    stroke_h,4,

JSON: ``[{"label": "stroke_h", "min_aspect": 4}, ...]``  (aspect = width / height)
"""

from __future__ import annotations

import csv
import io
import json
from typing import Literal
from xml.etree import ElementTree as ET

from pydantic import BaseModel, ConfigDict, Field, field_validator

from docflow.core import BaseProcessor, Port, PortType, ProcessContext

# Columns you don't need can be omitted from the CSV header.
DEFAULT_RULES = """label,min_aspect,max_aspect,max_area
dot,,,40
horizontal_stroke,4,,
vertical_stroke,,0.25,
"""

RULE_FIELDS = (
    "min_width",
    "max_width",
    "min_height",
    "max_height",
    "min_aspect",
    "max_aspect",
    "min_area",
    "max_area",
)


class MapperConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    group_by: Literal["line", "column"] = Field(
        "line", title="Group by", description="Rows (text lines, staves) or vertical columns."
    )
    tolerance: float = Field(
        0.3,
        ge=0.05,
        le=1.0,
        title="Min overlap",
        description=(
            "An element joins a line when its vertical extent (horizontal for columns) "
            "overlaps the line by at least this fraction of its own size."
        ),
        json_schema_extra={"x-step": 0.05},
    )
    group_element: str = Field(
        "line", pattern=r"^[A-Za-z_][\w.-]*$", max_length=40, title="Group element name"
    )
    root_element: str = Field(
        "document", pattern=r"^[A-Za-z_][\w.-]*$", max_length=40, title="Root element name"
    )
    default_label: str = Field("element", max_length=40, title="Default label")
    rules: str = Field(
        DEFAULT_RULES,
        max_length=20_000,
        title="Mapping rules (CSV or JSON)",
        description="First matching rule labels the element. aspect = width / height.",
        json_schema_extra={"x-widget": "textarea"},
    )

    @field_validator("rules")
    @classmethod
    def _parseable(cls, value: str) -> str:
        parse_rules(value)
        return value


def _num(value) -> float | None:
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    return float(value)


def parse_rules(text: str) -> list[dict]:
    text = text.strip()
    if not text:
        return []
    if text[0] in "[{":
        raw = json.loads(text)
        raw = raw.get("rules", []) if isinstance(raw, dict) else raw
    else:
        raw = list(csv.DictReader(io.StringIO(text)))
    rules = []
    for i, row in enumerate(raw):
        if not isinstance(row, dict) or not str(row.get("label", "")).strip():
            raise ValueError(f"rule {i + 1} needs a 'label'")
        unknown = set(row) - {"label", *RULE_FIELDS}
        if unknown:
            raise ValueError(f"rule {i + 1}: unknown column(s) {sorted(unknown)}")
        rules.append(
            {"label": str(row["label"]).strip()} | {f: _num(row.get(f)) for f in RULE_FIELDS}
        )
    return rules


def classify(element: dict, rules: list[dict], default: str) -> str:
    w, h = element["width"], element["height"]
    feats = {
        "width": w,
        "height": h,
        "aspect": w / h if h else float("inf"),
        "area": element.get("area", w * h),
    }
    for rule in rules:
        ok = True
        for feat in ("width", "height", "aspect", "area"):
            lo, hi = rule[f"min_{feat}"], rule[f"max_{feat}"]
            if (lo is not None and feats[feat] < lo) or (hi is not None and feats[feat] > hi):
                ok = False
                break
        if ok:
            return rule["label"]
    return default


def group(elements: list[dict], by: str, tolerance: float) -> list[list[dict]]:
    """Sweep-line grouping by extent overlap (robust to ascenders, dots and punctuation).

    Elements are visited top-to-bottom (left-to-right for columns); an element joins the
    current group if their extents overlap by >= ``tolerance`` x the element's own extent,
    and the group's extent grows to the union.
    """
    if not elements:
        return []
    if by == "line":
        start, extent, along = "y", "height", "x"
    else:
        start, extent, along = "x", "width", "y"
    groups: list[list[dict]] = []
    lo = hi = 0.0
    for e in sorted(elements, key=lambda e: (e[start], e[along])):
        e_lo, e_hi = e[start], e[start] + e[extent]
        overlap = min(hi, e_hi) - max(lo, e_lo)
        if groups and overlap >= tolerance * max(1, e[extent]):
            groups[-1].append(e)
            lo, hi = min(lo, e_lo), max(hi, e_hi)
        else:
            groups.append([e])
            lo, hi = e_lo, e_hi
    return [sorted(g, key=lambda e: e[along]) for g in groups]


class StructureMapper(BaseProcessor[MapperConfig]):
    id = "structure_mapper"
    name = "Structure Mapper"
    category = "Structure"
    description = (
        "Labels detected elements with CSV/JSON rules and groups them into lines (or columns), "
        "producing a structured JSON and XML document."
    )
    icon = "list-tree"
    inputs = [Port("data", PortType.JSON_DATA, label="Elements")]
    outputs = [
        Port("document", PortType.JSON_DATA, label="Document"),
        Port("xml", PortType.XML_DOCUMENT, label="XML"),
    ]
    config_model = MapperConfig

    def process(self, inputs, config: MapperConfig, context: ProcessContext):
        data = inputs["data"]
        raw = (data.get("glyphs") or data.get("elements") or []) if isinstance(data, dict) else data
        if not isinstance(raw, list):
            raise ValueError("expected a list of elements (or {'glyphs': [...]})")
        rules = parse_rules(config.rules)

        elements = []
        for i, e in enumerate(raw):
            try:
                x, y, w, h = (int(e[k]) for k in ("x", "y", "width", "height"))
            except (KeyError, TypeError, ValueError) as exc:
                raise ValueError(f"element {i} lacks x/y/width/height") from exc
            el = {
                "id": e.get("id", i),
                "x": x,
                "y": y,
                "width": w,
                "height": h,
                "area": int(e.get("area", w * h)),
                "cx": x + w / 2,
                "cy": y + h / 2,
            }
            el["label"] = classify(el, rules, config.default_label)
            elements.append(el)

        groups = group(elements, config.group_by, config.tolerance)
        counts: dict[str, int] = {}
        for e in elements:
            counts[e["label"]] = counts.get(e["label"], 0) + 1

        def bbox(items):
            x0 = min(e["x"] for e in items)
            y0 = min(e["y"] for e in items)
            x1 = max(e["x"] + e["width"] for e in items)
            y1 = max(e["y"] + e["height"] for e in items)
            return {"x": x0, "y": y0, "width": x1 - x0, "height": y1 - y0}

        public = ("id", "label", "x", "y", "width", "height", "area")
        document = {
            "source": data.get("source") if isinstance(data, dict) else None,
            "image_size": data.get("image_size") if isinstance(data, dict) else None,
            "group_by": config.group_by,
            "label_counts": dict(sorted(counts.items())),
            "groups": [
                {
                    "index": gi,
                    "type": config.group_element,
                    "bbox": bbox(items),
                    "elements": [{k: e[k] for k in public} for e in items],
                }
                for gi, items in enumerate(groups)
            ],
        }

        root = ET.Element(config.root_element)
        if document["source"]:
            root.set("source", str(document["source"]))
        if document["image_size"]:
            root.set("width", str(document["image_size"][0]))
            root.set("height", str(document["image_size"][1]))
        for g in document["groups"]:
            node = ET.SubElement(
                root,
                config.group_element,
                {"index": str(g["index"])} | {k: str(v) for k, v in g["bbox"].items()},
            )
            for e in g["elements"]:
                ET.SubElement(node, "element", {k: str(e[k]) for k in public})
        ET.indent(root)
        xml = ET.tostring(root, encoding="unicode", xml_declaration=True)
        return {"document": document, "xml": xml + "\n"}
