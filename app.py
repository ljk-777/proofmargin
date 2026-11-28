"""Single-user local HTTP application."""
import base64
import binascii
import hashlib
import json
import os
import re
import sqlite3
import urllib.request
import tarfile
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit
from uuid import uuid4

from engine import inspect_pdf, KINDS, RELATIONS
from provider import TASKS, endpoint, explain
from research import (schema, workspace_list, get_workspace, change_workspace, claim_matrix,
                      save_review, export_workspace)
from latex_source import ARCHIVE_LIMIT, attach_source, tex_archive
import suggestions
from research import field
from ecosystem import zotero_search, zotero_attachments, zotero_pdf, save_code_link
from revisions import PARSER_VERSION, merge_layout
from layout_tables import lookup_cell
from urllib.parse import quote

ROOT = Path(__file__).resolve().parent
DATA = Path(os.getenv('PROOFMARGIN_DATA', ROOT / 'data'))
LIMIT = 25 * 1024 * 1024
CONFIG = {}


@contextmanager
def connect():
    DATA.mkdir(mode=0o700, parents=True, exist_ok=True)
    with sqlite3.connect(DATA / 'library.sqlite3') as db:
        db.execute('PRAGMA foreign_keys=ON')
        db.execute('CREATE TABLE IF NOT EXISTS papers (id TEXT PRIMARY KEY, title TEXT, doc TEXT, pdf BLOB)')
        schema(db)
        suggestions.schema(db)
        yield db


def layout_update_available(paper):
    return paper.get('parser_version') != PARSER_VERSION or (
        os.getenv('PROOFMARGIN_OCR') == 'macos' and
        bool(paper.get('empty_pages')) and not paper.get('ocr_attempted')
    )


class ArxivRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        target = urlsplit(newurl)
        if target.scheme != 'https' or target.netloc not in ('arxiv.org', 'export.arxiv.org'):
            return None
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class Handler(BaseHTTPRequestHandler):
    def send(self, status, value, mime='application/json', download=None):
        body = json.dumps(value, ensure_ascii=False).encode() if mime == 'application/json' and not download else value
        self.send_response(status)
        self.send_header('Content-Type', mime)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Cache-Control', 'no-store')
        if download:
            self.send_header('Content-Disposition', f'attachment; filename="{download}"')
        self.send_header('Referrer-Policy', 'no-referrer')
        self.send_header('Content-Security-Policy', "default-src 'self'; object-src 'self'; style-src 'self'; script-src 'self' 'wasm-unsafe-eval'; worker-src 'self'")
        self.end_headers()
        self.wfile.write(body)

    def allowed(self):
        host = self.headers.get('Host', '')
        return host in {f'127.0.0.1:{self.server.server_port}', f'localhost:{self.server.server_port}'}

    def do_GET(self):
        if not self.allowed():
            return self.send(403, {'error': 'Local access only.'})
        path = urlsplit(self.path).path
        if path == '/favicon.ico':
            return self.send(204, b'', 'image/x-icon')
        static = {'/': ('index.html', 'text/html; charset=utf-8'),
                  '/style.css': ('style.css', 'text/css'), '/app.js': ('app.js', 'text/javascript'),
                  '/pdf-viewer.mjs': ('pdf-viewer.mjs', 'text/javascript'),
                  '/research.js': ('research.js', 'text/javascript'),
                  '/drafts.js': ('drafts.js', 'text/javascript'),
                  '/ecosystem.js': ('ecosystem.js', 'text/javascript')}
        if path in static:
            name, mime = static[path]
            return self.send(200, (ROOT / 'static' / name).read_bytes(), mime)
        vendor = re.fullmatch(r'/vendor/pdfjs/(build/pdf(?:\.worker)?\.mjs|'
                              r'(?:cmaps|standard_fonts|wasm|iccs)/[\w.-]+\.(?:bcmap|ttf|pfb|wasm|mjs|icc))', path)
        if path == '/vendor/katex/katex.mjs':
            file = ROOT / 'node_modules' / 'katex' / 'dist' / 'katex.mjs'
            if file.is_file():
                return self.send(200, file.read_bytes(), 'text/javascript')
            return self.send(404, {'error': 'KaTeX is not installed.'})
        if vendor:
            file = ROOT / 'node_modules' / 'pdfjs-dist' / vendor[1]
            if file.is_file():
                mime = {'.mjs': 'text/javascript', '.wasm': 'application/wasm'}.get(
                    file.suffix, 'application/octet-stream')
                return self.send(200, file.read_bytes(), mime)
            return self.send(404, {'error': 'PDF.js is not installed.'})
        with connect() as db:
            if match := re.fullmatch(r'/api/drafts/(graph|claim|workspace)/([a-f0-9]{32,64})', path):
                return self.send(200, suggestions.list_drafts(db, match[2], match[1]))
            if path == '/api/workspaces':
                return self.send(200, workspace_list(db))
            if match := re.fullmatch(r'/api/workspaces/([a-f0-9]{32})(?:/export/(md|json|csv))?', path):
                try:
                    project = get_workspace(db, match[1])
                    if match[2]:
                        content, mime = export_workspace(project, match[2], f'http://{self.headers.get("Host")}')
                        return self.send(200, content.encode(), mime, f'proofmargin.{match[2]}')
                    return self.send(200, project)
                except ValueError:
                    return self.send(404, {'error': 'Workspace not found.'})
            if path == '/api/model-profiles':
                return self.send(200, {task: {'host': urlsplit(profile['url']).netloc,
                                              'model': profile['model'], 'limit': profile['limit'],
                                              'token_parameter': profile['token_parameter'],
                                              'temperature': profile['temperature'],
                                              'output_mode': profile['output_mode']}
                                       for task, profile in CONFIG.copy().items()})
            if path == '/api/papers':
                rows = db.execute('SELECT id,title FROM papers ORDER BY rowid DESC').fetchall()
                return self.send(200, [{'id': r[0], 'title': r[1]} for r in rows])
            match = re.fullmatch(r'/api/papers/([a-f0-9]{64})(/pdf)?', path)
            if match:
                row = db.execute('SELECT doc,pdf FROM papers WHERE id=?', (match[1],)).fetchone()
                if row:
                    if match[2]:
                        return self.send(200, row[1], 'application/pdf')
                    paper = json.loads(row[0])
                    paper['claim_matrix'] = claim_matrix(db, paper)
                    paper['layout_update_available'] = layout_update_available(paper)
                    return self.send(200, paper)
        self.send(404, {'error': 'Not found.'})

    def do_POST(self):
        if (not self.allowed() or self.headers.get('X-ProofMargin') != '1'
            or self.headers.get('Origin', f'http://{self.headers.get("Host")}')
            != f'http://{self.headers.get("Host")}'):
            return self.send(403, {'error': 'Origin rejected.'})
        try:
            size = int(self.headers.get('Content-Length', '0'))
            if not 0 < size <= LIMIT:
                raise ValueError('Invalid request size. PDF limit is 25 MiB.')
            raw = self.rfile.read(size)
            if self.path == '/api/upload':
                result = self.import_pdf(raw, self.headers.get('X-Paper-Title', 'Paper'))
            elif match := re.fullmatch(r'/api/papers/([a-f0-9]{64})/latex', self.path):
                title = unquote(self.headers.get('X-Paper-Title', 'main.tex'))[:240]
                result = self.import_latex(match[1], [(title, raw)])
            else:
                result = self.action(json.loads(raw))
            self.send(200, result)
        except (ValueError, KeyError, TypeError, OSError, sqlite3.IntegrityError) as exc:
            self.send(400, {'error': str(exc) if isinstance(exc, ValueError) else 'Invalid request.'})

    def import_pdf(self, raw, title, zotero=None):
        if not raw.startswith(b'%PDF-') or len(raw) > LIMIT:
            raise ValueError('Expected a PDF up to 25 MiB.')
        ident = hashlib.sha256(raw).hexdigest()
        with connect() as db:
            existing = db.execute('SELECT 1 FROM papers WHERE id=?', (ident,)).fetchone()
        if not existing:
            try:
                paper = inspect_pdf(raw, unquote(title)[:250])
            except ValueError:
                raise
            except Exception:
                raise ValueError('PDF could not be parsed.') from None
            with connect() as db:
                db.execute('INSERT OR IGNORE INTO papers VALUES (?,?,?,?)',
                           (ident, paper['title'], json.dumps(paper), raw))
        if zotero:
            with connect() as db:
                db.execute('BEGIN IMMEDIATE')
                paper = json.loads(db.execute('SELECT doc FROM papers WHERE id=?', (ident,)).fetchone()[0])
                links = paper.setdefault('zotero', [])
                identity = (zotero['item'], zotero['attachment'])
                if not any((link['item'], link['attachment']) == identity for link in links):
                    links.append(zotero)
                    db.execute('UPDATE papers SET doc=? WHERE id=?', (json.dumps(paper), ident))
        return {'id': ident}

    def import_latex(self, paper_id, files, skip_unusable=False):
        with connect() as db:
            db.execute('BEGIN IMMEDIATE')
            row = db.execute('SELECT doc FROM papers WHERE id=?', (paper_id,)).fetchone()
            if not row:
                raise ValueError('Paper not found.')
            paper = json.loads(row[0])
            accepted = 0
            for name, content in files:
                try:
                    attach_source(paper, name, content)
                    accepted += 1
                except ValueError:
                    if not skip_unusable:
                        raise
            if not accepted:
                raise ValueError('No usable UTF-8 TeX source in the download.')
            db.execute('UPDATE papers SET doc=? WHERE id=?', (json.dumps(paper), paper_id))
            paper['claim_matrix'] = claim_matrix(db, paper)
            return paper

    def action(self, body):
        if not isinstance(body, dict):
            raise ValueError('Expected a JSON object.')
        if self.path in ('/api/workspaces', '/api/membership', '/api/record'):
            with connect() as db:
                db.execute('BEGIN IMMEDIATE')
                return change_workspace(db, self.path, body)
        if self.path == '/api/zotero-search':
            return zotero_search(body.get('query', ''))
        if self.path == '/api/zotero-attachments':
            return zotero_attachments(body['item'])
        if self.path == '/api/zotero-import':
            if body.get('consent') is not True:
                raise ValueError('Confirm that you want to import the chosen local Zotero PDF.')
            raw, title, provenance = zotero_pdf(body['item'], body['attachment'], LIMIT)
            return self.import_pdf(raw, quote(title), provenance)
        if self.path == '/api/draft':
            mode = body.get('mode')
            task = body.get('task')
            if mode not in suggestions.MODES or task not in ('text', 'reasoning'):
                raise ValueError('Choose a supported draft mode and model role.')
            profile = CONFIG.get(task)
            if body.get('consent') is not True or not profile:
                raise ValueError('Configure the model and confirm permission to send the chosen excerpts.')
            with connect() as db:
                target, excerpts = suggestions.select_evidence(db, mode, body)
            draft = suggestions.generate(profile, mode, excerpts, field(body.get('focus', ''), 1000))
            if mode == 'claim':
                draft['claim'] = body['claim']
            with connect() as db:
                suggestions.save(db, target, draft)
            return draft
        if self.path == '/api/config':
            task = body.get('task', 'text')
            if task not in TASKS:
                raise ValueError('Unknown model role.')
            if body.get('remove') is True:
                CONFIG.pop(task, None)
                return {'configured': False}
            url = endpoint(body['base'])
            limit = int(body['limit'])
            token_parameter = body.get('token_parameter') or 'max_tokens'
            output_mode = body.get('output_mode') or 'plain'
            temperature = float(body['temperature']) if body.get('temperature') not in ('', None) else None
            if (not body['model'].strip() or not 64 <= limit <= 4096 or
                token_parameter not in ('max_tokens', 'max_completion_tokens') or output_mode not in ('plain', 'grounded_json') or
                (temperature is not None and not 0 <= temperature <= 2)):
                raise ValueError('Enter a model name, valid token limit and optional temperature from 0 to 2.')
            CONFIG[task] = dict(url=url, key=body['key'], model=body['model'].strip(), limit=limit,
                                token_parameter=token_parameter, temperature=temperature, output_mode=output_mode)
            return {'configured': True}
        if self.path in ('/api/arxiv', '/api/arxiv-source'):
            target = urlsplit(body['url'])
            match = re.fullmatch(r'/(?:abs|pdf)/((?:[a-z.-]+/\d{7}|\d{4}\.\d{4,5})(?:v\d+)?)(?:\.pdf)?', target.path)
            if target.scheme != 'https' or target.netloc != 'arxiv.org' or not match:
                raise ValueError('Use an https://arxiv.org/abs/ or /pdf/ link.')
            opener = urllib.request.build_opener(ArxivRedirect())
            if self.path == '/api/arxiv':
                with opener.open(f'https://arxiv.org/pdf/{match[1]}', timeout=30) as response:
                    return self.import_pdf(response.read(LIMIT + 1), f'arXiv {match[1]}')
            with opener.open(f'https://arxiv.org/src/{match[1]}', timeout=30) as response:
                raw = response.read(ARCHIVE_LIMIT + 1)
            if len(raw) > ARCHIVE_LIMIT:
                raise ValueError('The source archive exceeds 16 MiB.')
            try:
                files = list(tex_archive(raw))
            except (OSError, EOFError, tarfile.TarError):
                raise ValueError('The source archive could not be read.') from None
            return self.import_latex(body['paper'], files, skip_unusable=True)
        if self.path == '/api/table-lookup':
            with connect() as db:
                row = db.execute('SELECT doc FROM papers WHERE id=?', (body['paper'],)).fetchone()
            if not row:
                raise ValueError('Paper not found.')
            paper = json.loads(row[0])
            table = next((s for s in paper['sources'] if s['id'] == body['source'] and s.get('rows')), None)
            if not table:
                raise ValueError('Select a reconstructed table.')
            return lookup_cell(table['rows'], field(body['row_label'], 160), field(body['column_label'], 160))
        if self.path == '/api/reprocess':
            return self.reprocess(body['paper'])
        if self.path == '/api/explain':
            return self.explain_document(body)
        with connect() as db:
            db.execute('BEGIN IMMEDIATE')
            row = db.execute('SELECT doc FROM papers WHERE id=?', (body['paper'],)).fetchone()
            if not row:
                raise ValueError('Paper not found.')
            paper = json.loads(row[0])
            nodes = {node['id']: node for node in paper['nodes']}
            if self.path == '/api/code-link':
                if body.get('remove'):
                    paper['code_links'] = [item for item in paper.get('code_links', []) if item['id'] != body['id']]
                else:
                    save_code_link(paper, body)
                db.execute('UPDATE papers SET doc=? WHERE id=?', (json.dumps(paper), paper['id']))
                paper['claim_matrix'] = claim_matrix(db, paper)
                return paper
            if self.path == '/api/draft-accept':
                suggestions.accept_graph(db, paper, body['draft'], body['selected'])
                db.execute('UPDATE papers SET doc=? WHERE id=?', (json.dumps(paper), paper['id']))
                paper['claim_matrix'] = claim_matrix(db, paper)
                return paper
            if self.path == '/api/claim-review':
                save_review(db, paper, body)
                paper['claim_matrix'] = claim_matrix(db, paper)
                return paper
            if self.path == '/api/node':
                if body['kind'] not in KINDS or not body['label'].strip():
                    raise ValueError('Enter a label and node type.')
                if not any(source['id'] == body['source'] for source in paper['sources']):
                    raise ValueError('Choose an excerpt as evidence.')
                node = {'id': f'user-{uuid4().hex}', 'label': body['label'][:160], 'kind': body['kind'],
                        'origin': 'user', 'sources': [body['source']]}
                paper['nodes'].append(node)
                db.execute('UPDATE papers SET doc=? WHERE id=?', (json.dumps(paper), paper['id']))
                paper['claim_matrix'] = claim_matrix(db, paper)
                return paper
            node = nodes[body['node']]
            if self.path == '/api/edit':
                if body['kind'] not in KINDS or not body['label'].strip():
                    raise ValueError('Enter a label and node type.')
                node.update(label=body['label'][:160], kind=body['kind'], origin='user edit')
                if 'detail' in body:
                    node['detail'] = field(body['detail'], 1600)
            elif self.path == '/api/edge':
                if body['target'] not in nodes or body['target'] == node['id'] or body['relation'] not in RELATIONS:
                    raise ValueError('Choose a different node and a valid relation.')
                edge = {'from': node['id'], 'to': body['target'], 'relation': body['relation'], 'origin': 'user'}
                paper['edges'] = [item for item in paper['edges']
                                  if any(item[k] != edge[k] for k in ('from', 'to', 'relation'))]
                if not body.get('remove'):
                    paper['edges'].append(edge)
            else:
                raise ValueError('Unknown action.')
            db.execute('UPDATE papers SET doc=? WHERE id=?', (json.dumps(paper), paper['id']))
            paper['claim_matrix'] = claim_matrix(db, paper)
            return paper


    def reprocess(self, ident):
        with connect() as db:
            row = db.execute('SELECT title,doc,pdf FROM papers WHERE id=?', (ident,)).fetchone()
            if not row:
                raise ValueError('Paper not found.')
        original = json.loads(row[1])
        if not layout_update_available(original):
            return {'new_sources': 0, 'new_nodes': 0, 'up_to_date': True}
        fresh = inspect_pdf(row[2], row[0])
        with connect() as db:
            db.execute('BEGIN IMMEDIATE')
            paper = json.loads(db.execute('SELECT doc FROM papers WHERE id=?', (ident,)).fetchone()[0])
            if not layout_update_available(paper):
                return {'new_sources': 0, 'new_nodes': 0, 'up_to_date': True}
            summary = merge_layout(paper, fresh)
            db.execute('UPDATE papers SET doc=? WHERE id=?', (json.dumps(paper), ident))
            return summary

    def explain_document(self, body):
        task = body.get('task', 'text')
        profile = CONFIG.get(task)
        if body.get('consent') is not True or not profile:
            raise ValueError('Configure the model and confirm permission to share the excerpt.')
        if not isinstance(body.get('question'), str) or not body['question'].strip():
            raise ValueError('Enter a question.')
        with connect() as db:
            row = db.execute('SELECT doc FROM papers WHERE id=?', (body['paper'],)).fetchone()
            if not row:
                raise ValueError('Paper not found.')
            paper = json.loads(row[0])
        requested = body['source']
        node = next((n for n in paper['nodes'] if n['id'] == body.get('node')), None)
        source = next((s for s in paper['sources']
                       if s['id'] == requested and (node is None or requested in node['sources'])), None)
        if not source:
            raise ValueError('Select a source excerpt.')
        excerpt = {key: source[key] for key in ('id', 'type', 'page', 'section', 'file', 'line', 'end_line') if key in source}
        excerpt['text'] = source['text'][:6000]
        if body.get('cell') is not None:
            ref = body['cell']
            if not isinstance(ref, dict) or not all(type(ref.get(key)) is int for key in ('row', 'column')):
                raise ValueError('Choose a valid table cell.')
            row, column = ref['row'], ref['column']
            rows = source.get('rows', [])
            if not 0 <= row < len(rows) or not 0 <= column < len(rows[row]):
                raise ValueError('Choose a valid table cell.')
            excerpt['text'] = rows[row][column]['text']
            excerpt['table_cell'] = {'row': row + 1, 'column': column + 1}
        sources = [excerpt]
        history = body.get('history', [])
        if not isinstance(history, list) or len(history) > 6 or any(
            not isinstance(item, dict) or item.get('role') not in ('user', 'assistant') or
            not isinstance(item.get('content'), str) or len(item['content']) > 1600
            for item in history):
            raise ValueError('Chat history exceeds the request budget.')
        history = [{k: item[k] for k in ('role', 'content')} for item in history]
        image = body.get('image')
        if task == 'vision':
            if body.get('page_consent') is not True or not sources[0].get('page'):
                raise ValueError('Vision mode requires a PDF excerpt and explicit whole-page consent.')
            if not isinstance(image, str) or not image.startswith('data:image/png;base64,') or len(image) > 2_000_000:
                raise ValueError('No bounded PNG page image is available.')
            try:
                image_bytes = base64.b64decode(image.split(',', 1)[1], validate=True)
            except binascii.Error:
                raise ValueError('Invalid page image.') from None
            if not image_bytes.startswith(b'\x89PNG\r\n\x1a\n'):
                raise ValueError('Invalid page image.')
        elif image:
            raise ValueError('Select the vision model to share a page image.')
        return explain(**profile, sources=sources, question=body['question'][:2000],
                       history=history, image=image, use_cache=body.get('use_cache') is not False)


if __name__ == '__main__':
    os.umask(0o077)
    port = int(os.getenv('PORT', '8765'))
    server = ThreadingHTTPServer(('127.0.0.1', port), Handler)
    print(f'ProofMargin running at http://127.0.0.1:{server.server_port}', flush=True)
    server.serve_forever()
