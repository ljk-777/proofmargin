# Architecture

A document ID is the SHA-256 of its original bytes. SQLite stores the PDF and its graph together. Import is idempotent and preserves edited nodes and relations. Node IDs reference the initial extracted block. Evidence IDs point to text, one-based page numbers and pdfminer bounding boxes in PDF points with a bottom-left origin. IDs are scoped to a document.

The first parser classifies common headings. Candidate edges carry an unverified origin, and edits carry user provenance. Browser text buttons support reverse lookup from a page excerpt. Native PDF controls do not emit page events to the app. The app displays browser-native PDF pages and stores coordinates for a future viewer integration.

The server-side adapter accepts OpenAI-compatible chat completions. It makes requests only after explicit user consent, bounds context and output, disables redirects, and reports provider usage when available. Provider settings are ephemeral. AI analysis is displayed separately from extracted text. Citations in model prose require manual review.

Next milestones are an exact-highlight PDF viewer and alternative parser evaluation, validated experiment and formula evidence, persistent research workspaces and comparable experiment dimensions, then Zotero and export integrations. Keep user edits and extraction revisions independent before introducing reprocessing.
