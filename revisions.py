"""Add new layout data without invalidating existing paper, source or node IDs."""
from collections import defaultdict

PARSER_VERSION = 6


def same_location(left, right):
    if left.get('page') != right.get('page') or left['text'] != right['text']:
        return False
    return all(abs(a - b) <= 1.0 for a, b in zip(left['bbox'], right['bbox'], strict=True))


def merge_layout(paper, fresh):
    sources_by_text = defaultdict(list)
    known_sources = {source['id']: source for source in paper['sources']}
    for source in paper['sources']:
        source.pop('reference_indices', None)
        sources_by_text[(source.get('page'), source['text'])].append(source)
    source_ids = {}
    added_sources = 0
    for incoming in fresh['sources']:
        old = known_sources.get(incoming['id'])
        matches = [source for source in sources_by_text[(incoming['page'], incoming['text'])]
                   if same_location(source, incoming)]
        if not old or not same_location(old, incoming):
            old = matches[0] if len(matches) == 1 else None
        if old:
            for key in ('pdf_bbox', 'rows', 'type', 'reference_indices'):
                if key in incoming:
                    old[key] = incoming[key]
            source_ids[incoming['id']] = old['id']
            continue
        ident = incoming['id']
        while ident in known_sources:
            ident = f'v{PARSER_VERSION}-{ident}'
        source_ids[incoming['id']] = ident
        new = {**incoming, 'id': ident}
        paper['sources'].append(new)
        known_sources[ident] = new
        added_sources += 1
    node_ids = {}
    added_nodes = set()
    known_nodes = {node['id']: node for node in paper['nodes']}
    by_anchor = {node['sources'][0]: node for node in paper['nodes']
                 if node['sources'] and node['origin'] in ('heading heuristic', 'artifact candidate', 'user edit')}
    for incoming in fresh['nodes']:
        references = [source_ids[ident] for ident in incoming['sources']]
        old_node = by_anchor.get(references[0]) if references else None
        if old_node:
            node_ids[incoming['id']] = old_node['id']
            if old_node['origin'] == 'artifact candidate' and incoming['kind'] == old_node['kind']:
                old_node['sources'] = list(dict.fromkeys([*old_node['sources'], *references]))
            continue
        ident = incoming['id']
        while ident in known_nodes:
            ident = f'v{PARSER_VERSION}-{ident}'
        node_ids[incoming['id']] = ident
        added_nodes.add(ident)
        new = {**incoming, 'id': ident, 'sources': references}
        paper['nodes'].append(new)
        known_nodes[ident] = new
    for edge in fresh['edges']:
        origin, destination = node_ids[edge['from']], node_ids[edge['to']]
        if origin != destination and (origin in added_nodes or destination in added_nodes):
            new = {**edge, 'from': origin, 'to': destination}
            if new not in paper['edges']:
                paper['edges'].append(new)
    for field in ('pages', 'image_regions', 'parser_version', 'empty_pages', 'ocr_attempted'):
        paper[field] = fresh[field]
    paper['references'] = [{**reference, 'source': source_ids[reference['source']]}
                           for reference in fresh['references']]
    return {'new_sources': added_sources, 'new_nodes': len(added_nodes)}
