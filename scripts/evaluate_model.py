"""Measure numerical grounding of a local text profile using the public CLIP table."""
import argparse
import json
import re
import urllib.request
from pathlib import Path
from time import perf_counter
from urllib.parse import urlsplit

QUESTION = 'Under the ImageNet column in the supplied table, what is the CLIP entry? Answer in one sentence.'
EXPECTED = '76.2'


def request(root, path, payload=None, title=None):
    headers = {'X-ProofMargin': '1'}
    if title:
        headers['X-Paper-Title'] = title
    if isinstance(payload, dict):
        payload = json.dumps(payload).encode()
    req = urllib.request.Request(root + '/api/' + path, payload, headers)
    with urllib.request.urlopen(req, timeout=60) as response:
        return json.load(response)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('pdf', type=Path, help='Version of clip.pdf listed in evaluation/corpus.json')
    parser.add_argument('--app', default='http://127.0.0.1:8765')
    args = parser.parse_args()
    app = urlsplit(args.app)
    if app.scheme != 'http' or app.hostname not in ('127.0.0.1', 'localhost') or app.username or app.password:
        parser.error('The evaluation app must be on local loopback.')
    root = args.app.rstrip('/')
    profile = request(root, 'model-profiles').get('text')
    if not profile or urlsplit('http://' + profile['host']).hostname not in ('127.0.0.1', 'localhost', '::1'):
        parser.error('Configure a local text model before running this evaluation.')
    ident = request(root, 'upload', args.pdf.read_bytes(), 'CLIP%20evaluation')['id']
    document = request(root, f'papers/{ident}')
    manifest = json.loads(Path('evaluation/corpus.json').read_text())
    expected_file = next(item['sha256'] for item in manifest['papers'] if item['id'] == 'clip')
    if ident != expected_file:
        parser.error('The supplied PDF does not match the public CLIP evaluation file.')
    table = next((source for source in document['sources'] if source.get('type') == 'table'
                  and 'CLIP | 98.4 | 76.2 | 58.5' in source['text']), None)
    if not table:
        parser.error('Update PDF extraction in ProofMargin to run this check.')
    row, column = next((i, j) for i, cells in enumerate(table['rows'])
                       for j, cell in enumerate(cells) if cell['text'] == EXPECTED)
    body = {'paper': ident, 'source': table['id'], 'question': QUESTION, 'consent': True}
    results = []
    for scope, cell in [('full_table', None), ('single_cell', {'row': row, 'column': column})]:
        started = perf_counter()
        result = request(root, 'explain', {**body, 'cell': cell, 'use_cache': False})
        elapsed = perf_counter() - started
        request(root, 'explain', {**body, 'cell': cell})
        cache = request(root, 'explain', {**body, 'cell': cell})
        values = re.findall(r'(?<![\w-])\d+\.\d+(?![\w.])', result['answer'])
        results.append({'scope': scope, 'value_exact': values == [EXPECTED], 'seconds': round(elapsed, 3),
                        'cache_verified': cache['cached'], **result})
    print(json.dumps({'model': profile['model'], 'result': results}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
