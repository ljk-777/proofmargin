# ProofMargin

**Understand how a paper works, not just what it says.**

ProofMargin 1.0 is a local research reading workspace. It brings together a PDF reader with excerpt highlighting, a traceable argument graph, a claim-review matrix, LaTeX formula sources, user-configured models and evidence-linked cross-paper comparisons.

[简体中文](README.zh-CN.md) · [Architecture](docs/architecture.md) · [Research](docs/research.md) · [Evaluation](docs/evaluation.md)

![ProofMargin showing the original PDF and the selected table cell](docs/demo.png)

The screenshot uses the original two-page fixture below. See [deployment and upgrades](docs/deployment.md) for storage and backups.

## Run locally

Use Python 3.11+, Node.js 22.13+, npm and a current version of Chrome.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
npm ci --omit=optional
python app.py
```

Open [the workspace](http://127.0.0.1:8765). The interface is currently in Chinese. Create an original example PDF with:

```sh
PYTHONPATH=tests python -c 'from pathlib import Path; from test_app import sample_pdf; Path("sample.pdf").write_bytes(sample_pdf(table=True))'
```

1. Import the sample. Select **4 Conclusion** to highlight its excerpt on page 2. Select highlighted experimental text in the page to return to its graph context. For a reconstructed table, **按行列定位** finds a cell using exact row and column labels without a model request.
2. Open **实验论证** to record a claim verdict, cited evidence, experimental conditions and personal judgment. Candidate relations are marked for verification.
3. Attach UTF-8 TeX or request available arXiv source in **LaTeX 源码**. Supported display equations retain file and line provenance. Arbitrary macros and includes are not expanded.
4. Set up separate text, reasoning and vision models in **模型设置**. Supply an OpenAI-compatible API root, model, optional key and output limit. A local Ollama gateway may use `http://127.0.0.1:11434/v1`. Each request requires excerpt consent. Vision also requires permission to share the whole page image.
5. Open **研究空间** to group papers, create notes and questions, and record comparisons with source excerpts. Experimental rows flag missing or differing settings. Export Markdown, JSON or CSV.
6. Generate a graph, claim analysis or cross-paper synthesis draft from up to eight explicitly selected excerpts. Only proposals with matching source quotes are displayed. Import selected graph proposals when ready.
7. Use **从 Zotero 导入** to search a running Zotero Desktop and import a selected local PDF. Enable the local API under Settings → Advanced. Use **代码实现** to link a GitHub repository or a permanent file URL to the paper or selected graph node.

## Deployment and data

Run as a single local user. The server binds to loopback. Set `PORT` or `PROOFMARGIN_DATA` to change the port or storage directory. Stop the app before copying the SQLite file for backup. Model settings, keys and response cache are process-local. Network access is needed for installation, arXiv fetches and remote model requests.

PDF parsing covers embedded text and candidate sections, equations, image regions, ruled tables and references. Optional macOS OCR covers textless pages. LaTeX provides exact source spans for supported display equations. See the [evaluation](docs/evaluation.md) for observed gaps. MIT license. See [third-party notices](THIRD_PARTY.md).
