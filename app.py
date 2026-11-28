"""Single-user local HTTP application."""
import json
import os
import re
import sqlite3
import urllib.request
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from engine import inspect_pdf, KINDS, RELATIONS
from provider import endpoint, explain, NoRedirect

ROOT = Path(__file__).resolve().parent
DATA = Path(os.getenv('PROOFMARGIN_DATA', ROOT / 'data'))
LIMIT = 25 * 1024 * 1024
CONFIG = {}


@contextmanager
def connect():
    DATA.mkdir(mode=0o700, parents=True, exist_ok=True)
    with sqlite3.connect(DATA / 'library.sqlite3') as db:
        db.execute('CREATE TABLE IF NOT EXISTS papers (id TEXT PRIMARY KEY, title TEXT, doc TEXT, pdf BLOB)')
        yield db


class Handler(BaseHTTPRequestHandler):
    def send(self, status, value, mime='application/json'):
        body = json.dumps(value, ensure_ascii=False).encode() if mime == 'application/json' else value
        self.send_response(status)
        self.send_header('Content-Type', mime)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Referrer-Policy', 'no-referrer')
        self.send_header('Content-Security-Policy', "default-src 'self'; object-src 'self'; style-src 'self'")
        self.end_headers()
        self.wfile.write(body)

    def allowed(self):
        host = self.headers.get('Host', '')
        return host in {f'127.0.0.1:{self.server.server_port}', f'localhost:{self.server.server_port}'}

    def do_GET(self):
        if not self.allowed():
            return self.send(403, {'error': 'Local access only.'})
        path = urlsplit(self.path).path
        static = {'/': ('index.html', 'text/html; charset=utf-8'),
                  '/style.css': ('style.css', 'text/css'), '/app.js': ('app.js', 'text/javascript')}
        if path in static:
            name, mime = static[path]
            return self.send(200, (ROOT / 'static' / name).read_bytes(), mime)
        with connect() as db:
            if path == '/api/papers':
                rows = db.execute('SELECT id,title FROM papers ORDER BY rowid DESC').fetchall()
                return self.send(200, [{'id': r[0], 'title': r[1]} for r in rows])
            match = re.fullmatch(r'/api/papers/([a-f0-9]{64})(/pdf)?', path)
            if match:
                row = db.execute('SELECT doc,pdf FROM papers WHERE id=?', (match[1],)).fetchone()
                if row:
                    return self.send(200, row[1], 'application/pdf') if match[2] else self.send(200, json.loads(row[0]))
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
            else:
                result = self.action(json.loads(raw))
            self.send(200, result)
        except (ValueError, KeyError, TypeError, OSError) as exc:
            self.send(400, {'error': str(exc) if isinstance(exc, ValueError) else 'Invalid request.'})

    def import_pdf(self, raw, title):
        if not raw.startswith(b'%PDF-') or len(raw) > LIMIT:
            raise ValueError('Expected a PDF up to 25 MiB.')
        from urllib.parse import unquote
        try:
            paper = inspect_pdf(raw, unquote(title)[:250])
        except ValueError:
            raise
        except Exception:
            raise ValueError('PDF could not be parsed.') from None
        with connect() as db:
            db.execute('INSERT OR IGNORE INTO papers VALUES (?,?,?,?)',
                       (paper['id'], paper['title'], json.dumps(paper), raw))
        return {'id': paper['id']}

    def action(self, body):
        if not isinstance(body, dict):
            raise ValueError('Expected a JSON object.')
        if self.path == '/api/config':
            url = endpoint(body['base'])
            limit = int(body['limit'])
            if not body['model'].strip() or not 64 <= limit <= 4096:
                raise ValueError('Enter a model name and a token limit from 64 to 4096.')
            CONFIG.update(url=url, key=body['key'], model=body['model'], limit=limit)
            return {'configured': True}
        if self.path == '/api/arxiv':
            target = urlsplit(body['url'])
            match = re.fullmatch(r'/(?:abs|pdf)/((?:[a-z.-]+/\d{7}|\d{4}\.\d{4,5})(?:v\d+)?)(?:\.pdf)?', target.path)
            if target.scheme != 'https' or target.netloc != 'arxiv.org' or not match:
                raise ValueError('Use an https://arxiv.org/abs/ or /pdf/ link.')
            opener = urllib.request.build_opener(NoRedirect())
            with opener.open(f'https://arxiv.org/pdf/{match[1]}', timeout=30) as response:
                return self.import_pdf(response.read(LIMIT + 1), f'arXiv {match[1]}')
        with connect() as db:
            row = db.execute('SELECT doc FROM papers WHERE id=?', (body['paper'],)).fetchone()
            if not row:
                raise ValueError('Paper not found.')
            paper = json.loads(row[0])
            nodes = {node['id']: node for node in paper['nodes']}
            node = nodes[body['node']]
            if self.path == '/api/edit':
                if body['kind'] not in KINDS or not body['label'].strip():
                    raise ValueError('Enter a label and node type.')
                node.update(label=body['label'][:160], kind=body['kind'], origin='user edit')
            elif self.path == '/api/edge':
                if body['target'] not in nodes or body['target'] == node['id'] or body['relation'] not in RELATIONS:
                    raise ValueError('Choose a different node and a valid relation.')
                edge = {'from': node['id'], 'to': body['target'], 'relation': body['relation'], 'origin': 'user'}
                if body.get('remove'):
                    paper['edges'] = [item for item in paper['edges']
                                      if any(item[k] != edge[k] for k in ('from', 'to', 'relation'))]
                elif edge not in paper['edges']:
                    paper['edges'].append(edge)
            elif self.path == '/api/explain':
                if body.get('consent') is not True or not CONFIG:
                    raise ValueError('Configure the model and confirm permission to share the excerpt.')
                requested = body['source']
                sources = [{**s, 'text': s['text'][:6000]} for s in paper['sources']
                           if s['id'] == requested and requested in node['sources']]
                if not sources:
                    raise ValueError('Select a source excerpt.')
                return explain(**CONFIG, sources=sources, question=body['question'][:2000])
            else:
                raise ValueError('Unknown action.')
            db.execute('UPDATE papers SET doc=? WHERE id=?', (json.dumps(paper), paper['id']))
            return paper


if __name__ == '__main__':
    os.umask(0o077)
    port = int(os.getenv('PORT', '8765'))
    server = HTTPServer(('127.0.0.1', port), Handler)
    print(f'ProofMargin running at http://127.0.0.1:{server.server_port}', flush=True)
    server.serve_forever()
