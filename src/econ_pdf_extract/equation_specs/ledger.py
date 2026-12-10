"""Provenance-first equation ledger and YAML citation-coverage checking."""

from __future__ import annotations

import logging
import re
from pathlib import Path
from typing import Any

import yaml

from econ_pdf_extract.core import ExtractionResult

logger = logging.getLogger(__name__)

TAG_RE = re.compile(r"\(((?:[1-9]\d*|[A-Z](?:\.?\d+)+))\)")
RANGE_RE = re.compile(r"\(((?:[1-9]\d*|[A-Z](?:\.?\d+)+))\)\s*[-–—]\s*\(((?:[1-9]\d*|[A-Z](?:\.?\d+)+))\)")
RAW_TAG_RE = re.compile(r"(?<!\S)\(((?:[1-9]\d*|[A-Z](?:\.?\d+)+))\)(?=\s*$)", re.MULTILINE)
DISPLAY_KINDS = {"display_equation", "model_specification", "estimation_problem", "evaluation_formula"}
TIMESTAMP_FIELDS = {"generated_at", "extracted_at", "source_extracted_at"}


def _citation_tags(reference: str) -> list[str]:
    tags: list[str] = []

    def expand(match: re.Match) -> str:
        first, last = match.group(1), match.group(2)
        left = re.fullmatch(r"([A-Z]*\.?)(\d+)", first)
        right = re.fullmatch(r"([A-Z]*\.?)(\d+)", last)
        if left and right and left.group(1) == right.group(1):
            start, end = int(left.group(2)), int(right.group(2))
            if start <= end <= start + 100:
                tags.extend(f"{left.group(1)}{number}" for number in range(start, end + 1))
                return " "
        tags.extend([first, last])
        return match.group(0)

    remainder = RANGE_RE.sub(expand, reference)
    tags.extend(TAG_RE.findall(remainder))
    return list(dict.fromkeys(tags))


def _provenance(item: dict[str, Any], target: str | None) -> dict[str, Any]:
    return {
        "page": item["page"],
        "section": item["section"],
        "bbox": item["bbox"],
        "source_channel": item.get("source_channel", "text"),
        "review_status": "pending",
        "target_yaml_path": target,
    }


def _ocr_status(item: dict[str, Any]) -> str:
    if item.get("source_channel") == "ocr" and item.get("latex"):
        return "completed"
    if item.get("needs_ocr"):
        return "required_not_run"
    return "not_requested"


def _tags(item: dict[str, Any]) -> list[str]:
    tags = ([item["tag"]] if item.get("tag") else []) + RAW_TAG_RE.findall(item["raw_text"])
    # RAW_TAG_RE only matches whole tokens at line end, so inline function
    # arguments like A(1) or B(2) are ignored.
    return list(dict.fromkeys(tag if tag.startswith("(") else f"({tag})" for tag in tags))


def _extraction_dict(extraction: ExtractionResult | dict[str, Any]) -> dict[str, Any]:
    if isinstance(extraction, ExtractionResult):
        return extraction.to_dict()
    return extraction


def build_ledger(extraction: ExtractionResult | dict[str, Any], paper: dict[str, Any] | None = None) -> dict[str, Any]:
    """Build a provenance ledger from an extraction result without transcribing parameter values."""
    extraction = _extraction_dict(extraction)
    paper = paper or {}
    target = paper.get("target_yaml_path")

    equations = []
    for item in extraction["math_objects"]:
        if item["kind"] not in DISPLAY_KINDS:
            continue
        equations.append({
            "evidence_id": item["math_id"],
            "evidence_kind": "equation",
            "tag": item.get("tag"),
            "evidence_tags": _tags(item),
            "equation_kind": item["kind"],
            "raw_text": item["raw_text"],
            "latex": item.get("latex"),
            "ocr_status": _ocr_status(item),
            "ocr_reasons": item.get("ocr_reasons", []),
            "context_before": item.get("context_before", ""),
            "context_after": item.get("context_after", ""),
            **_provenance(item, target),
        })

    parameters = []
    for item in extraction.get("symbols", []):
        parameters.append({
            "evidence_id": item["symbol_id"],
            "evidence_kind": "parameter_definition",
            "parameter": item["symbol"],
            "normalized_parameter": item["normalized"],
            "equation_id": item.get("equation_id"),
            "raw_text": item["description"],
            "latex": None,
            "value": None,
            "value_status": "not_transcribed",
            "ocr_status": "not_requested",
            **_provenance(item, target),
        })
    for index, item in enumerate(extraction.get("statistics", []), 1):
        parameters.append({
            "evidence_id": f"NUM-{index:03d}",
            "evidence_kind": "unassigned_numeric_candidate",
            "parameter": None,
            "equation_id": None,
            "raw_text": item["context"],
            "extracted_text": item["text"],
            "latex": None,
            "value": item["value"],
            "value_status": "printed_number_not_assigned_to_a_parameter",
            "ocr_status": "not_requested",
            **_provenance(item, target),
        })

    return {
        "schema_version": 1,
        "paper_id": extraction["paper"]["paper_id"],
        "draft": True,
        "production_ready": False,
        "source": {
            "url": paper.get("source_url"),
            "pdf_path": paper.get("pdf_path"),
            "pdf_sha256": paper.get("pdf_sha256"),
            "license": paper.get("license"),
        },
        "extractor": paper.get("extractor"),
        "extraction": {
            "page_count": extraction["page_count"],
            "ocr_backend": extraction["ocr_backend"],
            "ocr_policy": extraction["ocr_policy"],
            "source_extracted_at": extraction["extracted_at"],
            "diagnostics": extraction.get("diagnostics", {}),
        },
        "equations": equations,
        "parameter_candidates": parameters,
    }


def sample_ledger(ledger: dict[str, Any], tags: list[str]) -> dict[str, Any]:
    """Filter a ledger to equations matching the audit tags plus linked or same-page parameter candidates."""
    wanted = set(tags)
    equations = [item for item in ledger["equations"] if wanted.intersection(item["evidence_tags"])]
    ids = {item["evidence_id"] for item in equations}
    pages = {item["page"] for item in equations}
    parameters = [
        item for item in ledger["parameter_candidates"]
        if item["equation_id"] in ids or (item["equation_id"] is None and item["page"] in pages)
    ]
    sampled = dict(ledger)
    sampled["sample"] = {"audit_tags": tags, "complete_ledger": False}
    sampled["equations"] = equations
    sampled["parameter_candidates"] = parameters
    return sampled


def _yaml_equations(root: Path, exclude_paths: tuple[str, ...] = ()) -> list[dict[str, Any]]:
    records = []
    prefixes = tuple(str(Path(prefix)).strip("/") for prefix in exclude_paths)

    def visit(node: Any, path: Path, variable: str | None = None, source: str | None = None) -> None:
        if isinstance(node, dict):
            source = node.get("source", source)
            if isinstance(node.get("reference"), str):
                records.append({
                    "yaml_path": str(path),
                    "variable": variable,
                    "source": source,
                    "reference": node["reference"],
                })
            for key, value in node.items():
                visit(value, path, key, source)
        elif isinstance(node, list):
            for value in node:
                visit(value, path, variable, source)

    for path in sorted(root.rglob("*.yaml")):
        rel = path.relative_to(root).as_posix()
        if any(rel == prefix or rel.startswith(f"{prefix}/") for prefix in prefixes):
            continue
        visit(yaml.safe_load(path.read_text(encoding="utf-8")), path)
    return records


def compare_coverage(
    ledger: dict[str, Any],
    yaml_root: Path,
    exclude_sources: tuple[str, ...] = (),
    exclude_paths: tuple[str, ...] = (),
) -> dict[str, Any]:
    """Compare equation tags cited in a YAML model directory against the ledger's extracted tags."""
    by_tag: dict[str, list[str]] = {}
    upstream_tags: set[str] = set()
    for equation in ledger["equations"]:
        if equation.get("tag"):
            upstream_tags.add(equation["tag"])
        for tag in equation["evidence_tags"]:
            by_tag.setdefault(tag, []).append(equation["evidence_id"])

    records = []
    for item in _yaml_equations(Path(yaml_root), exclude_paths=exclude_paths):
        if item.get("source") in exclude_sources:
            continue
        cited = list(dict.fromkeys(f"({tag})" for tag in _citation_tags(item["reference"])))
        matched = [tag for tag in cited if tag in by_tag]
        missing = [tag for tag in cited if tag not in by_tag]
        records.append({
            **item,
            "cited_tags": cited,
            "matched_tags": matched,
            "missing_tags": missing,
            "evidence_ids": [eid for tag in matched for eid in by_tag[tag]],
            "coverage_status": "not_cited" if not cited else "covered" if not missing else "partial" if matched else "missing",
        })

    cited_instances = [tag for item in records for tag in item["cited_tags"]]
    matched_instances = [tag for item in records for tag in item["matched_tags"]]
    unique_cited = set(cited_instances)
    unique_matched = set(matched_instances)
    return {
        "paper_id": ledger["paper_id"],
        "method": "Exact parenthesized equation tags in YAML reference fields; raw-only tags are reported separately",
        "yaml_root": str(yaml_root),
        "exclude_sources": list(exclude_sources),
        "exclude_paths": list(exclude_paths),
        "summary": {
            "yaml_equations": len(records),
            "equations_with_cited_tags": sum(bool(item["cited_tags"]) for item in records),
            "cited_tag_instances": len(cited_instances),
            "matched_tag_instances": len(matched_instances),
            "citation_tag_recall": len(matched_instances) / len(cited_instances) if cited_instances else None,
            "unique_cited_tags": len(unique_cited),
            "unique_matched_tags": len(unique_matched),
            "unique_missing_tags": sorted(unique_cited - unique_matched),
            "unique_matched_via_raw_text_only": sorted(unique_cited & (set(by_tag) - upstream_tags)),
            "extracted_display_equations": len(ledger["equations"]),
            "extracted_upstream_tags": len(upstream_tags),
        },
        "equations": records,
    }


def without_timestamps(value: Any) -> Any:
    """Return a copy of a payload with timestamp fields removed, for determinism checks."""
    if isinstance(value, dict):
        return {key: without_timestamps(item) for key, item in value.items() if key not in TIMESTAMP_FIELDS}
    if isinstance(value, list):
        return [without_timestamps(item) for item in value]
    return value


def write_yaml(payload: dict[str, Any], output: Path) -> None:
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(yaml.safe_dump(payload, sort_keys=False, allow_unicode=True), encoding="utf-8")
    logger.info("Wrote %s", output)
