"""Recover candidate rows and cell coordinates for captioned, ruled PDF tables."""
from collections import defaultdict
from statistics import median

from pdfminer.layout import LTChar, LTLine, LTRect, LTTextBox, LTTextLine


def rule_regions(page):
    groups = defaultdict(list)
    for item in page:
        if isinstance(item, (LTLine, LTRect)) and item.height <= 1.5 and item.width >= 65:
            key = (round(item.x0 / 2), round(item.x1 / 2))
            groups[key].append((item.x0, item.x1, (item.y0 + item.y1) / 2))
    regions = []
    for entries in groups.values():
        bands = []
        for rule in sorted(entries, key=lambda entry: -entry[2]):
            if not bands or bands[-1][-1][2] - rule[2] > 125:
                bands.append([])
            if not bands[-1] or bands[-1][-1][2] - rule[2] > 2:
                bands[-1].append(rule)
        for band in bands:
            if len(band) >= 3 and 12 <= band[0][2] - band[-1][2] <= 330:
                regions.append((min(item[0] for item in band), band[-1][2],
                                max(item[1] for item in band), band[0][2]))
    return regions


def characters(page):
    return [character for box in page if isinstance(box, LTTextBox)
            for line in box if isinstance(line, LTTextLine)
            for character in line if isinstance(character, LTChar) and character.get_text().strip()]


def text_for(char):
    text = char.get_text()
    if char.fontname.split('+')[-1] in ('Dingbats', 'ZapfDingbats'):
        # Standard ZapfDingbats character 51 (a19) and 55 (a23).
        return {'(cid:51)': '✓', '(cid:55)': '✗'}.get(text, text)
    return text


def text_rows(glyphs, region, transform):
    x0, y0, x1, y1 = region
    glyphs = [ch for ch in glyphs if x0 - 2 < (ch.x0 + ch.x1) / 2 < x1 + 2
              and y0 < (ch.y0 + ch.y1) / 2 < y1]
    if not glyphs or len(glyphs) > 4800:
        return []
    typical = median(ch.size for ch in glyphs)
    row_groups = []
    anchor = None
    for ch in sorted(glyphs, key=lambda item: -(item.y0 + item.y1)):
        height = (ch.y0 + ch.y1) / 2
        if anchor is None or anchor - height > max(2, typical * 0.4):
            row_groups.append([])
            anchor = height
        row_groups[-1].append(ch)
    rows = []
    for row in row_groups[:70]:
        values = []
        group = []
        previous = None
        for ch in sorted(row, key=lambda item: item.x0):
            gap = ch.x0 - previous.x1 if previous is not None else 0
            if gap > max(5.0, typical * 0.65):
                values.append(group)
                group = []
                gap = 0
            group.append((ch, gap))
            previous = ch
        if group:
            values.append(group)
        cells = []
        for value in values:
            text = ''.join((' ' if gap > 1.0 else '') + text_for(ch) for ch, gap in value)
            bounds = (min(ch.x0 for ch, _ in value), min(ch.y0 for ch, _ in value),
                      max(ch.x1 for ch, _ in value), max(ch.y1 for ch, _ in value))
            cells.append({'text': text[:160], 'pdf_bbox': transform(bounds)})
        rows.append(cells)
    if sum(len(row) >= 3 for row in rows) < 2:
        return []
    return rows


def extract_captioned_tables(page, tables, transform):
    if not tables:
        return []
    regions = rule_regions(page)
    if not regions:
        return []
    glyphs = characters(page)
    used = set()
    result = []
    for node, caption, (cx0, cy0, cx1, cy1) in tables:
        nearby = []
        for region in regions:
            if region in used:
                continue
            overlap = max(0, min(cx1, region[2]) - max(cx0, region[0]))
            distance = max(cy0 - region[3], region[1] - cy1)
            if overlap >= min((region[2] - region[0]) * 0.6, (cx1 - cx0) * 0.75) and -4 <= distance <= 54:
                nearby.append((abs(distance), region))
        for _, region in sorted(nearby):
            rows = text_rows(glyphs, region, transform)
            if not rows:
                continue
            used.add(region)
            text = '\n'.join(' | '.join(cell['text'] for cell in row) for row in rows)
            result.append((node, {'id': 'table-' + caption['id'], 'type': 'table',
                                  'page': caption['page'], 'section': caption['section'],
                                  'text': text, 'bbox': list(region), 'pdf_bbox': transform(region),
                                  'rows': rows}))
            break
    return result


def normalize_label(value):
    return ' '.join(value.casefold().split())


def lookup_cell(rows, row_label, column_label):
    """Resolve an exact header and row label only when their geometry is unambiguous."""
    row_label, column_label = normalize_label(row_label), normalize_label(column_label)
    if not row_label or not column_label:
        raise ValueError('Enter the table row and column labels.')
    matching_rows = [
        (index, cells, matching[0])
        for index, cells in enumerate(rows)
        if (matching := [j for j, cell in enumerate(cells) if normalize_label(cell['text']) == row_label])
        and len(matching) == 1
    ]
    if len(matching_rows) != 1:
        raise ValueError('The row label is missing or ambiguous. Select the original cell directly.')
    row_index, cells, row_heading_index = matching_rows[0]
    labels = [cell for earlier in rows[:min(row_index, 4)] for cell in earlier
              if normalize_label(cell['text']) == column_label]
    if len(labels) != 1:
        raise ValueError('The column label is missing or ambiguous. Select the original cell directly.')
    heading = labels[0]
    left, _, right, _ = heading['pdf_bbox']
    center = (left + right) / 2
    candidates = []
    for index, cell in enumerate(cells):
        if index == row_heading_index:
            continue
        first, _, last, _ = cell['pdf_bbox']
        gap = max(0, left - last, first - right)
        if gap <= 7:
            candidates.append((abs(center - (first + last) / 2), index))
    candidates.sort()
    if not candidates or len(candidates) > 1 and candidates[1][0] - candidates[0][0] < 6:
        raise ValueError('The column alignment is uncertain. Select the original cell directly.')
    index = candidates[0][1]
    return {'row': row_index, 'column': index, 'text': cells[index]['text'],
            'row_label': cells[row_heading_index]['text'], 'column_label': heading['text']}
