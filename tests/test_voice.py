import json
from pathlib import Path
import tempfile
import unittest

from folio.voice import piper_config


class VoiceTests(unittest.TestCase):
    def test_piper_configuration_keeps_its_utf8_phonemes(self):
        # IPA keys must survive whatever encoding the system uses by default.
        ids = {'ŋ': [1], 'ʌ': [2], 'a': [3]}
        with tempfile.TemporaryDirectory() as tmp:
            model = Path(tmp)/'voice.onnx'
            Path(str(model)+'.json').write_text(
                json.dumps({'phoneme_id_map': ids}, ensure_ascii=False), encoding='utf-8')
            self.assertEqual(piper_config(model)['phoneme_id_map'], ids)


if __name__ == '__main__':
    unittest.main()
