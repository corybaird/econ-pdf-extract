# Reviewed equation specifications

An equation specification is a reviewed, solver-independent model definition extracted from paper documentation. It is not an automatic PDF extraction result and does not establish numerical replication by itself.

The FR-BDF specification contains the WP1044/WP736 equation YAMLs, their source references, equation order, exogenous metadata, and expectation metadata. The solver, baseline, and residual compiler remain in `turbo-frbus`.

```python
from econ_pdf_extract import equation_records, load_fr_bdf_spec

spec = load_fr_bdf_spec()
len(spec["equations"])
records = equation_records(spec)
records[0]["reference"]
```

`load_equation_spec(path)` reads any directory with this layout:

```text
equations/
  order.yaml
  exogenous.yaml
  meta.yaml          # optional
  <sector>.yaml
```

The loader fails on duplicate variables, missing citation fields, missing files, and disagreement between `order.yaml` and the sector/exogenous files. Each returned equation carries its `spec_file` so extracted equations can be compared back to the reviewed source.

See [SOURCE.yaml](../references/equation_specs/fr_bdf/SOURCE.yaml) for provenance and validation caveats.

## Equation ledger and citation coverage

`equation_specs/ledger.py` builds a provenance-first ledger from an extraction result (draft-stage by design: `draft: true`, `production_ready: false`, `review_status: pending` on every record) and compares it against the parenthesized equation tags cited in a YAML model directory. Parameter values are never transcribed: symbol definitions yield `parameter_definition` records with `value: null`, and printed statistics yield `unassigned_numeric_candidate` records.

```python
from econ_pdf_extract import build_ledger, compare_coverage, sample_ledger, write_yaml

ledger = build_ledger(extraction, paper={
    "source_url": "...", "pdf_path": "...", "pdf_sha256": "...",
    "license": "...", "target_yaml_path": "draft/equations/", "extractor": {"name": "econ-pdf-extract"},
})
sampled = sample_ledger(ledger, ["(3)", "(B.45)"])
report = compare_coverage(ledger, "path/to/model_yaml_root",
                          exclude_sources=("wp2802",), exclude_paths=("blocks/fiscal",))
write_yaml(report, "coverage.yaml")
```
