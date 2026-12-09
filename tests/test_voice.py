import json
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from folio.voice import (
    create_onnx_session,
    detect_compute_device,
    piper_config,
    preferred_providers,
)


class VoiceTests(unittest.TestCase):
    def test_piper_configuration_keeps_its_utf8_phonemes(self):
        # IPA keys must survive whatever encoding the system uses by default.
        ids = {'ŋ': [1], 'ʌ': [2], 'a': [3]}
        with tempfile.TemporaryDirectory() as tmp:
            model = Path(tmp)/'voice.onnx'
            Path(str(model)+'.json').write_text(
                json.dumps({'phoneme_id_map': ids}, ensure_ascii=False), encoding='utf-8')
            self.assertEqual(piper_config(model)['phoneme_id_map'], ids)

    def test_preferred_providers_uses_cuda_when_gpu_present_and_skips_when_absent(self):
        fake_ort = SimpleNamespace(
            get_available_providers=lambda: ['CUDAExecutionProvider', 'CPUExecutionProvider'],
            preload_dlls=lambda: None,
        )
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop('FOLIO_FORCE_CPU', None)
            with patch('folio.voice._has_cuda_device', return_value=True):
                provs = preferred_providers(fake_ort)
                self.assertEqual(provs[0][0], 'CUDAExecutionProvider')
                self.assertEqual(provs[-1], 'CPUExecutionProvider')
            with patch('folio.voice._has_cuda_device', return_value=False):
                provs = preferred_providers(fake_ort)
                self.assertEqual(provs, ['CPUExecutionProvider'])

    def test_preferred_providers_supports_directml_rocm_and_force_cpu(self):
        dml_ort = SimpleNamespace(get_available_providers=lambda: ['DmlExecutionProvider', 'CPUExecutionProvider'])
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop('FOLIO_FORCE_CPU', None)
            self.assertEqual(preferred_providers(dml_ort), ['DmlExecutionProvider', 'CPUExecutionProvider'])
            self.assertEqual(preferred_providers(dml_ort, force_cpu=True), ['CPUExecutionProvider'])
        with patch.dict(os.environ, {'FOLIO_FORCE_CPU': '1'}):
            self.assertEqual(preferred_providers(dml_ort), ['CPUExecutionProvider'])
            self.assertEqual(detect_compute_device(), ('CPUExecutionProvider', 'CPU (forced)'))

    def test_create_onnx_session_falls_back_to_cpu_if_gpu_init_fails(self):
        calls = []

        def fake_session(path, sess_options=None, providers=None):
            calls.append(providers)
            if providers != ['CPUExecutionProvider']:
                raise RuntimeError('CUDA driver failure')
            return SimpleNamespace(get_providers=lambda: ['CPUExecutionProvider'])

        with patch('folio.voice.preferred_providers', return_value=[('CUDAExecutionProvider', {}), 'CPUExecutionProvider']), \
             patch('onnxruntime.InferenceSession', side_effect=fake_session):
            sess = create_onnx_session('dummy.onnx', None)
        self.assertEqual(sess.get_providers(), ['CPUExecutionProvider'])
        self.assertEqual(len(calls), 2)
        self.assertEqual(calls[1], ['CPUExecutionProvider'])


if __name__ == '__main__':
    unittest.main()
