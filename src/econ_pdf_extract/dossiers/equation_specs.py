from __future__ import annotations

from pathlib import Path

import yaml

from econ_pdf_extract.core.paths import DOSSIERS_DIR

SPECIAL_FILES = {"order.yaml", "exogenous.yaml", "meta.yaml"}
REQUIRED_EQUATION_FIELDS = {"type", "sector", "source", "reference", "equation"}


def _read_yaml(path):
    if not path.is_file():
        raise FileNotFoundError(f"Missing equation dossier file: {path}")
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise TypeError(f"Expected a mapping in {path}")
    return data


def load_equation_dossier(directory):
    """Load and validate a directory of reviewed equation YAML files."""
    directory = Path(directory)
    equations_dir = directory / "equations"
    order = _read_yaml(equations_dir / "order.yaml")["order"]
    exogenous = _read_yaml(equations_dir / "exogenous.yaml").get("exogenous", {})
    meta_path = equations_dir / "meta.yaml"
    meta = _read_yaml(meta_path) if meta_path.is_file() else {}

    equations = {}
    for path in sorted(equations_dir.glob("*.yaml")):
        if path.name in SPECIAL_FILES:
            continue
        payload = _read_yaml(path)
        fallback_sector = payload.pop("sector", None)
        for name, raw_entry in payload.items():
            if name in equations:
                raise ValueError(f"Duplicate equation {name!r} in {path.name}")
            if not isinstance(raw_entry, dict):
                raise TypeError(f"Equation {name!r} in {path.name} must be a mapping")
            entry = dict(raw_entry)
            entry.setdefault("sector", fallback_sector)
            entry["spec_file"] = path.name
            missing = REQUIRED_EQUATION_FIELDS - set(entry)
            if missing:
                raise ValueError(f"Equation {name!r} in {path.name} is missing {sorted(missing)}")
            equations[name] = entry

    expected = set(equations) | set(exogenous)
    if len(order) != len(set(order)) or set(order) != expected:
        missing = expected - set(order)
        extra = set(order) - expected
        raise ValueError(f"order.yaml does not match equation files: missing={sorted(missing)}, extra={sorted(extra)}")

    return {
        "directory": directory,
        "meta": meta,
        "order": order,
        "equations": equations,
        "exogenous": exogenous,
    }


def load_fr_bdf_dossier():
    """Load the packaged FR-BDF WP1044 reviewed equation specification."""
    return load_equation_dossier(DOSSIERS_DIR / "fr_bdf")


def equation_records(dossier):
    """Return endogenous equations in model order with citation and file provenance."""
    return [
        {
            "name": name,
            "type": dossier["equations"][name]["type"],
            "sector": dossier["equations"][name]["sector"],
            "source": dossier["equations"][name]["source"],
            "reference": dossier["equations"][name]["reference"],
            "equation": dossier["equations"][name]["equation"],
            "spec_file": dossier["equations"][name]["spec_file"],
        }
        for name in dossier["order"]
        if name in dossier["equations"]
    ]
