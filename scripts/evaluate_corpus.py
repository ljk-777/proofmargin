"""Score point anchors and selected evidence fields against the published corpus manifest."""
import argparse
import json
from collections import Counter
from pathlib import Path
from time import perf_counter

from engine import inspect_pdf
from layout_tables import lookup_cell


def normal(text):
    return ' '.join(text.split()).casefold()


def point_hit(bounds, point):
    x0, y0, x1, y1 = bounds
    x, y = point
    return x0 <= x <= x1 and y0 <= y <= y1


def evaluate(document, check):
    sources = {source['id']: source for source in document['sources']}
    page = check['page']
    if check['kind'] == 'heading':
        return any(normal(node['label']) == normal(check['label']) and any(
            sources[ident]['page'] == page for ident in node['sources'][:1])
            for node in document['nodes'] if node['origin'] == 'heading heuristic')
    if check['kind'] == 'figure_region':
        return any(node['kind'] == 'Figure' and node['label'].startswith(check['label']) and any(
            sources[ident].get('type') == 'figure_region' and sources[ident]['page'] == page and
            point_hit(sources[ident]['pdf_bbox'], check['point']) for ident in node['sources'])
            for node in document['nodes'])
    if check['kind'] == 'reference_link':
        return any(source['page'] == page and normal(check['text']) in normal(source['text']) and any(
            ref['page'] == check['reference_page'] and ref['label'] == check['label']
            for ref in (document['references'][i] for i in source.get('reference_indices', [])))
            for source in sources.values())
    if check['kind'] == 'equation_region':
        return any(normal(node['label']) == normal(check['label']) and any(
            sources[ident]['page'] == page and normal(check['text']) in normal(sources[ident]['text'])
            and point_hit(sources[ident]['pdf_bbox'], check['point']) for ident in node['sources'])
            for node in document['nodes'] if node['kind'] == 'Equation')
    if check['kind'] == 'span':
        return any(s['page'] == page and normal(check['text']) in normal(s['text']) and
                   point_hit(s['pdf_bbox'], check['point']) for s in sources.values())
    if check['kind'] == 'table_lookup':
        for node in document['nodes']:
            if node['kind'] != 'Table' or not node['label'].startswith(check['table']):
                continue
            for ident in node['sources']:
                table = sources[ident]
                if table['page'] != page or not table.get('rows'):
                    continue
                try:
                    result = lookup_cell(table['rows'], check['row_label'], check['column_label'])
                except ValueError:
                    continue
                if result['text'] == check['text']:
                    return True
        return False
    return any(cell['text'] == check['text'] and point_hit(cell['pdf_bbox'], check['point'])
               for node in document['nodes'] if node['kind'] == 'Table' and node['label'].startswith(check['table'])
               for ident in node['sources'] if sources[ident]['page'] == page
               for row in sources[ident].get('rows', []) for cell in row)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path, help='Directory containing one <id>.pdf per manifest item')
    parser.add_argument('--strict', action='store_true', help='Exit with status 1 when any annotated check fails')
    args = parser.parse_args()
    manifest = json.loads(Path('evaluation/corpus.json').read_text())
    counts = Counter()
    results = []
    for item in manifest['papers']:
        started = perf_counter()
        paper = inspect_pdf((args.directory / f'{item["id"]}.pdf').read_bytes(), item['id'])
        if paper['id'] != item['sha256']:
            raise SystemExit(f'Checksum mismatch for {item["id"]}.pdf')
        counts['page_count'] += paper['pages'] == item['pages']
        checks = [{**check, 'passed': evaluate(paper, check)} for check in item['checks']]
        for check in checks:
            counts[check['kind'] + '_total'] += 1
            counts[check['kind'] + '_passed'] += check['passed']
        results.append({'id': item['id'], 'pages': paper['pages'], 'blocks': len(paper['sources']),
                        'candidate_edges': len(paper['edges']), 'seconds': round(perf_counter() - started, 3),
                        'checks': checks})
    print(json.dumps({'summary': counts, 'papers': results}, indent=2, ensure_ascii=False))
    failed = counts['page_count'] != len(results) or any(not c['passed'] for r in results for c in r['checks'])
    return int(args.strict and failed)


if __name__ == '__main__':
    raise SystemExit(main())
