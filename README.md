# ProofMargin

**Understand how a paper works, not just what it says.**

[简体中文](README.zh-CN.md) · [Architecture](docs/architecture.md) · [Research](docs/research.md) · [Evaluation](docs/evaluation.md)

ProofMargin is a local research reading workspace. Version 0.1 imports text-layer PDFs, proposes section-derived nodes and relations, and lets you edit the graph while keeping each excerpt tied to the original page. Use your own OpenAI-compatible endpoint to explain a selected excerpt.

## Run locally

Requires Python 3.11+ and a browser with a built-in PDF viewer.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python app.py
```

Open [the workspace](http://127.0.0.1:8765). The current interface is in Chinese. Create the original example PDF with:

```sh
PYTHONPATH=tests python -c 'from pathlib import Path; from test_app import sample_pdf; Path("sample.pdf").write_bytes(sample_pdf())'
```

1. Import the sample PDF. Select **4 Conclusion** and check its excerpt on page 2.
2. Edit the node label or add a relation. Reload to verify SQLite persistence.
3. Open model settings, enter the API root, model name, optional key and output token limit. Ollama may use `http://127.0.0.1:11434/v1` with an empty key.
4. Select an excerpt, confirm you have permission to share it, then send your question. The request contains the question and up to 6,000 characters from the selected excerpt.

## Deployment and data

Run as a single local user. The server binds to loopback. Set `PORT` or `PROOFMARGIN_DATA` to change the port or storage location. Stop the app before backing up the SQLite file. Provider settings stay in process memory and need to be re-entered after a restart. Installing dependencies and fetching arXiv PDFs require network access.

Candidate relationships require verification. The parser supports embedded text and common English section names. OCR, structural math/tables, exact visual highlights, workspaces and cross-paper comparison remain roadmap items.

MIT license. See [third-party notices](THIRD_PARTY.md).
