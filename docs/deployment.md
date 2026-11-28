# Local deployment and upgrades

Install from a tagged revision and run the commands in the README from the repository root. The Node installation is only needed to install PDF.js and KaTeX assets. The running application is one Python process and a browser tab. Python binds to `127.0.0.1` and requires that clients use `127.0.0.1` or `localhost`. Run one instance per data directory. Leave the service on loopback because the application is designed around a single local researcher and has no multi-user authentication.

## Paths and backups

Set `PORT` to choose another local port. Set `PROOFMARGIN_DATA` to an absolute directory you control. The app stores PDF files, annotations, drafts and workspaces in `library.sqlite3`. The model profiles and cache live in memory.

Stop the server before making a filesystem copy of the database. Keep the backup outside the project repository. When SQLite's command-line client is installed, use `sqlite3 /path/to/backup.sqlite3 'PRAGMA quick_check;'` to check the copy. To restore, stop the server and point `PROOFMARGIN_DATA` to a directory containing a copy named `library.sqlite3`.

## Updating

Back up the data, stop the app, switch to the new tag, and reinstall the pinned dependencies. Older PDF layouts can be upgraded through **更新解析** when it appears in the PDF toolbar. It retains the old source IDs and existing graph edits. New candidates are added where a new anchor is found. After rollback to an older version, use the database backup created before the upgrade.

## macOS scanned PDFs

The optional OCR mode uses Apple Vision and the installed Swift command-line tools. Launch `PROOFMARGIN_OCR=macos python app.py`. It reads up to twenty textless pages per PDF, keeps the original PDF unchanged and labels extracted lines as OCR transcriptions. The first run may take longer while Swift prepares its temporary module cache. For a previously imported mixed PDF, use **更新解析** if the app offers it after OCR is enabled. Text-layer extraction works independently of this setting.

## Local integrations

Zotero item search and attachment reads require a running Zotero Desktop with its local API enabled. Enable it under Settings → Advanced on the same machine. A stored or linked attachment must be downloaded locally. ProofMargin copies a file only after the reader chooses an attachment and confirms import.

Use your chosen provider's documented OpenAI-compatible API root. Configure token parameter choice for each role based on endpoint support. Use evidence JSON only on an endpoint that supports JSON output mode. Parsed quotations are checked against the selected excerpt before appearing in the answer. When you configure local Ollama, keep the model service on its default local port, then use `http://127.0.0.1:11434/v1` with the exact local model name. For llama.cpp, start `llama-server` on loopback and configure the same port with `/v1`.

ProofMargin has no update callbacks or application telemetry. Reading imported data and exporting workspaces works offline after installation.
