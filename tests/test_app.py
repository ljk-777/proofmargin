import json
import tempfile
import threading
import unittest
import urllib.request
from http.server import HTTPServer
from pathlib import Path
from unittest.mock import patch

import app


def sample_pdf():
    """Original two-page synthetic paper with a known citation on page two."""
    texts = [
        'BT /F1 16 Tf 50 730 Td (1 Introduction) Tj 0 -20 Td (Does calibration reduce error?) Tj ET '
        'BT /F1 16 Tf 50 620 Td (2 Methods) Tj 0 -20 Td (Apply a fixed calibration constant.) Tj ET',
        'BT /F1 16 Tf 50 730 Td (3 Results) Tj 0 -20 Td (Error declined from 10 to 8.) Tj ET '
        'BT /F1 16 Tf 50 620 Td (4 Conclusion) Tj 0 -20 Td (The calibration reduced measured error.) Tj ET',
    ]
    objects = [
        '<< /Type /Catalog /Pages 2 0 R >>',
        '<< /Type /Pages /Kids [3 0 R 4 0 R] /Count 2 >>',
        *[f'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] '
          f'/Resources << /Font << /F1 5 0 R >> >> /Contents {i} 0 R >>' for i in (6, 7)],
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

    def request(self, path, payload=None, header=True):
        if isinstance(payload, dict):
            payload = json.dumps(payload).encode()
        req = urllib.request.Request(f'http://127.0.0.1:{self.server.server_port}/api/{path}', payload,
                                     {'X-ProofMargin': '1'} if header else {})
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
            self.assertEqual(adapter.call_args.kwargs['sources'], [source])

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
