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
from bibliography import extract_references, link_citations
from scan_ocr import macos_ocr

HEADINGS = {
    'abstract': 'Overview', 'introduction': 'Research Problem',
    'related work': 'Research Gap', 'method': 'Mechanism', 'methods': 'Mechanism',
    'methodology': 'Mechanism', 'approach': 'Mechanism', 'experiments': 'Experiment',
    'evaluation': 'Experiment', 'analysis': 'Discussion', 'related works': 'Research Gap',
    'introduction and motivating work': 'Research Problem', 'proposed method': 'Mechanism',
    'results': 'Experiment', 'discussion': 'Discussion', 'conclusion': 'Claim',
    'conclusions': 'Claim', 'limitations': 'Limitation', 'references': 'References', 'bibliography': 'References',
    'theoretical analysis': 'Discussion', 'future work': 'Discussion',
    'acknowledgements': 'Section', 'acknowledgments': 'Section', 'appendix': 'Section',
}

RELATIONS = ['supports', 'addresses', 'requires', 'contradicts', 'compares_with']
KINDS = list(dict.fromkeys([*HEADINGS.values(), 'Hypothesis', 'Contribution', 'Equation', 'Section', 'Figure', 'Table']))


class ProvenanceAggregator(PDFPageAggregator):
    def begin_page(self, page, ctm):
        self.page_transform = ctm
        super().begin_page(page, ctm)

    def pdf_bbox(self, bbox):
        return user_bounds(bbox, self.page_transform)


def user_bounds(bbox, transform):
    a, b, c, d, e, f = transform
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
    scans = {}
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
        captioned_figures = []
        initial_count = len(paper['sources'])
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
                elif match == 'Figure':
                    captioned_figures.append((artifact, caption))
        if len(paper['sources']) == initial_count:
            scans[number] = (page.width, page.height, device.page_transform)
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
        images = [image.bbox for image in page_images(page) if image.width >= 18 and image.height >= 18]
        paper['image_regions'].extend({'page': number, 'pdf_bbox': device.pdf_bbox(bounds)} for bounds in images)
        matches = []
        for index, (_, caption) in enumerate(captioned_figures):
            left, bottom, right, top = caption['bbox']
            for bounds in images:
                x0, y0, x1, y1 = bounds
                gap = max(bottom - y1, y0 - top)
                overlap = min(right, x1) - max(left, x0)
                if -5 <= gap <= 85 and overlap >= min(right - left, x1 - x0) * .7:
                    matches.append((abs(gap) + (8 if y0 < bottom else 0), index, bounds))
        used_captions, used_regions = set(), set()
        for _, index, bounds in sorted(matches):
            if index in used_captions or bounds in used_regions:
                continue
            used_captions.add(index)
            used_regions.add(bounds)
            artifact, caption = captioned_figures[index]
            ident = 'figure-' + caption['id']
            supplemental_sources.append({**caption, 'id': ident, 'type': 'figure_region',
                                         'bbox': list(bounds), 'pdf_bbox': device.pdf_bbox(bounds)})
            artifact['sources'].append(ident)
    scanned = macos_ocr(raw, list(scans))
    paper['empty_pages'] = list(scans)
    paper['ocr_attempted'] = [result['number'] for result in scanned]
    for result in scanned:
        number = result['number']
        width, height, transform = scans[number]
        anchors = []
        for index, line in enumerate(result['lines'][:180], 1):
            x0, y0, x1, y1 = line['rect']
            if not 0 <= x0 <= x1 <= 1 or not 0 <= y0 <= y1 <= 1:
                continue
            bbox = [x0 * width, y0 * height, x1 * width, y1 * height]
            ident = f'ocr-p{number}-{index}'
            anchors.append(ident)
            supplemental_sources.append({'id': ident, 'type': 'ocr', 'page': number,
                                         'text': line['text'], 'section': 'OCR transcription',
                                         'confidence': line['confidence'], 'bbox': bbox,
                                         'pdf_bbox': user_bounds(bbox, transform)})
        if anchors:
            paper['nodes'].append({'id': f'ocr-p{number}', 'label': f'Scanned page {number}',
                                   'kind': 'Overview', 'origin': 'OCR candidate', 'sources': anchors})
    paper['sources'].extend(supplemental_sources)
    paper['references'] = extract_references(paper['sources'])
    link_citations(paper['sources'], paper['references'])
    if not paper['sources']:
        raise ValueError('No embedded text found. Enable optional macOS OCR or import a PDF with a text layer.')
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
