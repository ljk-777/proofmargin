"""Persistent researcher assertions and cross-paper evidence."""
import csv
import io
import json
from collections import defaultdict
from uuid import uuid4
from urllib.parse import urlencode

RECORD_KINDS = {'question', 'note', 'comparison'}
VERDICTS = {'supports', 'partially_supports', 'contradicts', 'insufficient'}
EXPERIMENT_SETUP = ('dataset', 'split', 'metric', 'unit', 'protocol')


def schema(db):
    db.execute('''CREATE TABLE IF NOT EXISTS workspaces (
        id TEXT PRIMARY KEY, name TEXT NOT NULL
    )''')
    db.execute('''CREATE TABLE IF NOT EXISTS memberships (
        workspace TEXT REFERENCES workspaces(id), paper TEXT REFERENCES papers(id),
        PRIMARY KEY (workspace, paper)
    )''')
    db.execute('''CREATE TABLE IF NOT EXISTS research_records (
        id TEXT PRIMARY KEY, workspace TEXT REFERENCES workspaces(id),
        document TEXT NOT NULL
    )''')
    db.execute('''CREATE TABLE IF NOT EXISTS claim_review (
        paper TEXT REFERENCES papers(id), node TEXT,
        document TEXT NOT NULL, PRIMARY KEY (paper, node)
    )''')


def field(value, maximum=1000):
    if not isinstance(value, str) or len(value) > maximum:
        raise ValueError(f'Expected text of at most {maximum} characters.')
    return value.strip()


def workspace_list(db):
    return [{'id': ident, 'name': name}
            for ident, name in db.execute('SELECT id, name FROM workspaces ORDER BY rowid')]


def get_workspace(db, ident):
    row = db.execute('SELECT name FROM workspaces WHERE id=?', (ident,)).fetchone()
    if not row:
        raise ValueError('Workspace not found.')
    papers = [{'id': paper, 'title': title} for paper, title in db.execute(
        'SELECT p.id,p.title FROM memberships m JOIN papers p ON p.id=m.paper '
        'WHERE m.workspace=? ORDER BY m.rowid', (ident,))]
    records = [json.loads(row[0]) for row in db.execute(
        'SELECT document FROM research_records WHERE workspace=? ORDER BY rowid', (ident,))]
    return {'id': ident, 'name': row[0], 'papers': papers, 'records': records,
            'matrix': matrix(records)}


def matrix(records):
    groups = defaultdict(list)
    for record in records:
        if record['kind'] == 'comparison':
            groups[record['label'].casefold()].append(record)
    rows = []
    for cells in groups.values():
        setups = [tuple(cell['setup'][k].casefold() for k in EXPERIMENT_SETUP)
                  for cell in cells if cell['mode'] == 'experiment']
        if len({cell['paper'] for cell in cells}) < 2:
            comparability = 'one_paper'
        elif all(cell['mode'] == 'descriptive' for cell in cells):
            comparability = 'descriptive'
        elif len(setups) != len(cells) or not all(all(k for k in setup) for setup in setups):
            comparability = 'missing_conditions'
        elif len(set(setups)) != 1:
            comparability = 'different_conditions'
        else:
            comparability = 'matching_reported_conditions'
        rows.append({'label': cells[0]['label'], 'comparability': comparability, 'cells': cells})
    return rows


def change_workspace(db, route, body):
    if route == '/api/workspaces':
        name = field(body['name'], 120)
        if not name:
            raise ValueError('Workspace name is required.')
        ident = uuid4().hex
        db.execute('INSERT INTO workspaces VALUES (?,?)', (ident, name))
        return get_workspace(db, ident)
    ident = body['workspace']
    project = get_workspace(db, ident)
    if route == '/api/membership':
        db.execute('INSERT OR IGNORE INTO memberships VALUES (?,?)', (ident, body['paper']))
    elif route == '/api/record':
        record_id = body.get('id') or uuid4().hex
        existing = next((r for r in project['records'] if r['id'] == record_id), None)
        if body.get('id') and existing is None:
            raise ValueError('Record not found in this workspace.')
        if body.get('remove') is True and existing:
            db.execute('DELETE FROM research_records WHERE id=?', (record_id,))
            return get_workspace(db, ident)
        kind = body['kind']
        label = field(body['label'], 160)
        value = field(body['value'], 6000)
        if kind not in RECORD_KINDS or not label or not value:
            raise ValueError('Choose a record type and provide a title and content.')
        record = {'id': record_id, 'kind': kind, 'label': label, 'value': value,
                  'origin': 'user'}
        if kind == 'comparison' or body.get('source'):
            paper_id = body['paper']
            if not any(paper['id'] == paper_id for paper in project['papers']):
                raise ValueError('Choose a paper in this workspace.')
            document = json.loads(db.execute('SELECT doc FROM papers WHERE id=?',
                                             (paper_id,)).fetchone()[0])
            source = next((s for s in document['sources'] if s['id'] == body.get('source')), None)
            if not source:
                raise ValueError('A valid original excerpt is required.')
            record.update(paper=paper_id, source=source['id'], page=source['page'])
            if source.get('type') == 'latex':
                record.update(file=source['file'], line=source['line'], end_line=source['end_line'])
        if kind == 'comparison':
            mode = body['mode']
            if mode not in {'experiment', 'descriptive'}:
                raise ValueError('Choose descriptive or experiment comparison.')
            record['mode'] = mode
            record['setup'] = {k: field(body.get(k, ''), 160) for k in EXPERIMENT_SETUP}
        db.execute('''INSERT INTO research_records VALUES (?,?,?)
                    ON CONFLICT(id) DO UPDATE SET document=excluded.document''',
                   (record_id, ident, json.dumps(record, ensure_ascii=False)))
    return get_workspace(db, ident)


def claim_matrix(db, paper):
    reviews = {ident: json.loads(document) for ident, document in db.execute(
        'SELECT node,document FROM claim_review WHERE paper=?', (paper['id'],))}
    nodes = {node['id']: node for node in paper['nodes']}
    sources = {source['id']: source for source in paper['sources']}
    rows = []
    for node in nodes.values():
        if node['kind'] != 'Claim':
            continue
        candidates = []
        for edge in paper['edges']:
            if edge['to'] != node['id'] or edge['relation'] not in ('supports', 'contradicts'):
                continue
            experiment = nodes[edge['from']]
            candidates.append({'node': experiment['id'], 'label': experiment['label'],
                               'relation': edge['relation'], 'origin': edge['origin'],
                               'sources': experiment['sources'][:2]})
        original = [sources[ident] for ident in node['sources'] if ident in sources]
        statement = next((item for item in original if len(item['text'].strip()) > len(node['label']) + 15),
                         original[0] if original else None)
        rows.append({'node': node['id'], 'label': node['label'],
                     'statement': statement,
                     'candidates': candidates, 'review': reviews.get(node['id'])})
    return rows


def save_review(db, paper, body):
    nodes = {node['id']: node for node in paper['nodes']}
    if body['node'] not in nodes or nodes[body['node']]['kind'] != 'Claim':
        raise ValueError('Choose a claim to review.')
    verdict = body['verdict']
    additional = body.get('additional', [])
    primary = body.get('source')
    if not isinstance(additional, list) or len(additional) > 8 or not all(isinstance(item, str) for item in additional):
        raise ValueError('Choose up to eight additional excerpts.')
    links = list(dict.fromkeys(([primary] if isinstance(primary, str) and primary else []) + additional))
    if verdict not in VERDICTS or (verdict != 'insufficient' and not links):
        raise ValueError('A judgement needs an evidence excerpt or an insufficient verdict.')
    known = {s['id'] for s in paper['sources']}
    if not set(links) <= known:
        raise ValueError('Evidence excerpt not found.')
    document = {'origin': 'user', 'verdict': verdict, 'source': links[0] if links else None, 'sources': links,
                'reported_fact': field(body.get('reported_fact', ''), 1500),
                'analysis': field(body.get('analysis', ''), 3000),
                'setup': {k: field(body.get(k, ''), 160) for k in EXPERIMENT_SETUP}}
    if document['reported_fact'] and not links:
        raise ValueError('Reported facts require an evidence excerpt.')
    db.execute('''INSERT INTO claim_review VALUES (?,?,?)
                ON CONFLICT(paper,node) DO UPDATE SET document=excluded.document''',
               (paper['id'], body['node'], json.dumps(document, ensure_ascii=False)))


def export_workspace(workspace, format_name, base_url='http://127.0.0.1:8765'):
    def link(record):
        if 'source' not in record:
            return ''
        return base_url + '/?' + urlencode({'paper': record['paper'], 'source': record['source']})

    if format_name == 'json':
        return json.dumps(workspace, ensure_ascii=False, indent=2), 'application/json'
    if format_name == 'csv':
        stream = io.StringIO(newline='')
        writer = csv.writer(stream)
        writer.writerow(['kind', 'dimension', 'value', 'paper', 'source', 'page', 'file', 'line', 'end_line', 'mode', *EXPERIMENT_SETUP, 'source_url'])
        for record in workspace['records']:
            values = [record.get(k, '') for k in ('kind', 'label', 'value', 'paper', 'source', 'page', 'file', 'line', 'end_line', 'mode')]
            values += [record.get('setup', {}).get(k, '') for k in EXPERIMENT_SETUP] + [link(record)]
            writer.writerow(["'" + value if isinstance(value, str) and
                             value.lstrip().startswith(('=', '+', '-', '@', '\t', '\r')) else value
                             for value in values])
        return stream.getvalue(), 'text/csv'
    if format_name != 'md':
        raise ValueError('Unsupported export format.')
    lines = [f'# {workspace["name"]}', '']
    for record in workspace['records']:
        lines += [f'## {record["label"]}', '', record['value'], '']
        if 'source' in record:
            location = f'page {record["page"]}' if record['page'] else f'{record["file"]}:{record["line"]}'
            lines += [f'[Original evidence]({link(record)}) · {location} · {record["source"]}', '']
    return '\n'.join(lines), 'text/markdown'
