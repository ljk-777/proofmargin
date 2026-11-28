"""PDF provenance and candidate graph construction."""
import hashlib
import io
import re

from pdfminer.high_level import extract_pages
from pdfminer.layout import LTTextBox

HEADINGS = {
    'abstract': 'Overview', 'introduction': 'Research Problem',
    'related work': 'Research Gap', 'method': 'Mechanism', 'methods': 'Mechanism',
    'methodology': 'Mechanism', 'approach': 'Mechanism', 'experiments': 'Experiment',
    'results': 'Experiment', 'discussion': 'Discussion', 'conclusion': 'Claim',
    'conclusions': 'Claim', 'limitations': 'Limitation', 'references': 'References',
    'theoretical analysis': 'Discussion', 'future work': 'Discussion',
}

RELATIONS = ['supports', 'addresses', 'requires', 'contradicts', 'compares_with']
KINDS = list(dict.fromkeys([*HEADINGS.values(), 'Hypothesis', 'Contribution', 'Equation', 'Section']))


def inspect_pdf(raw, title):
    paper = {'id': hashlib.sha256(raw).hexdigest(), 'title': title, 'pages': 0,
             'sources': [], 'nodes': [], 'edges': []}
    section = 'Unclassified'
    current = None
    for number, page in enumerate(extract_pages(io.BytesIO(raw)), 1):
        if number > 300:
            raise ValueError('PDF exceeds the 300-page limit.')
        paper['pages'] = number
        for box in page:
            if not isinstance(box, LTTextBox) or not (content := box.get_text().strip()):
                continue
            first = content.splitlines()[0].strip()
            heading = re.sub(r'^\d+(?:\.\d+)*[.)]?\s+', '', first).casefold()
            source_id = f'p{number}-b{len(paper["sources"]) + 1}'
            kind = HEADINGS.get(heading)
            numbered = re.fullmatch(r'\d+(?:\.\d+)*[.)]?\s+([A-Z][A-Z &-]{3,79})', first)
            if kind or numbered:
                section = first
                current = {'id': source_id, 'label': first, 'kind': kind or 'Section',
                           'origin': 'heading heuristic', 'sources': []}
                paper['nodes'].append(current)
            paper['sources'].append({'id': source_id, 'page': number, 'text': content,
                                     'section': section, 'bbox': list(box.bbox)})
            if current:
                current['sources'].append(source_id)
    if not paper['sources']:
        raise ValueError('No embedded text found. OCR is currently unavailable.')
    if not paper['nodes']:
        paper['nodes'].append({'id': 'reading', 'label': 'Unclassified text',
                               'kind': 'Overview', 'origin': 'heading heuristic',
                               'sources': [s['id'] for s in paper['sources']]})
    candidates = {
        ('Mechanism', 'Research Problem'): 'addresses',
        ('Experiment', 'Claim'): 'supports',
    }
    for node in paper['nodes']:
        for target in paper['nodes']:
            relation = candidates.get((node['kind'], target['kind']))
            if relation and len(paper['edges']) < 40:
                paper['edges'].append({'from': node['id'], 'to': target['id'],
                                       'relation': relation, 'origin': 'unverified candidate'})
    return paper
