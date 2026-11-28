"""Local Zotero ingestion and researcher-provided GitHub references."""
import json
import re
import urllib.request
from pathlib import Path
from urllib.parse import unquote, urlencode, urlsplit
from uuid import uuid4

from provider import NoRedirect
from research import field

ZOTERO_ROOT = 'http://127.0.0.1:23119/api/users/0'
ZOTERO_KEY = re.compile(r'[A-Z0-9]{8}')


def zotero_get(path, as_json=True):
    request = urllib.request.Request(ZOTERO_ROOT + path, headers={'Zotero-API-Version': '3'})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    try:
        with opener.open(request, timeout=6) as response:
            raw = response.read(1_000_001)
        if len(raw) > 1_000_000:
            raise ValueError()
        return json.loads(raw) if as_json else raw.decode('utf-8').strip()
    except (OSError, ValueError):
        raise ValueError('Zotero is unavailable. Start Zotero and enable its local API in Settings → Advanced.') from None


def zotero_search(query):
    query = field(query, 200)
    params = urlencode({'q': query, 'limit': 25, 'format': 'json'})
    rows = zotero_get(f'/items/top?{params}')
    if not isinstance(rows, list):
        raise ValueError('Unexpected Zotero search response.')
    result = []
    for row in rows[:25]:
        data = row['data']
        if data.get('itemType') in ('note', 'attachment', 'annotation'):
            continue
        key = data['key']
        title = data.get('title') or 'Untitled'
        authors = [item.get('name') or ' '.join((item.get('firstName', ''), item.get('lastName', ''))).strip()
                   for item in data.get('creators', [])[:8]]
        date = data.get('date', '')
        result.append({'key': key, 'title': title, 'authors': authors, 'date': date})
    return result


def zotero_attachments(key):
    if not isinstance(key, str) or not ZOTERO_KEY.fullmatch(key):
        raise ValueError('Invalid Zotero item key.')
    children = zotero_get(f'/items/{key}/children?limit=50&format=json')
    if not isinstance(children, list):
        raise ValueError('Unexpected Zotero attachments response.')
    return [{'key': child['data']['key'], 'title': child['data'].get('title', 'PDF')}
            for child in children if child['data'].get('itemType') == 'attachment' and
            child['data'].get('contentType') == 'application/pdf' and
            child['data'].get('linkMode') not in ('linked_url', 'embedded_image')]


def zotero_pdf(item, attachment, limit):
    children = zotero_attachments(item)
    if not any(child['key'] == attachment for child in children) or not ZOTERO_KEY.fullmatch(attachment):
        raise ValueError('Choose a PDF attachment belonging to the selected Zotero item.')
    obj = zotero_get(f'/items/{item}?format=json')['data']
    locator = urlsplit(zotero_get(f'/items/{attachment}/file/view/url', as_json=False))
    if locator.scheme != 'file' or locator.netloc not in ('', 'localhost'):
        raise ValueError('The selected PDF attachment is not available locally.')
    path = Path(unquote(locator.path))
    if not path.is_absolute() or path.suffix.lower() != '.pdf' or not path.is_file():
        raise ValueError('The selected PDF attachment is not available locally.')
    with path.open('rb') as stream:
        raw = stream.read(limit + 1)
    title = obj.get('title') or path.name
    return raw, title, {'item': item, 'attachment': attachment, 'title': title, 'doi': obj.get('DOI', ''),
                        'date': obj.get('date', '')}


def save_code_link(paper, body):
    node_id = body['node']
    if node_id and not any(node['id'] == node_id for node in paper['nodes']):
        raise ValueError('Select a valid node.')
    url = field(body['url'], 1200)
    link = urlsplit(url)
    segments = link.path.strip('/').split('/')
    if (link.scheme != 'https' or link.netloc != 'github.com' or link.query or len(segments) < 2 or
        not all(re.fullmatch(r'[a-zA-Z0-9_.-]+', value) and value not in ('.', '..') for value in segments[:2])):
        raise ValueError('Enter a GitHub repository URL or a permanent GitHub file URL.')
    if len(segments) > 2 and (len(segments) < 5 or segments[2] != 'blob' or
                              not re.fullmatch(r'[a-fA-F0-9]{40}', segments[3])):
        raise ValueError('Use a file permalink with a full commit SHA.')
    if link.fragment and (len(segments) < 5 or not re.fullmatch(r'L[1-9]\d*(?:-L[1-9]\d*)?', link.fragment)):
        raise ValueError('Use a GitHub line-number fragment such as #L12-L24.')
    links = paper.setdefault('code_links', [])
    name = field(body.get('label', ''), 160) or '/'.join(segments[:2])
    if not any(item['url'] == url and item['node'] == node_id for item in links):
        links.append({'id': uuid4().hex, 'node': node_id, 'label': name, 'url': url, 'origin': 'user'})
