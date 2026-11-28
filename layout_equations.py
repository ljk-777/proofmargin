"""Find visual regions beside standalone numbered equation labels."""
import re

from pdfminer.layout import LTTextBox, LTTextLine

EQUATION_NUMBER = re.compile(r'^\(\d{1,3}(?:\.\d{1,3})?\)$')
OPERATORS = re.compile(r'[=+−≈∝≜≔≤≥∑∏∫∈⊗⊕]|\b(?:arg max|arg min)\b')


def extract_numbered_equations(page):
    lines = [(line, line.get_text().strip()) for box in page if isinstance(box, LTTextBox)
             for line in box if isinstance(line, LTTextLine) and line.get_text().strip()]
    middle = (page.x0 + page.x1) / 2
    split_columns = (any(line.x1 < middle and line.width > page.width * .26 for line, _ in lines)
                     and any(line.x0 > middle and line.width > page.width * .26 for line, _ in lines))
    for marker, label in lines:
        if not EQUATION_NUMBER.fullmatch(label):
            continue
        column_start = middle if split_columns and marker.x0 > middle else page.x0
        radius = max(7, marker.height * 1.35)
        fragments = [
            (line, text) for line, text in lines
            if column_start <= line.x0 < marker.x0 and line.x1 <= marker.x0 + 2
            and abs((line.y0 + line.y1 - marker.y0 - marker.y1) / 2) <= radius
            and not EQUATION_NUMBER.fullmatch(text)
        ]
        if not 1 <= len(fragments) <= 20 or not any(OPERATORS.search(text) for _, text in fragments):
            continue
        if any(len(text) > 110 or text.endswith('.') and len(text.split()) > 8 for _, text in fragments):
            continue
        ordered = sorted(fragments, key=lambda item: (item[0].x0, -item[0].y1))
        region = [min(line.x0 for line, _ in ordered), min(marker.y0, *(line.y0 for line, _ in ordered)),
                  marker.x1, max(marker.y1, *(line.y1 for line, _ in ordered))]
        yield label, ' '.join([*(text for _, text in ordered), label]), region
