# Reproducible evaluation

Run `python -m unittest discover -s tests -v` and `node --check static/app.js`. The original fixture is generated in the suite. Tests cover two physical pages, exact PDF retrieval, a page-two claim and its bounding box, persistence through duplicate import, rejection of invalid import and unauthorized writes, and the consent boundary with a simulated model. The synthetic fixture does not establish scientific-paper extraction accuracy.

For external corpus evaluation, record the original download URL, version, rights, checksum and annotated expected values. Keep publisher PDFs out of Git unless redistribution is permitted. Planned strata include CV, RL, multimodal and robot learning. Track heading precision/recall, page and bounding box agreement, exact equation/numeric extraction, claim-to-evidence precision/recall, unsupported citations, comparison accuracy, model token usage, elapsed time and preservation of user edits.

Known failure modes include scanned pages, reordered columns, custom headings, flattened table cells and broken equation symbols. Candidate semantic edges can be wrong even when heading extraction succeeds.

## Initial real-paper baseline

[Ross, Gordon and Bagnell, AISTATS 2011](https://proceedings.mlr.press/v15/ross11a.html). Download the [publisher PDF](https://proceedings.mlr.press/v15/ross11a/ross11a.pdf) separately and run:

```sh
PYTHONPATH=. python scripts/inspect_paper.py /path/to/ross11a.pdf
```

SHA-256 `17bdd6e049e64f09010b322f9e2d4fb5c744c33ff7ac99b4c4561e39bd9082a7`. The local run extracted 9 physical pages, 247 text blocks and 8 candidate headings in 0.35 s. The parser found Dataset Aggregation on page 3 and Experiments on page 6. It classified Dataset Aggregation as a generic section and generated zero candidate semantic edges. The earlier plain heading whitelist also missed Dataset Aggregation entirely. This is a coverage result from one paper. Geometric overlap, numeric accuracy and semantic relationship accuracy have yet to be scored.

The CVF Depth Anything download timed out before completion. The partial file failed parsing and was excluded from this baseline.
