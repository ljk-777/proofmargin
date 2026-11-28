# Architecture

A document ID is the SHA-256 of its original PDF bytes. SQLite stores the PDF and graph together. Duplicate imports preserve editable state. Evidence IDs are scoped to the document and resolve either to PDF user-space bounds and a physical page or to a versioned UTF-8 TeX file and line span. PDF.js transforms user-space coordinates to its viewport and returns the clicked excerpt to the workbench. Old records without canonical bounds are eligible for a conservative viewer fallback.

## Extraction and review

pdfminer.six provides text and layout. The graph starts with heuristic headings and conservative artifact candidates. Imported TeX is inspected as plain text and never compiled by the application. Supported display equations get source nodes and KaTeX renders their MathML. Numbered PDF regions, captioned bitmap regions, ruled table cells and extracted reference entries retain page anchors. Optional macOS Vision OCR supplies explicitly attributed text on textless pages. Candidate edges are visually dashed. Saving a relation with the same endpoints and type replaces the candidate with a user relation. Deleting a relation does not delete any underlying source.

Claim reviews live independently of graph extraction. They point to an explicit source ID and store the researcher's reported-fact transcription, verdict, conditions and analysis. Candidate relations remain separately attributed. Changing a node type does not discard a saved claim review.

Workspaces, memberships, research records and claim reviews use separate tables. A research comparison cell carries document and source keys. Experimental comparisons flag missing or different dataset, split, metric, unit or protocol. Matching reported conditions still require review. Existing memberships and notes survive repeated import and new paper additions.

## Model request boundary

The OpenAI-compatible adapter sends one explicitly chosen excerpt. Opt-in context may include up to three prior turns and, separately, a downsized full page image for a configured vision profile. Output parameters are validated. Keys and profiles stay in process memory. Two concurrent model requests and a bounded, session-local cache control repeated calls. Model citations are matched to sent IDs. This validates identifier membership rather than semantic support.

## Drafts and library integration

Model drafts use up to eight excerpts chosen by the reader. A validated draft stores quote text, the original document ID and anchor ID. Unknown anchors and quotations that do not match the exact text sent are rejected. Accepted graph nodes stay marked as AI candidates and cannot overwrite existing user modifications. Experiment and workspace drafts stay available alongside the underlying research records.

The Zotero adapter uses the read-only local API for explicit search and attachment selection. File paths never reach the browser. GitHub links are user-entered and linked to an optional node. File links require a full commit SHA.

## Remaining work

Expand parser quality with labeled, rights-checked examples, strengthen tables and assessment for experiments, and validate migration, backups, browser interaction and real model profiles before a stable release.
