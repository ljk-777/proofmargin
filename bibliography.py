"""Conservative links from inline citation markers to extracted references."""
import re
from collections import defaultdict

NUMBERED = re.compile(r'^\[(\d{1,3})\]\s+(.{8,})')
AUTHOR = re.compile(r"^([A-ZÀ-Þ][\w'’.-]+),\s+")
YEAR = re.compile(r'(?<!\d)((?:19|20)\d{2}[a-z]?)(?!\d)')
DOI = re.compile(r'\b10\.\d{4,9}/[-._;()/:\w]+', re.IGNORECASE)
INLINE_AUTHOR = re.compile(r"\b([A-ZÀ-Þ][\w'’.-]+)(?: et al\.)?\s*[,\(]\s*((?:19|20)\d{2}[a-z]?)\b")
INLINE_NUMBERED = re.compile(r'\[(\d{1,3}(?:\s*[,;]\s*\d{1,3})*)\]')


def is_bibliography(section):
    section = re.sub(r'^\d+(?:\.\d+)*[.)]?\s+', '', section)
    return section.casefold() in ('references', 'bibliography')


def extract_references(sources):
    entries = []
    for source in sources:
        text = source['text']
        if not is_bibliography(source['section']):
            continue
        for line in text.splitlines():
            if match := NUMBERED.match(line.strip()):
                entries.append({'source': source['id'], 'page': source['page'],
                                'number': match[1], 'label': '[' + match[1] + ']',
                                'title': match[2]})
        if (author := AUTHOR.match(text)) and (year := YEAR.search(text)):
            entry = {'source': source['id'], 'page': source['page'],
                     'label': author[1] + ' ' + year[1], 'author': author[1], 'year': year[1],
                     'title': ' '.join(text.split())[:400]}
            if doi := DOI.search(text):
                entry['doi'] = doi[0].rstrip('.,;)')
            entries.append(entry)
    return entries


def link_citations(sources, entries):
    by_number = defaultdict(list)
    by_author = defaultdict(list)
    for index, entry in enumerate(entries):
        if 'number' in entry:
            by_number[entry['number']].append(index)
        else:
            by_author[(entry['author'].casefold(), entry['year'])].append(index)
    for source in sources:
        if is_bibliography(source['section']) or source.get('type'):
            continue
        matches = []
        for marker in INLINE_NUMBERED.findall(source['text']):
            for number in re.split(r'\s*[,;]\s*', marker):
                if len(by_number[number]) == 1:
                    matches.extend(by_number[number])
        for author, year in INLINE_AUTHOR.findall(source['text']):
            key = (author.casefold(), year)
            if len(by_author[key]) == 1:
                matches.extend(by_author[key])
        if matches:
            source['reference_indices'] = list(dict.fromkeys(matches))[:20]
