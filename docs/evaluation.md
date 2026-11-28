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

## Development regression run

The current parser detects vertical text as well as horizontal text. Repeating DAgger on the same checksum yielded 9 pages, 253 blocks, 8 candidate headings, 0 candidate semantic edges and 0.338 seconds. The changed block count reflects layout grouping. Existing stored evidence is preserved by duplicate import.

The integration suite now covers rotated coordinate equivalence, LaTeX file-and-line provenance, model HTTP payloads with a local fake provider, missing citation flags, response reuse, claim review persistence, and evidence-linked comparison rows when settings differ. A Chrome session verified the candidate node jumps to page two and a click on the painted PDF resolves the experiment excerpt.

## Four-paper acceptance subset

The versioned [corpus manifest](../evaluation/corpus.json) lists immutable checksums, publisher links, physical page numbers, and manually marked point anchors for samples in CV, RL, multimodal learning and robotics. Download each publisher PDF to a separate directory named using its `id` and run:

```sh
python -m scripts.evaluate_corpus /path/to/corpus --strict
```

The candidate run found the correct page counts for four papers, eight sampled headings on their annotated pages, four sampled table cells with the correct values at their marked points, a paragraph value with the correct anchor, and two sampled RL equation regions. Parsing took roughly 0.4 to 2 seconds per paper on the development Mac. The sample is curated and small and does not estimate full-document precision or recall.

Observed failures guided this release. The early heading whitelist mistook table headers for method sections. The original table parser missed a caption grouped with a preceding row and returned glyph IDs for ZapfDingbats check marks. The current benchmark includes regressions for both. Remaining errors include missing non-ruled or raster tables, multi-line table headers reconstructed as separate rows, and unresolved glyphs inside PDF equations. SAC Eq. (2) still contains an unresolved glyph and displaced script. The check evaluates region and selected text fragment, not equivalence of the mathematical formula. The TeX fixture separately verifies equation file, line and text fidelity.

Published articles remain with their publishers. The corpus refers to the [PMLR publication agreement](https://proceedings.mlr.press/pmlr-license-agreement.html), and does not redistribute the PDFs.

### Live local model check

Launch the app and configure a text model on loopback. Run `python -m scripts.evaluate_model /path/to/clip.pdf`. This reports numeric substring accuracy, citation detection, usage, latency and cache behavior on the annotated CLIP cell. It intentionally reports whole-table failures instead of discarding runs.

| CPU model | Whole table | Exact value from one cell | Detected citations |
| --- | --- | --- | --- |
| SmolLM2 135M Q4_K_M | Failed | Failed | 0 / 2 |
| Qwen2.5 0.5B Instruct Q4_K_M | Failed | Correct number, described incorrectly as a column | 0 / 2 |

The first SmolLM2 run on an earlier full-table prompt returned the value for another row. Qwen2.5 selected the preceding column in the full-table run. The UI exposes the literal value separately, can send only the selected cell, and states when the model supplied no checkable citation. Citation syntax checks and synthetic integration tests do not establish whether a model claim follows from an exact quote.

The two CPU profiles used llama.cpp b12774 with zero GPU layers and temperature zero. Model weights are not in the repo. Real arXiv download was verified with DAgger v3 including the source archive, one TeX file and four formula candidates. Zotero and vision are exercised with isolated protocol tests; a specific user's Zotero library and a real vision model are outside this run.

### Follow-up verification

The local row-and-column lookup resolves the annotated CLIP cell as 76.2 without a model call. Ambiguous or missing labels yield an error and leave the choice to the reader. The optional evidence JSON mode was also evaluated against Qwen2.5 0.5B. It returned the correct fixture numbers (10 to 8) in analysis and submitted a mismatched quotation. The extractor rejected the quotation and displayed the answer as analysis without a verified citation. The browser regression script runs generated PDFs and TeX through independent data directories and tests lookup, rendering, reload of an evidence link, and cross-paper comparison.

### Stable release checks

The pinned corpus now includes 18 sampled evidence checks, in addition to the four page-count checks. The selected region around a robot-learning diagram on page 4 and the inline-to-reference link from page 8 to page 9 both passed. The local table lookup passed using the original CLIP column and row labels. Macro expansion, globally precise chapter order, mathematically equivalent PDF formula reconstruction and arbitrary merged-cell tables remain outside these measurements.

The optional OCR path ran on a one-page image-only copy of the original calibration example. macOS Vision recognized 14 lines, including the known sentence about the observed change from 10 to 8, and its recognized line lay within the expected page area. The test suite also checks OCR provenance and coordinates on a mock, so the structural checks run on Linux without Swift. This is one scan, without an estimate of OCR accuracy across scientific PDFs.
