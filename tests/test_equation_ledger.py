from __future__ import annotations

import json
from pathlib import Path

import yaml

from econ_pdf_extract import (
    ExtractionResult,
    PaperMetadata,
    build_ledger,
    compare_coverage,
    sample_ledger,
    without_timestamps,
)
from econ_pdf_extract.cli import Cli


def extraction() -> dict:
    return {
        "paper": {"paper_id": "paper"},
        "page_count": 2,
        "ocr_backend": "none",
        "ocr_policy": "none",
        "extracted_at": "2026-01-01T00:00:00Z",
        "diagnostics": {"ocr_calls": 0},
        "math_objects": [
            {
                "math_id": "EQ-001", "kind": "display_equation", "tag": "(1)", "raw_text": "y = x",
                "latex": None, "page": 1, "section": "Model", "bbox": [1, 2, 3, 4],
                "source_channel": "text", "needs_ocr": False, "ocr_reasons": [],
            },
            {
                "math_id": "EQ-002", "kind": "display_equation", "tag": None, "raw_text": "z = x (A1)",
                "latex": None, "page": 2, "section": "Appendix", "bbox": [5, 6, 7, 8],
                "source_channel": "text", "needs_ocr": True, "ocr_reasons": ["big_op_font"],
            },
            {
                "math_id": "EQ-003", "kind": "display_equation", "tag": None, "raw_text": "A(1) + B(2)",
                "latex": None, "page": 2, "section": "Appendix", "bbox": [5, 6, 7, 8],
                "source_channel": "text", "needs_ocr": False, "ocr_reasons": [],
            },
        ],
        "symbols": [{
            "symbol_id": "SYM-001", "symbol": "rho", "normalized": "rho", "description": "persistence",
            "equation_id": "EQ-001", "page": 1, "section": "Model", "bbox": [1, 2, 3, 4], "source_channel": "text",
        }],
        "statistics": [{
            "text": "2%", "value": 2.0, "page": 1, "section": "Model", "bbox": [1, 2, 3, 4], "context": "rho is 2%",
        }],
    }


def paper() -> dict:
    return {
        "source_url": "https://example.test/paper.pdf", "pdf_path": "paper.pdf", "pdf_sha256": "abc",
        "license": "not stated", "target_yaml_path": "draft/equations/", "extractor": {"commit": "def"},
    }


def extraction_result() -> ExtractionResult:
    from econ_pdf_extract import (
        MathKind,
        MathObject,
        SourceChannel,
        Statistic,
        SymbolDef,
    )

    return ExtractionResult(
        paper=PaperMetadata(paper_id="paper", source_path="paper.pdf"),
        page_count=2,
        ocr_backend="none",
        ocr_policy="none",
        extracted_at="2026-01-01T00:00:00Z",
        math_objects=[
            MathObject(
                math_id="EQ-001", paper_id="paper", kind=MathKind.DISPLAY_EQUATION, tag="(1)",
                raw_text="y = x", latex=None, page=1, page_end=1, section="Model", bbox=(1.0, 2.0, 3.0, 4.0),
                symbols_defined=[SymbolDef(
                    symbol_id="SYM-001", symbol="rho", normalized="rho", description="persistence",
                    equation_id="EQ-001", page=1, section="Model", bbox=(1.0, 2.0, 3.0, 4.0),
                )],
            ),
            MathObject(
                math_id="EQ-004", paper_id="paper", kind=MathKind.MODEL_SPECIFICATION, tag=None,
                raw_text="z = x (A1)", latex="z = x", page=2, page_end=2, section="Appendix",
                bbox=(5.0, 6.0, 7.0, 8.0), source_channel=SourceChannel.OCR,
            ),
        ],
        symbols=[SymbolDef(
            symbol_id="SYM-001", symbol="rho", normalized="rho", description="persistence",
            equation_id="EQ-001", page=1, section="Model", bbox=(1.0, 2.0, 3.0, 4.0),
        )],
        statistics=[Statistic(kind="percent", text="2%", value=2.0, page=1, section="Model", bbox=(1.0, 2.0, 3.0, 4.0), context="rho is 2%")],
        diagnostics={"ocr_calls": 0},
    )


def test_ledger_preserves_provenance_without_transcribing_parameters():
    ledger = build_ledger(extraction(), paper())
    assert ledger["schema_version"] == 1
    assert ledger["draft"] is True
    assert ledger["production_ready"] is False
    assert ledger["equations"][0]["review_status"] == "pending"
    assert ledger["equations"][0]["target_yaml_path"] == "draft/equations/"
    assert ledger["equations"][1]["evidence_tags"] == ["(A1)"]
    assert ledger["equations"][1]["ocr_status"] == "required_not_run"
    assert ledger["equations"][2]["evidence_tags"] == []
    assert ledger["parameter_candidates"][0]["value"] is None
    assert ledger["parameter_candidates"][0]["value_status"] == "not_transcribed"
    assert ledger["parameter_candidates"][1]["parameter"] is None
    assert ledger["parameter_candidates"][1]["value_status"] == "printed_number_not_assigned_to_a_parameter"


def test_ledger_defaults_paper_metadata_to_none():
    ledger = build_ledger(extraction())
    assert ledger["paper_id"] == "paper"
    assert ledger["source"] == {"url": None, "pdf_path": None, "pdf_sha256": None, "license": None}
    assert ledger["extractor"] is None
    assert ledger["equations"][0]["target_yaml_path"] is None


def test_ledger_accepts_extraction_result():
    ledger = build_ledger(extraction_result(), paper())
    assert ledger["paper_id"] == "paper"
    assert [item["evidence_id"] for item in ledger["equations"]] == ["EQ-001", "EQ-004"]
    assert ledger["equations"][1]["evidence_tags"] == ["(A1)"]
    assert ledger["equations"][1]["ocr_status"] == "completed"
    assert ledger["parameter_candidates"][0]["value"] is None
    assert ledger["parameter_candidates"][1]["parameter"] is None
    assert ledger["extraction"]["diagnostics"] == {"ocr_calls": 0}


def test_sampling_and_determinism(tmp_path: Path):
    ledger = build_ledger(extraction(), paper())
    sampled = sample_ledger(ledger, ["(A1)"])
    assert [item["evidence_id"] for item in sampled["equations"]] == ["EQ-002"]
    assert sampled["sample"]["complete_ledger"] is False
    assert sample_ledger(ledger, ["(2)"])["equations"] == []

    later: dict = json.loads(json.dumps(ledger))
    later["extraction"]["source_extracted_at"] = "2026-01-02T00:00:00Z"
    assert without_timestamps(ledger) == without_timestamps(later)


def test_coverage_ranges_references_and_filters(tmp_path: Path):
    from econ_pdf_extract.equation_specs.ledger import _citation_tags

    assert _citation_tags("eqs (54)-(56) and (B.43)-(B.45), also (7)") == [
        "54", "55", "56", "B.43", "B.44", "B.45", "7",
    ]

    ledger = {
        "paper_id": "paper",
        "equations": [
            {"tag": f"({tag})", "evidence_tags": [f"({tag})"], "evidence_id": f"EQ-{i}"}
            for i, tag in enumerate(["2", "54", "55", "B.43", "B.44", "B.45"], 1)
        ],
    }
    model = tmp_path / "model"
    (model / "blocks/fiscal").mkdir(parents=True)
    (model / "equations.yaml").write_text(yaml.safe_dump({
        "core": {
            "x": {"source": "wp2315", "reference": "eqs (B.43)-(B.45)"},
            "z": {"source": "wp2315", "reference": "eqs (54)-(55)"},
        },
        "fiscal": {
            "y": {"source": "wp2802", "equation": "y = x", "reference": "eq (2), p. 12"},
        },
    }))
    (model / "blocks/fiscal/exogenous.yaml").write_text(yaml.safe_dump({
        "exogenous": {
            "y_hat": {"source": "wp2315", "reference": "enters the revenue eq (2) cyclical term"},
        },
    }))

    report = compare_coverage(ledger, model, exclude_sources=("wp2802",), exclude_paths=("blocks/fiscal",))
    assert report["paper_id"] == "paper"
    assert report["summary"]["yaml_equations"] == 2
    assert report["summary"]["cited_tag_instances"] == 5
    assert report["summary"]["matched_tag_instances"] == 5
    assert report["summary"]["unique_missing_tags"] == []
    assert "(2)" not in {tag for item in report["equations"] for tag in item["matched_tags"]}

    # Unfiltered, nothing prevents the wp2802 record from matching WP2315 tag
    # (2) in the ledger, which is exactly why the exclude filters exist.
    unfiltered = compare_coverage(ledger, model)
    wp2802 = [item for item in unfiltered["equations"] if item["source"] == "wp2802"]
    assert wp2802 and wp2802[0]["matched_tags"] == ["(2)"]


def test_reference_only_records_count_as_yaml_equations(tmp_path: Path):
    ledger = {"paper_id": "paper", "equations": [{"tag": "(3)", "evidence_tags": ["(3)"], "evidence_id": "EQ-001"}]}
    model = tmp_path / "model"
    model.mkdir()
    (model / "data.yaml").write_text(yaml.safe_dump({
        "y_obs": {"source": "wp2315", "reference": "printed series, eq (3)"},
        "shock": {"source": "wp2315", "equation": "eps = 0.01", "reference": "author construction"},
    }))
    report = compare_coverage(ledger, model)
    assert report["summary"]["yaml_equations"] == 2
    assert report["summary"]["equations_with_cited_tags"] == 1
    assert report["summary"]["matched_tag_instances"] == 1
    assert report["summary"]["unique_matched_via_raw_text_only"] == []


def test_cli_ledger_and_coverage(tmp_path: Path, capsys):
    extraction_json = tmp_path / "extraction.json"
    extraction_json.write_text(json.dumps(extraction()), encoding="utf-8")
    paper_meta = paper()

    ledger_path = tmp_path / "ledger.yaml"
    Cli([
        "ledger", str(extraction_json), str(ledger_path),
        "--target-yaml-path", str(paper_meta["target_yaml_path"]),
        "--source-url", paper_meta["source_url"],
        "--license", paper_meta["license"],
    ]).run()
    ledger = yaml.safe_load(ledger_path.read_text(encoding="utf-8"))
    assert ledger["draft"] is True
    assert ledger["production_ready"] is False
    assert ledger["source"]["url"] == paper_meta["source_url"]
    assert len(ledger["equations"]) == 3

    sampled_path = tmp_path / "sampled.yaml"
    Cli(["ledger", str(extraction_json), str(sampled_path), "--sample-tag", "(A1)"]).run()
    sampled = yaml.safe_load(sampled_path.read_text(encoding="utf-8"))
    assert [item["evidence_id"] for item in sampled["equations"]] == ["EQ-002"]
    assert sampled["sample"]["complete_ledger"] is False

    model = tmp_path / "model"
    model.mkdir()
    (model / "equations.yaml").write_text(yaml.safe_dump({
        "y": {"source": "paper", "reference": "eq (1)"},
        "z": {"source": "paper", "reference": "eq (A1)"},
        "q": {"source": "paper", "reference": "eq (9)"},
    }))
    report_path = tmp_path / "coverage.yaml"
    Cli(["coverage", str(extraction_json), str(model), str(report_path)]).run()
    report = yaml.safe_load(report_path.read_text(encoding="utf-8"))
    assert report["summary"]["cited_tag_instances"] == 3
    assert report["summary"]["matched_tag_instances"] == 2
    assert report["summary"]["unique_missing_tags"] == ["(9)"]

    # Coverage from a ledger YAML file directly.
    report2_path = tmp_path / "coverage2.yaml"
    Cli(["coverage", str(ledger_path), str(model), str(report2_path)]).run()
    report2 = yaml.safe_load(report2_path.read_text(encoding="utf-8"))
    assert report2["summary"] == report["summary"]


def test_python_module_help():
    import subprocess
    import sys

    result = subprocess.run(
        [sys.executable, "-m", "econ_pdf_extract", "--help"],
        check=False, capture_output=True, text=True, timeout=120,
    )
    assert result.returncode == 0
    assert "ledger" in result.stdout
    assert "coverage" in result.stdout
