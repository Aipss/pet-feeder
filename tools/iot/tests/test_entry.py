import io
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch
from backend import check, cloud


class Entry(unittest.TestCase):
    def test_one_prompt_one_check(self):
        rows = [dict(identifier='bowl_weight_g', time='1700000000000', value='18.455'),
                dict(identifier='not_public', time='1700000000000', value='private')]
        with patch.object(check,'prompt') as prompt, patch.object(check,'query',return_value=rows) as query, \
                patch('backend.server.main') as serve, redirect_stdout(io.StringIO()) as out:
            check.main(['--prompt','--serve'])
        prompt.assert_called_once_with()
        query.assert_called_once_with()
        serve.assert_called_once_with(['--mode','LIVE','--host','127.0.0.1','--port','8765','--db',':memory:'])
        self.assertIn('bowl_weight_g',out.getvalue())
        self.assertIn('stale= True',out.getvalue())
        self.assertNotIn('18.455',out.getvalue())
        self.assertNotIn('not_public',out.getvalue())

    def test_no_server_after_failure(self):
        with patch.object(check,'query',side_effect=cloud.CloudError('EXPIRED')) as query, \
                patch('backend.server.main') as serve:
            with self.assertRaisesRegex(SystemExit,'EXPIRED'):
                check.main(['--serve'])
        query.assert_called_once_with()
        serve.assert_not_called()
