"""Print provenance coverage and parse time for a locally supplied PDF."""
import argparse
import json
from pathlib import Path
from time import perf_counter

from engine import inspect_pdf


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('pdf', type=Path)
    args = parser.parse_args()
    start = perf_counter()
    paper = inspect_pdf(args.pdf.read_bytes(), args.pdf.name)
    pages = {source['id']: source['page'] for source in paper['sources']}
    print(json.dumps({
        'sha256': paper['id'],
        'page_count': paper['pages'],
        'block_count': len(pages),
        'edge_count': len(paper['edges']),
        'seconds': round(perf_counter() - start, 3),
        'headings': [{'label': node['label'], 'type': node['kind'],
                      'page': pages[node['sources'][0]]} for node in paper['nodes']],
    }, indent=2, ensure_ascii=False))


if __name__ == '__main__':
    main()
