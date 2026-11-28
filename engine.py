"""PDF provenance and candidate graph construction."""
import hashlib
import io
import re

from pdfminer.converter import PDFPageAggregator
from pdfminer.layout import LAParams, LTFigure, LTImage, LTTextBox
from pdfminer.pdfinterp import PDFPageInterpreter, PDFResourceManager
from pdfminer.pdfpage import PDFPage

HEADINGS = {
    'abstract': 'Overview', 'introduction': 'Research Problem',
    'related work': 'Research Gap', 'method': 'Mechanism', 'methods': 'Mechanism',
    'methodology': 'Mechanism', 'approach': 'Mechanism', 'experiments': 'Experiment',
    'results': 'Experiment', 'discussion': 'Discussion', 'conclusion': 'Claim',
    'conclusions': 'Claim', 'limitations': 'Limitation', 'references': 'References',
    'theoretical analysis': 'Discussion', 'future work': 'Discussion',
}

RELATIONS = ['supports', 'addresses', 'requires', 'contradicts', 'compares_with']
KINDS = list(dict.fromkeys([*HEADINGS.values(), 'Hypothesis', 'Contribution', 'Equation', 'Section', 'Figure', 'Table']))


class ProvenanceAggregator(PDFPageAggregator):
    def begin_page(self, page, ctm):
        self.page_transform = ctm
        super().begin_page(page, ctm)

    def pdf_bbox(self, bbox):
        a, b, c, d, e, f = self.page_transform
        determinant = a * d - b * c
        points = [((d * (x - e) - c * (y - f)) / determinant,
                   (a * (y - f) - b * (x - e)) / determinant)
                  for x in (bbox[0], bbox[2]) for y in (bbox[1], bbox[3])]
        xs, ys = zip(*points)
        return [min(xs), min(ys), max(xs), max(ys)]


def page_images(container):
    for item in container:
        if isinstance(item, LTImage):
            yield item
        elif isinstance(item, LTFigure):
            yield from page_images(item)


def artifact_kind(text):
    first = text.splitlines()[0]
    if re.match(r'(?i)^(fig(?:ure)?\.?|table)\s+[A-Z]?\d+[\s.:]', first):
        return 'Table' if first.casefold().startswith('table') else 'Figure'
    if len(text) < 300 and re.search(r'\(\d+(?:\.\d+)?\)\s*$', text) and re.search(r'[=≤≥∑∫]', text):
        return 'Equation'
    return None


def inspect_pdf(raw, title):
    paper = {'id': hashlib.sha256(raw).hexdigest(), 'title': title, 'pages': 0,
             'sources': [], 'nodes': [], 'edges': []}
    section = 'Unclassified'
    current = None
    resources = PDFResourceManager()
    device = ProvenanceAggregator(resources, laparams=LAParams(detect_vertical=True))
    interpreter = PDFPageInterpreter(resources, device)
    for number, pdf_page in enumerate(PDFPage.get_pages(io.BytesIO(raw)), 1):
        if number > 300:
            raise ValueError('PDF exceeds the 300-page limit.')
        paper['pages'] = number
        interpreter.process_page(pdf_page)
        page = device.get_result()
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
                                     'section': section, 'bbox': list(box.bbox),
                                     'pdf_bbox': device.pdf_bbox(box.bbox)})
            if match := artifact_kind(content):
                paper['nodes'].append({'id': f'artifact-{source_id}', 'label': first[:120],
                                       'kind': match, 'origin': 'artifact candidate',
                                       'sources': [source_id]})
            if current:
                current['sources'].append(source_id)
        paper.setdefault('image_regions', []).extend(
            {'page': number, 'pdf_bbox': device.pdf_bbox(image.bbox)}
            for image in page_images(page))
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
