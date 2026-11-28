"""Read bounded source files without compiling or expanding TeX commands."""
import gzip
import hashlib
import io
import re
import tarfile
from pathlib import PurePosixPath

FILE_LIMIT = 512 * 1024
ARCHIVE_LIMIT = 16 * 1024 * 1024
DISPLAY_MATH = re.compile(
    r'\\begin\{(?P<env>equation\*?|align\*?|gather\*?)\}(?P<body>.*?)'
    r'\\end\{(?P=env)\}|\\\[(?P<bracket>.*?)\\\]', re.DOTALL)
SECTION = re.compile(r'\\(?:sub){0,2}section\*?\{([^{}]+)\}')
LABEL = re.compile(r'\\label\{([^{}]+)\}')
CITATIONS = re.compile(r'\\cite\w*\{([^{}]+)\}')


def tex_archive(raw):
    """Yield regular .tex files from plain TeX or a bounded gzip/tar payload."""
    if raw.startswith(b'\x1f\x8b'):
        with gzip.GzipFile(fileobj=io.BytesIO(raw)) as stream:
            raw = stream.read(ARCHIVE_LIMIT + 1)
        if len(raw) > ARCHIVE_LIMIT:
            raise ValueError('The expanded archive exceeds 16 MiB.')
    try:
        archive = tarfile.open(fileobj=io.BytesIO(raw), mode='r:')
    except tarfile.ReadError:
        if len(raw) <= FILE_LIMIT:
            yield 'main.tex', raw
        return
    with archive:
        count = 0
        for member in archive:
            name = PurePosixPath(member.name)
            if (member.isfile() and 0 < member.size <= FILE_LIMIT and name.suffix.lower() == '.tex'
                and not name.is_absolute() and '..' not in name.parts and len(str(name)) <= 240):
                stream = archive.extractfile(member)
                if stream is not None:
                    with stream:
                        yield str(name), stream.read(FILE_LIMIT + 1)
                    count += 1
                    if count == 30:
                        break


def attach_source(paper, name, raw):
    if len(raw) > FILE_LIMIT or not raw:
        raise ValueError('Each TeX source file must be between 1 byte and 512 KiB.')
    try:
        original = raw.decode('utf-8-sig')
    except UnicodeDecodeError:
        raise ValueError('TeX source files must be encoded as UTF-8.') from None
    if '\x00' in original:
        raise ValueError('Expected plain TeX text.')
    if not re.search(r'\\\w+|\\\[', original):
        raise ValueError('Expected TeX commands.')
    source_files = paper.setdefault('source_files', [])
    digest = hashlib.sha256(raw).hexdigest()
    if any(item['sha256'] == digest for item in source_files):
        return False
    if len(source_files) >= 60 or sum(item['bytes'] for item in source_files) + len(raw) > 4 * 1024 * 1024:
        raise ValueError('Attached source exceeds the per-paper limit.')
    source_files.append({'name': name, 'sha256': digest, 'bytes': len(raw), 'text': original})
    searchable = re.sub(r'(?<!\\)%[^\n]*', lambda match: ' ' * len(match[0]), original)
    for index, match in enumerate(DISPLAY_MATH.finditer(searchable), 1):
        if index > 500:
            break
        body = match['body'] if match['body'] is not None else match['bracket']
        if len(body) > 6000:
            continue
        labels = LABEL.findall(body)
        headings = list(SECTION.finditer(searchable, 0, match.start()))
        section = headings[-1][1] if headings else 'LaTeX source'
        line = original.count('\n', 0, match.start()) + 1
        end_line = original.count('\n', 0, match.end()) + 1
        ident = f'tex-{digest}-{index}'
        math = LABEL.sub('', body).strip()
        if match['env'] in {'align', 'align*', 'gather', 'gather*'}:
            environment = 'aligned' if match['env'].startswith('align') else 'gathered'
            math = f'\\begin{{{environment}}}{math}\\end{{{environment}}}'
        paper['sources'].append({'id': ident, 'type': 'latex', 'file': name, 'line': line,
                                 'end_line': end_line, 'page': None, 'section': section,
                                 'text': original[match.start():match.end()], 'latex': math,
                                 'citations': CITATIONS.findall(body)})
        paper['nodes'].append({'id': ident, 'label': ('Equation · ' + (labels[0] if labels else str(index)))[:160],
                               'kind': 'Equation', 'origin': 'LaTeX source', 'sources': [ident]})
    return True
