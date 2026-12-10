from __future__ import annotations

import pytest

from econ_pdf_extract import (
    equation_records,
    load_equation_spec,
    load_fr_bdf_spec,
)


def test_fr_bdf_spec_loads_reviewed_equations():
    spec = load_fr_bdf_spec()

    assert len(spec["equations"]) == 229
    assert len(spec["order"]) == len(spec["equations"]) + len(spec["exogenous"])
    assert spec["meta"]["source"] == "wp1044"
    assert all(entry["source"] and entry["reference"] for entry in spec["equations"].values())
    assert all(entry["spec_file"].endswith(".yaml") for entry in spec["equations"].values())


def test_equation_records_follow_model_order_and_keep_provenance():
    records = equation_records(load_fr_bdf_spec())

    assert len(records) == 229
    assert records[0]["name"] == "q"
    assert records[0]["reference"]
    assert records[0]["spec_file"] == "supply.yaml"
    assert next(record for record in records if record["name"] == "i_b_star")["reference"] == "eq (44), p. 50"


def test_spec_loader_rejects_order_mismatch(tmp_path):
    equations = tmp_path / "equations"
    equations.mkdir()
    (equations / "order.yaml").write_text("order: [missing]\n", encoding="utf-8")
    (equations / "exogenous.yaml").write_text("exogenous: {}\n", encoding="utf-8")
    (equations / "sector.yaml").write_text(
        "sector: Test\nq:\n"
        "  type: Identity\n"
        "  sector: Test\n"
        "  source: test\n"
        "  reference: eq (1), p. 1\n"
        "  equation: q = 0\n",
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="order.yaml does not match"):
        load_equation_spec(tmp_path)
