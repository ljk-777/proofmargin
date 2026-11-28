"""PDF provenance and candidate graph construction."""
import hashlib
import io
import re
from collections import defaultdict

from pdfminer.converter import PDFPageAggregator
from pdfminer.layout import LAParams, LTFigure, LTImage, LTTextBox, LTChar
from pdfminer.pdfinterp import PDFPageInterpreter, PDFResourceManager
from pdfminer.pdfpage import PDFPage

from layout_tables import extract_captioned_tables
from layout_equations import extract_numbered_equations
from revisions import PARSER_VERSION

HEADINGS = {
    'abstract': 'Overview', 'introduction': 'Research Problem',
    'related work': 'Research Gap', 'method': 'Mechanism', 'methods': 'Mechanism',
    'methodology': 'Mechanism', 'approach': 'Mechanism', 'experiments': 'Experiment',
    'evaluation': 'Experiment', 'analysis': 'Discussion', 'related works': 'Research Gap',
    'introduction and motivating work': 'Research Problem', 'proposed method': 'Mechanism',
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
    if not text:
        return None
    first = text.splitlines()[0]
    if re.match(r'(?i)^(fig(?:ure)?\.?|table)\s+[A-Z]?\d+[.:](?=\s|$)', first):
        return 'Table' if first.casefold().startswith('table') else 'Figure'
    if len(text) < 300 and re.search(r'\(\d+(?:\.\d+)?\)\s*$', text) and re.search(r'[=≤≥∑∫]', text):
        return 'Equation'
    return None


NUMBERED_HEADING = re.compile(r'^(\d{1,2}(?:\.\d{1,2})*)[.)]?\s+([A-Za-z][\w /,:+()–-]{2,96})$')


def heading_type(box, line):
    match = NUMBERED_HEADING.fullmatch(line)
    title = match[2] if match else line
    normalized = title.casefold()
    kind = HEADINGS.get(normalized)
    chars = [char for char in next(iter(box)) if isinstance(char, LTChar) and char.get_text().strip()]
    styled = bool(chars) and sum(bool(re.search(r'(?i)bold|medi|demi|semib', char.fontname))
                                 for char in chars) >= len(chars) * .65
    if match:
        depth = match[1].count('.') + 1
        if depth > 1:
            if not styled and not title.isupper():
                return None
            return 'Section'
        if kind:
            return kind
        if styled or title.isupper():
            if re.search(r'\b(?:method|approach|algorithm|actor-critic)\b', normalized):
                return 'Mechanism'
            if re.search(r'\b(?:experiment|evaluation|benchmark)s?\b', normalized):
                return 'Experiment'
            if normalized.startswith('introduction'):
                return 'Research Problem'
            return 'Section'
    if kind and (styled or len(list(box)) > 1):
        return kind
    return None


def inspect_pdf(raw, title):
    paper = {'id': hashlib.sha256(raw).hexdigest(), 'title': title, 'pages': 0,
             'sources': [], 'nodes': [], 'edges': [],
             'image_regions': [], 'parser_version': PARSER_VERSION}
    section = 'Unclassified'
    current = None
    supplemental_sources = []
    references = []
    resources = PDFResourceManager()
    device = ProvenanceAggregator(resources, laparams=LAParams(detect_vertical=True))
    interpreter = PDFPageInterpreter(resources, device)
    for number, pdf_page in enumerate(PDFPage.get_pages(io.BytesIO(raw)), 1):
        if number > 300:
            raise ValueError('PDF exceeds the 300-page limit.')
        paper['pages'] = number
        interpreter.process_page(pdf_page)
        page = device.get_result()
        captioned_tables = []
        for box in page:
            if not isinstance(box, LTTextBox) or not (content := box.get_text().strip()):
                continue
            first = content.splitlines()[0].strip()
            source_id = f'p{number}-b{len(paper["sources"]) + 1}'
            if kind := heading_type(box, first):
                section = first
                current = {'id': source_id, 'label': first, 'kind': kind,
                           'origin': 'heading heuristic', 'sources': []}
                paper['nodes'].append(current)
            source = {'id': source_id, 'page': number, 'text': content, 'section': section,
                      'bbox': list(box.bbox), 'pdf_bbox': device.pdf_bbox(box.bbox)}
            paper['sources'].append(source)
            if current:
                current['sources'].append(source_id)
                if current['kind'] == 'References' and current['id'] != source_id:
                    references.extend({'source': source_id, 'page': number, 'number': hit[1], 'title': hit[2]}
                                      for line in content.splitlines()
                                      if (hit := re.match(r'^\[(\d{1,3})\]\s+(.{8,})', line)))
            match = artifact_kind(content)
            artifact_text = first
            caption = source
            if not match:
                for offset, line in enumerate(box):
                    if offset and (match := artifact_kind(line.get_text().strip())) in ('Table', 'Figure'):
                        artifact_text = line.get_text().strip()
                        caption_lines = list(box)[offset:]
                        caption_box = [min(item.x0 for item in caption_lines), min(item.y0 for item in caption_lines),
                                       max(item.x1 for item in caption_lines), max(item.y1 for item in caption_lines)]
                        caption = {**source, 'id': f'caption-{source_id}',
                                   'text': ''.join(item.get_text() for item in caption_lines).strip(),
                                   'bbox': caption_box, 'pdf_bbox': device.pdf_bbox(caption_box)}
                        supplemental_sources.append(caption)
                        break
                else:
                    match = None
            if match:
                artifact = {'id': 'artifact-' + caption['id'], 'label': artifact_text[:120],
                            'kind': match, 'origin': 'artifact candidate', 'sources': [caption['id']]}
                paper['nodes'].append(artifact)
                if match == 'Table':
                    captioned_tables.append((artifact, caption, caption['bbox']))
        for index, (label, text, box) in enumerate(extract_numbered_equations(page), 1):
            ident = f'equation-p{number}-{index}'
            supplemental_sources.append({'id': ident, 'type': 'pdf_equation', 'page': number,
                                         'text': text, 'section': 'Numbered PDF equation',
                                         'bbox': box, 'pdf_bbox': device.pdf_bbox(box)})
            paper['nodes'].append({'id': ident, 'label': 'Equation ' + label, 'kind': 'Equation',
                                   'origin': 'artifact candidate', 'sources': [ident]})
        for artifact, table in extract_captioned_tables(page, captioned_tables, device.pdf_bbox):
            artifact['sources'].append(table['id'])
            supplemental_sources.append(table)
        paper['image_regions'].extend(
            {'page': number, 'pdf_bbox': device.pdf_bbox(image.bbox)}
            for image in page_images(page))
    paper['sources'].extend(supplemental_sources)
    paper['references'] = references
    if not paper['sources']:
        raise ValueError('No embedded text found. OCR is currently unavailable.')
    if not paper['nodes']:
        paper['nodes'].append({'id': 'reading', 'label': 'Unclassified text',
                               'kind': 'Overview', 'origin': 'heading heuristic',
                               'sources': [s['id'] for s in paper['sources']]})
    nodes_by_kind = defaultdict(list)
    for node in paper['nodes']:
        nodes_by_kind[node['kind']].append(node)
    for origin, destination, relation in [('Mechanism', 'Research Problem', 'addresses'),
                                          ('Experiment', 'Claim', 'supports')]:
        for node in nodes_by_kind[origin][:10]:
            for target in nodes_by_kind[destination][:2]:
                paper['edges'].append({'from': node['id'], 'to': target['id'],
                                       'relation': relation, 'origin': 'unverified candidate'})
    return paper
