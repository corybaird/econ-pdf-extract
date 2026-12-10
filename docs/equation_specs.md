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
