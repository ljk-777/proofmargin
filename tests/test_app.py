import base64
import json
import tempfile
import threading
import unittest
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest.mock import patch

import app
from bibliography import extract_references, link_citations
from engine import inspect_pdf


def sample_pdf(variant="Error declined from 10 to 8.", rotation=0, table=False, blank=False):
    """Original two-page synthetic paper with a known citation on page two."""
    texts = [
        'BT /F1 16 Tf 50 730 Td (1 Introduction) Tj 0 -20 Td (Does calibration reduce error?) Tj ET '
        'BT /F1 16 Tf 50 620 Td (2 Methods) Tj 0 -20 Td (Apply a fixed calibration constant.) Tj ET',
        f'BT /F1 16 Tf 50 730 Td (3 Results) Tj 0 -20 Td ({variant}) Tj ET '
        'BT /F1 16 Tf 50 620 Td (4 Conclusion) Tj 0 -20 Td (The calibration reduced measured error.) Tj ET',
    ]
    if table:
        texts[1] += (
            ' BT /F1 14 Tf 50 515 Td (Table 1: Results by split.) Tj ET '
            '50 482 m 330 482 l S 50 456 m 330 456 l S 50 400 m 330 400 l S '
            'BT /F1 12 Tf 60 467 Td (Split) Tj 90 0 Td (Baseline) Tj 105 0 Td (Ours) Tj ET '
            'BT /F1 12 Tf 60 437 Td (Validation) Tj 90 0 Td (10.0) Tj 105 0 Td (8.0) Tj ET '
            'BT /F1 12 Tf 60 413 Td (Test) Tj 90 0 Td (11.0) Tj 105 0 Td (9.0) Tj ET'
        )
    if blank:
        texts = ['q Q', 'q Q']
    objects = [
        '<< /Type /Catalog /Pages 2 0 R >>',
        '<< /Type /Pages /Kids [3 0 R 4 0 R] /Count 2 >>',
        *[f'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] '
          f'/Rotate {rotation} /Resources << /Font << /F1 5 0 R >> >> /Contents {i} 0 R >>' for i in (6, 7)],
        '<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>',
        *[f'<< /Length {len(t)} >>\nstream\n{t}\nendstream' for t in texts],
    ]
    out = bytearray(b'%PDF-1.4\n')
    offsets = [0]
    for index, obj in enumerate(objects, 1):
        offsets.append(len(out))
        out.extend(f'{index} 0 obj\n{obj}\nendobj\n'.encode())
    xref = len(out)
    out.extend(f'xref\n0 {len(offsets)}\n0000000000 65535 f \n'.encode())
    for offset in offsets[1:]:
        out.extend(f'{offset:010d} 00000 n \n'.encode())
    out.extend(f'trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n'.encode())
    return bytes(out)


class BibliographyTest(unittest.TestCase):
    def test_links_only_unique_bibliographic_anchors(self):
        sources = [
            {'id': 'p1-b1', 'page': 1, 'section': 'Methods',
             'text': 'We follow [12], [9], Lin et al., 2020 and Rao, 2021.'},
            {'id': 'p2-b2', 'page': 2, 'section': '3 References', 'text': '[12] Jones. Publication title 2019.'},
            {'id': 'p2-b3', 'page': 2, 'section': '3 References', 'text': 'Lin, A. Work title. 2020.'},
            {'id': 'p2-b4', 'page': 2, 'section': '3 References', 'text': 'Rao, B. First work title. 2021.'},
            {'id': 'p2-b5', 'page': 2, 'section': '3 References', 'text': 'Rao, B. Another work title. 2021.'},
        ]
        entries = extract_references(sources)
        link_citations(sources, entries)
        self.assertEqual([entries[index]['source'] for index in sources[0]['reference_indices']], ['p2-b2', 'p2-b3'])


class ScanTest(unittest.TestCase):
    def test_ocr_output_has_explicit_origin_and_pdf_coordinate(self):
        raw = sample_pdf(blank=True)
        with patch('engine.macos_ocr', return_value=[
            {'number': 1, 'lines': [{'text': 'Recognized body', 'confidence': .89, 'rect': [.1, .7, .5, .8]}]},
            {'number': 2, 'lines': []},
        ]) as ocr:
            document = inspect_pdf(raw, 'Scan')
        ocr.assert_called_once_with(raw, [1, 2])
        source = document['sources'][0]
        self.assertEqual((source['id'], source['type'], source['page']), ('ocr-p1-1', 'ocr', 1))
        self.assertEqual(source['pdf_bbox'], [61.2, .7 * 792, 306.0, .8 * 792])
        self.assertEqual(document['ocr_attempted'], [1, 2])


class WorkspaceTest(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.object(app, 'DATA', Path(folder)))
        self.enterContext(patch.object(app, 'CONFIG', {}))
        self.server = HTTPServer(('127.0.0.1', 0), app.Handler)
        self.worker = threading.Thread(target=self.server.serve_forever)
        self.worker.start()
        self.addCleanup(self.stop)

    def stop(self):
        self.server.shutdown()
        self.worker.join()
        self.server.server_close()

    def request(self, path, payload=None, header=True, headers=None):
        if isinstance(payload, dict):
            payload = json.dumps(payload).encode()
        req = urllib.request.Request(f'http://127.0.0.1:{self.server.server_port}/api/{path}', payload,
                                     {**({'X-ProofMargin': '1'} if header else {}), **(headers or {})})
        with urllib.request.urlopen(req, timeout=5) as res:
            return json.load(res) if res.headers.get_content_type() == 'application/json' else res.read()

    def test_import_provenance_edit_and_explain(self):
        pdf = sample_pdf()
        ident = self.request('upload', pdf)['id']
        self.assertEqual(self.request(f'papers/{ident}/pdf'), pdf)
        document = self.request(f'papers/{ident}')
        self.assertEqual(document['pages'], 2)
        self.assertEqual(len(document['nodes']), 4)
        claim = next(n for n in document['nodes'] if n['kind'] == 'Claim')
        source = next(s for s in document['sources'] if s['id'] == claim['sources'][0])
        self.assertEqual(source['page'], 2)
        self.assertIn('reduced measured error', source['text'])
        self.assertGreater(source['bbox'][2], source['bbox'][0])
        self.request('edit', {'paper': ident, 'node': claim['id'], 'label': 'Measured error', 'kind': 'Claim'})
        experiment = next(n for n in document['nodes'] if n['kind'] == 'Experiment')
        edge = {'paper': ident, 'node': experiment['id'], 'target': claim['id'], 'relation': 'supports'}
        updated = self.request('edge', {**edge, 'remove': True})
        self.assertFalse(any(e['relation'] == 'supports' for e in updated['edges']))
        updated = self.request('edge', edge)
        self.assertTrue(any(e['relation'] == 'supports' and e['origin'] == 'user' for e in updated['edges']))
        self.request('upload', pdf)
        self.assertEqual(self.request(f'papers/{ident}')['nodes'][-1]['label'], 'Measured error')
        self.request('config', {'base': 'https://example.test/v1', 'key': 'test', 'model': 'test', 'limit': 100})
        body = {'paper': ident, 'node': claim['id'], 'source': source['id'], 'question': 'Why?'}
        with patch.object(app, 'explain', return_value={'answer': 'Example'}) as adapter:
            with self.assertRaises(urllib.error.HTTPError) as error:
                self.request('explain', body)
            error.exception.close()
            adapter.assert_not_called()
            self.assertEqual(self.request('explain', {**body, 'consent': True})['answer'], 'Example')
            self.assertEqual(adapter.call_args.kwargs['sources'],
                             [{key: source[key] for key in ('id', 'page', 'section', 'text')}])

    def test_workspace_evidence_and_incremental_comparison(self):
        first_pdf = sample_pdf()
        first = self.request('upload', first_pdf)['id']
        other = self.request('upload', sample_pdf('Error declined from 10 to 7.'))['id']
        workspace = self.request('workspaces', {'name': 'Calibration'})
        scope = {'workspace': workspace['id']}
        self.request('membership', {**scope, 'paper': first})
        document = self.request(f'papers/{first}')
        result = next(s for s in document['sources'] if 'Error declined' in s['text'])
        claim = document['claim_matrix'][0]
        self.assertIsNone(claim['review'])
        reviewed = self.request('claim-review', {
            'paper': first, 'node': claim['node'], 'source': result['id'],
            'additional': ['p1-b2'],
            'verdict': 'partially_supports', 'reported_fact': '10 to 8',
            'analysis': 'Single test split', 'dataset': 'Calibration toy',
        })
        self.assertEqual(reviewed['claim_matrix'][0]['review']['source'], result['id'])
        self.assertEqual(reviewed['claim_matrix'][0]['review']['sources'], [result['id'], 'p1-b2'])
        note = self.request('record', {**scope, 'kind': 'note', 'label': 'My note', 'value': 'Preserve me'})
        original_note = note['records'][0]
        settings = {'dataset': 'Calibration toy', 'split': 'validation', 'unit': '%',
                    'metric': 'error', 'protocol': 'Protocol A'}
        compare = {**scope, 'kind': 'comparison', 'label': 'Test error', 'mode': 'experiment', **settings}
        self.request('record', {**compare, 'paper': first, 'source': result['id'], 'value': '8'})
        self.request('membership', {**scope, 'paper': other})
        other_document = self.request(f'papers/{other}')
        other_result = next(s for s in other_document['sources'] if 'Error declined' in s['text'])
        second = self.request('record', {**compare, 'paper': other, 'source': other_result['id'],
                                         'value': '=7', 'split': 'test'})
        self.assertEqual(second['matrix'][0]['comparability'], 'different_conditions')
        with self.assertRaises(urllib.error.HTTPError) as error:
            self.request('record', {**compare, 'paper': first, 'source': 'missing', 'value': '7'})
        error.exception.close()
        self.request('upload', first_pdf)
        saved = self.request(f"workspaces/{workspace['id']}")
        self.assertEqual(saved['records'][0], original_note)
        self.assertEqual(saved['records'][1]['page'], 2)
        self.assertEqual(self.request(f"workspaces/{workspace['id']}/export/json")['id'], workspace['id'])
        self.assertIn(b"'=7", self.request(f"workspaces/{workspace['id']}/export/csv"))

    def test_rotated_annotations_are_stored_in_pdf_user_coordinates(self):
        plain = self.request('upload', sample_pdf())['id']
        rotated = self.request('upload', sample_pdf(rotation=90))['id']
        normal_document = self.request(f'papers/{plain}')
        rotated_document = self.request(f'papers/{rotated}')
        origin = normal_document['sources'][0]['pdf_bbox']
        rotation = next(source for source in rotated_document['sources']
                        if 'Introduction' in source['text'])['pdf_bbox']
        for expected, actual in zip(origin, rotation):
            self.assertAlmostEqual(expected, actual, places=2)

    def test_attach_latex_source_formula_and_keep_review(self):
        ident = self.request('upload', sample_pdf())['id']
        document = self.request(f'papers/{ident}')
        claim = document['claim_matrix'][0]
        self.request('claim-review', {
            'paper': ident, 'node': claim['node'], 'verdict': 'insufficient',
            'analysis': 'Need test-set evidence',
        })
        tex = br"\section{Loss}" + b"\n" + br"\begin{equation} E = x^2 \label{eq:loss} \end{equation}"
        headers = {'X-Paper-Title': 'loss.tex'}
        attached = self.request(f'papers/{ident}/latex', tex, headers=headers)
        equation = next(n for n in attached['nodes'] if n['kind'] == 'Equation')
        source = next(s for s in attached['sources'] if s['id'] == equation['sources'][0])
        self.assertEqual((source['file'], source['line'], source['latex']), ('loss.tex', 2, 'E = x^2'))
        duplicate = self.request(f'papers/{ident}/latex', tex, headers=headers)
        self.assertEqual(len(duplicate['source_files']), 1)
        self.assertEqual(duplicate['claim_matrix'][0]['review']['analysis'], 'Need test-set evidence')

    def test_compatible_upstream_roles_cache_and_citation_validation(self):
        received = []

        class Upstream(BaseHTTPRequestHandler):
            def do_POST(self):
                received.append((self.path, self.headers.get('Authorization'),
                                 json.loads(self.rfile.read(int(self.headers['Content-Length'])))))
                answer = '[p1-b1] is present. [p99-b99] is not.'
                if received[-1][2].get('response_format'):
                    answer = json.dumps({
                        'analysis': 'Study a calibration intervention.',
                        'facts': [
                            {'source': 'p1-b1', 'statement': 'The text asks a question.',
                             'quote': 'Does calibration reduce error?'},
                            {'source': 'p1-b1', 'statement': 'Invented', 'quote': '           '},
                        ],
                    })
                payload = json.dumps({'choices': [{'message': {'content': answer}}],
                                      'usage': {'total_tokens': 42}}).encode()
                self.send_response(200)
                self.send_header('Content-Length', str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

        upstream = HTTPServer(('127.0.0.1', 0), Upstream)
        thread = threading.Thread(target=upstream.serve_forever)
        thread.start()
        self.addCleanup(upstream.server_close)
        self.addCleanup(thread.join)
        self.addCleanup(upstream.shutdown)
        root = f'http://127.0.0.1:{upstream.server_port}/v1'
        self.request('config', {'base': root, 'key': 'test-adapter-secret', 'model': 'r',
                                'limit': 300, 'task': 'reasoning', 'token_parameter': 'max_completion_tokens'})
        ident = self.request('upload', sample_pdf())['id']
        self.assertNotIn('test-adapter-secret', json.dumps(self.request('model-profiles')))
        question = {'paper': ident, 'source': 'p1-b1', 'question': 'Why?', 'task': 'reasoning', 'consent': True}
        result = self.request('explain', question)
        self.assertEqual(result['citations'], ['p1-b1'])
        self.assertEqual(result['invalid_citations'], ['p99-b99'])
        self.assertEqual(result['usage']['total_tokens'], 42)
        self.assertTrue(self.request('explain', question)['cached'])
        self.assertEqual(len(received), 1)
        self.assertEqual(received[0][0:2], ('/v1/chat/completions', 'Bearer test-adapter-secret'))
        self.assertEqual(received[0][2]['max_completion_tokens'], 300)
        content = json.loads(received[0][2]['messages'][-1]['content'])
        self.assertEqual([s['id'] for s in content['excerpts']], ['p1-b1'])
        self.request('config', {'base': root, 'key': '', 'model': 'v', 'limit': 128, 'task': 'vision'})
        pixel = base64.b64encode(bytes.fromhex(
            '89504e470d0a1a0a0000000d4948445200000001000000010804000000b51c0c02'
            '0000000b4944415478da6364f80f00010501012718e3660000000049454e44ae426082')).decode()
        vision = {**question, 'task': 'vision', 'image': 'data:image/png;base64,' + pixel}
        with self.assertRaises(urllib.error.HTTPError) as error:
            self.request('explain', vision)
        error.exception.close()
        self.assertEqual(len(received), 1)
        self.request('explain', {**vision, 'page_consent': True})
        self.assertEqual(received[-1][2]['messages'][-1]['content'][-1]['type'], 'image_url')
        self.request('config', {'base': root, 'key': '', 'model': 'g', 'limit': 128,
                                'task': 'text', 'output_mode': 'grounded_json'})
        grounded = self.request('explain', {**question, 'task': 'text'})
        self.assertEqual(grounded['answer'], 'Study a calibration intervention.')
        self.assertEqual(grounded['grounded']['rejected'], 1)
        self.assertEqual(grounded['citations'], ['p1-b1'])
        self.assertEqual(received[-1][2]['response_format'], {'type': 'json_object'})

    def test_graph_drafts_require_exact_quotes_and_preserve_existing_edits(self):
        ident = self.request('upload', sample_pdf())['id']
        self.request('edit', {'paper': ident, 'node': 'p1-b1', 'label': 'My heading', 'kind': 'Overview'})
        self.request('config', {'base': 'https://example.test/v1', 'key': '', 'model': 'test', 'limit': 300})
        first = [{'source': 's1', 'quote': 'Does calibration reduce error?'}]
        second = [{'source': 's2', 'quote': 'Apply a fixed calibration constant.'}]
        proposed = {'nodes': [
            {'id': 'q', 'label': 'Calibration', 'kind': 'Research Problem', 'detail': 'Research question', 'evidence': first},
            {'id': 'method', 'label': 'Constant', 'kind': 'Mechanism', 'detail': 'Fixed correction', 'evidence': second},
            {'id': 'bogus', 'label': 'False claim', 'kind': 'Claim', 'detail': 'Unknown',
             'evidence': [{'source': 's2', 'quote': 'A fabricated finding.'}]},
        ], 'edges': [{'from': 'method', 'to': 'q', 'relation': 'addresses', 'evidence': second}]}
        body = {'mode': 'graph', 'task': 'text', 'paper': ident,
                'refs': [{'paper': ident, 'source': 'p1-b1'}, {'paper': ident, 'source': 'p1-b2'}]}
        with patch('suggestions.limited_completion', return_value=(json.dumps(proposed), None)) as model:
            with self.assertRaises(urllib.error.HTTPError) as error:
                self.request('draft', body)
            error.exception.close()
            model.assert_not_called()
            draft = self.request('draft', {**body, 'consent': True})
        self.assertEqual(draft['rejected'], 1)
        self.assertEqual([node['id'] for node in draft['nodes']], ['q', 'method'])
        self.assertFalse(any(node['origin'] == 'AI candidate' for node in self.request(f'papers/{ident}')['nodes']))
        self.assertEqual(self.request(f'drafts/graph/{ident}')[0]['id'], draft['id'])
        request = {'paper': ident, 'draft': draft['id']}
        self.request('draft-accept', {**request, 'selected': ['q']})
        updated = self.request('draft-accept', {**request, 'selected': ['method']})
        self.assertEqual(updated['nodes'][0]['label'], 'My heading')
        self.assertEqual(len([e for e in updated['edges'] if e['origin'] == 'AI candidate']), 1)
        node = next(item for item in updated['nodes'] if item['label'] == 'Constant')
        self.request('edit', {'paper': ident, 'node': node['id'], 'label': 'My method', 'kind': 'Mechanism'})
        updated = self.request('draft-accept', {**request, 'selected': ['method']})
        self.assertTrue(any(item['label'] == 'My method' for item in updated['nodes']))

    def test_zotero_import_and_pinned_code_links(self):
        pdf = sample_pdf()
        ident = self.request('upload', pdf)['id']
        self.request('edit', {'paper': ident, 'node': 'p1-b1', 'label': 'Edited problem', 'kind': 'Overview'})
        provenance = {'item': 'TEST0001', 'attachment': 'TEST0002', 'title': 'Original Title'}
        body = {'item': provenance['item'], 'attachment': provenance['attachment']}
        with patch.object(app, 'zotero_pdf', return_value=(pdf, provenance['title'], provenance)) as zotero:
            with self.assertRaises(urllib.error.HTTPError) as error:
                self.request('zotero-import', body)
            error.exception.close()
            zotero.assert_not_called()
            imported = self.request('zotero-import', {**body, 'consent': True})
        self.assertEqual(imported['id'], ident)
        stored = self.request(f'papers/{ident}')
        self.assertEqual(stored['nodes'][0]['label'], 'Edited problem')
        self.assertEqual(stored['zotero'], [provenance])
        body = {'paper': ident, 'node': 'p1-b1', 'label': 'Original implementation'}
        with self.assertRaises(urllib.error.HTTPError) as error:
            self.request('code-link', {**body, 'url': 'https://github.com/team/project/blob/main/model.py#L17'})
        error.exception.close()
        permalink = f'https://github.com/team/project/blob/{"a" * 40}/model.py#L17'
        document = self.request('code-link', {**body, 'url': permalink})
        self.assertEqual(document['code_links'][0]['node'], 'p1-b1')
        self.assertEqual(document['code_links'][0]['url'], permalink)

    def test_table_coordinates_and_refresh_preserve_legacy_anchors(self):
        ident = self.request('upload', sample_pdf(table=True))['id']
        initial = self.request(f'papers/{ident}')
        table = next(source for source in initial['sources'] if source.get('type') == 'table')
        value = next(cell for row in table['rows'] for cell in row if cell['text'] == '8.0')
        self.assertTrue(value['pdf_bbox'][0] <= 259 <= value['pdf_bbox'][2])
        self.assertEqual(table['page'], 2)
        located = self.request('table-lookup', {'paper': ident, 'source': table['id'],
                                                'row_label': 'Validation', 'column_label': 'Ours'})
        self.assertEqual((located['row'], located['column'], located['text']), (1, 2, '8.0'))
        with self.assertRaises(urllib.error.HTTPError) as error:
            self.request('table-lookup', {'paper': ident, 'source': table['id'],
                                          'row_label': 'Unknown', 'column_label': 'Ours'})
        error.exception.close()
        self.request('config', {'base': 'https://example.test/v1', 'key': '', 'model': 'test', 'limit': 128})
        with patch.object(app, 'explain', return_value={'answer': '8.0'}) as adapter:
            self.request('explain', {'paper': ident, 'source': table['id'], 'question': 'Which value?',
                                     'cell': {'row': 1, 'column': 2}, 'consent': True})
            sent = adapter.call_args.kwargs['sources'][0]
            self.assertEqual(sent['text'], '8.0')
            self.assertNotIn('rows', sent)
        self.request('edit', {'paper': ident, 'node': 'p1-b1', 'label': 'Old edited heading', 'kind': 'Overview'})
        with app.connect() as db:
            old = json.loads(db.execute('SELECT doc FROM papers WHERE id=?', (ident,)).fetchone()[0])
            old.pop('parser_version')
            old['sources'] = [s for s in old['sources'] if s['id'] != table['id']]
            for node in old['nodes']:
                node['sources'] = [s for s in node['sources'] if s != table['id']]
            db.execute('UPDATE papers SET doc=? WHERE id=?', (json.dumps(old), ident))
        refreshed = self.request('reprocess', {'paper': ident})
        updated = self.request(f'papers/{ident}')
        self.assertEqual(refreshed['new_sources'], 1)
        self.assertEqual(updated['nodes'][0]['label'], 'Old edited heading')
        self.assertIn(table['id'], next(n for n in updated['nodes'] if n['kind'] == 'Table')['sources'])
        self.assertTrue(self.request('reprocess', {'paper': ident})['up_to_date'])

    def test_workspace_draft_rejects_single_paper_comparisons(self):
        first = self.request('upload', sample_pdf())['id']
        second = self.request('upload', sample_pdf('Error declined from 10 to 7.'))['id']
        workspace = self.request('workspaces', {'name': 'Two methods'})['id']
        for ident in (first, second):
            self.request('membership', {'workspace': workspace, 'paper': ident})
        self.request('config', {'base': 'https://example.test/v1', 'key': '', 'model': 'test', 'limit': 300})
        refs = [{'paper': first, 'source': 'p2-b3'}, {'paper': second, 'source': 'p2-b3'}]
        valid = [{'source': 's1', 'quote': 'Error declined from 10 to 8.'},
                 {'source': 's2', 'quote': 'Error declined from 10 to 7.'}]
        candidates = [
            {'kind': 'comparison', 'label': 'Observed errors', 'detail': 'Two reported measurements',
             'evidence': valid},
            {'kind': 'comparison', 'label': 'Incomplete', 'detail': 'Only one paper was cited',
             'evidence': valid[:1]},
            {'kind': 'comparison', 'label': 'Misassigned', 'detail': 'Wrong citation',
             'evidence': [valid[0], {'source': 's2', 'quote': 'Error declined from 10 to 8.'}]},
        ]
        body = {'workspace': workspace, 'mode': 'workspace', 'task': 'text', 'refs': refs, 'consent': True}
        with patch('suggestions.limited_completion', return_value=(json.dumps({'items': candidates}), None)):
            result = self.request('draft', body)
        self.assertEqual(result['rejected'], 2)
        self.assertEqual([item['label'] for item in result['items']], ['Observed errors'])
        self.assertEqual([item['paper'] for item in result['items'][0]['evidence']], [first, second])
        records = self.request(f'workspaces/{workspace}')['records']
        self.assertEqual(records, [])

    def test_reject_cross_origin_style_write_and_non_pdf(self):
        with self.assertRaises(urllib.error.HTTPError) as error:
            self.request('upload', sample_pdf(), header=False)
        self.assertEqual(error.exception.code, 403)
        error.exception.close()
        with self.assertRaises(urllib.error.HTTPError) as error:
            self.request('upload', b'not a pdf')
        self.assertEqual(error.exception.code, 400)
        error.exception.close()


if __name__ == '__main__':
    unittest.main()
