import ctypes
import json
import os
from pathlib import Path
import sys
import wave

from .bangla import (
    BANGLA_VOICE_ID,
    BANGLA_VOICE_LABEL,
    BanglaVitsVoice,
    bangla_vits_available,
    bangla_vits_paths,
)
from .runtime import ROOT, model_dir
MODEL_DIR = ROOT / 'voices/kokoro'
PIPER_VOICE = ROOT / 'voices/en_US-lessac-medium.onnx'
DEFAULT_VOICE = 'kokoro:af_heart'
KOKORO_VOICES = ('kokoro:af_heart', 'kokoro:am_michael', 'kokoro:bf_emma', 'kokoro:bm_george')
BUILTIN_VOICES = {
    DEFAULT_VOICE: 'Heart · US English',
    'kokoro:am_michael': 'Michael · US English',
    'kokoro:bf_emma': 'Emma · British English',
    'kokoro:bm_george': 'George · British English',
}
if bangla_vits_available():
    BUILTIN_VOICES[BANGLA_VOICE_ID] = BANGLA_VOICE_LABEL
if PIPER_VOICE.is_file() and PIPER_VOICE.with_suffix('.onnx.json').is_file():
    BUILTIN_VOICES[str(PIPER_VOICE)] = 'Lessac · US English'

GPU_PROVIDERS = (
    'CUDAExecutionProvider',
    'ROCMExecutionProvider',
    'DmlExecutionProvider',
    'CoreMLExecutionProvider',
)
_PROVIDER_LABELS = {
    'CUDAExecutionProvider': 'GPU (CUDA)',
    'ROCMExecutionProvider': 'GPU (ROCm)',
    'DmlExecutionProvider': 'GPU (DirectML)',
    'CoreMLExecutionProvider': 'GPU (CoreML)',
    'CPUExecutionProvider': 'CPU',
}
_DLLS_PRELOADED = False


def provider_label(provider_name):
    """Human-readable label for an ONNX Runtime execution provider."""
    return _PROVIDER_LABELS.get(provider_name, provider_name or 'CPU')


def _has_cuda_device():
    """Fast, zero-VRAM check for a working NVIDIA CUDA driver and at least one GPU."""
    lib_names = ('nvcuda.dll',) if sys.platform == 'win32' else ('libcuda.so.1', 'libcuda.so')
    for lib_name in lib_names:
        try:
            lib = ctypes.CDLL(lib_name)
            if lib.cuInit(0) != 0:
                return False
            count = ctypes.c_int(0)
            if lib.cuDeviceGetCount(ctypes.byref(count)) != 0:
                return False
            return count.value > 0
        except OSError:
            continue
        except Exception:
            return False
    return False


def _preload_cuda_runtime(ort):
    """Load pip-bundled CUDA/cuDNN shared libraries once if onnxruntime exposes preload_dlls."""
    global _DLLS_PRELOADED
    if _DLLS_PRELOADED:
        return
    _DLLS_PRELOADED = True
    preload = getattr(ort, 'preload_dlls', None)
    if callable(preload):
        try:
            preload()
        except Exception:
            pass


def preferred_providers(ort=None, low_ram=False, force_cpu=False):
    """Build the ordered ONNX Runtime provider list: best available GPU first, then CPU fallback."""
    if force_cpu or os.environ.get('FOLIO_FORCE_CPU') == '1':
        return ['CPUExecutionProvider']
    if ort is None:
        import onnxruntime as ort
    available = set(ort.get_available_providers())
    providers = []
    if 'CUDAExecutionProvider' in available and _has_cuda_device():
        _preload_cuda_runtime(ort)
        providers.append((
            'CUDAExecutionProvider',
            {
                'arena_extend_strategy': 'kSameAsRequested',
                'cudnn_conv_algo_search': 'HEURISTIC',
            },
        ))
    for prov in ('ROCMExecutionProvider', 'DmlExecutionProvider', 'CoreMLExecutionProvider'):
        if prov in available:
            providers.append(prov)
    providers.append('CPUExecutionProvider')
    return providers


def detect_compute_device():
    """Return (provider_name, human_label) reflecting whether GPU acceleration is ready."""
    if os.environ.get('FOLIO_FORCE_CPU') == '1':
        return 'CPUExecutionProvider', 'CPU (forced)'
    try:
        import onnxruntime as ort
        provs = preferred_providers(ort)
        first = provs[0][0] if isinstance(provs[0], tuple) else provs[0]
        return first, provider_label(first)
    except Exception:
        return 'CPUExecutionProvider', 'CPU'


def create_onnx_session(model_path, sess_options, low_ram=False, force_cpu=False):
    """Create an ONNX Runtime InferenceSession using GPU when available, else CPU."""
    import onnxruntime as ort
    providers = preferred_providers(ort, low_ram=low_ram, force_cpu=force_cpu)
    try:
        return ort.InferenceSession(str(model_path), sess_options=sess_options, providers=providers)
    except Exception:
        if providers == ['CPUExecutionProvider']:
            raise
        return ort.InferenceSession(str(model_path), sess_options=sess_options, providers=['CPUExecutionProvider'])


def piper_config(path):
    """The JSON beside a Piper voice model, always UTF-8: its keys include IPA characters."""
    return json.loads(Path(str(path) + '.json').read_text(encoding='utf-8'))


class Narrator:
    def __init__(self, path=DEFAULT_VOICE, low_ram=False, force_cpu=False):
        import onnxruntime as ort
        ort.disable_telemetry_events()
        opts = ort.SessionOptions()
        opts.log_severity_level = 3
        opts.intra_op_num_threads = 2 if low_ram else min(4, max(1, os.cpu_count() or 2))
        opts.inter_op_num_threads = 1
        opts.enable_mem_pattern = True
        opts.enable_cpu_mem_arena = not low_ram
        try:
            opts.add_session_config_entry('session.intra_op.allow_spinning', '0')
        except Exception:
            pass

        self.low_ram = low_ram
        self.voice_id = str(path)
        self.is_kokoro = self.voice_id.startswith('kokoro:')
        self.is_bangla = (self.voice_id == BANGLA_VOICE_ID)
        if self.is_kokoro:
            from kokoro_onnx import Kokoro
            from kokoro_onnx.config import SAMPLE_RATE
            models = model_dir()
            session = create_onnx_session(models / 'kokoro-v1.0.onnx', opts, low_ram=low_ram, force_cpu=force_cpu)
            self.voice = Kokoro.from_session(session, str(models / 'voices-v1.0.bin'))
            self.rate = SAMPLE_RATE
            self.switch_kokoro(self.voice_id)
        elif self.is_bangla:
            onnx_path, meta_path = bangla_vits_paths()
            if not (onnx_path.is_file() and meta_path.is_file()):
                raise FileNotFoundError(
                    'Bangladeshi VITS ONNX model not found. Run scripts/export_bangla_vits_onnx.py first.')
            session = create_onnx_session(onnx_path, opts, low_ram=low_ram, force_cpu=force_cpu)
            self.voice = BanglaVitsVoice(session, meta_path)
            self.rate = self.voice.sample_rate
        else:
            from piper import PiperVoice
            from piper.config import PiperConfig
            config = PiperConfig.from_dict(piper_config(path))
            if config.phoneme_type.value not in ('espeak', 'text'):
                raise ValueError('Choose a Piper voice with the bundled eSpeak or text phonemizer.')
            session = create_onnx_session(path, opts, low_ram=low_ram, force_cpu=force_cpu)
            self.voice = PiperVoice(config=config, session=session)
            self.rate = config.sample_rate
        active = session.get_providers()
        self.provider = active[0] if active else 'CPUExecutionProvider'
        self.device_label = provider_label(self.provider)

    def switch_kokoro(self, voice_id):
        """Switch between built-in Kokoro speakers without reloading the ONNX session."""
        if not self.is_kokoro or not str(voice_id).startswith('kokoro:'):
            return False
        self.voice_id = str(voice_id)
        self.speaker = self.voice_id.removeprefix('kokoro:')
        self.style = self.voice.get_voice_style(self.speaker)
        self.lang = 'en-gb' if self.speaker.startswith('b') else 'en-us'
        return True

    def samples(self, text, speed=1.0):
        if self.voice_id.startswith('kokoro:'):
            import numpy as np
            audio, _ = self.voice.create(text, voice=self.style, lang=self.lang, speed=speed)
            yield np.rint(np.clip(audio, -1.0, 1.0) * 32767).astype('<i2').tobytes()
            # Kokoro trims passage edges. Leave a brief breath between passages
            # when the player or the encoder joins them back together.
            yield bytes(2 * round(.16 * self.rate / speed))
        elif self.is_bangla:
            yield from self.voice.synthesize_pcm(text, speed=speed)
        else:
            from piper import SynthesisConfig
            config = SynthesisConfig(length_scale=self.voice.config.length_scale / speed)
            # Bound Piper inference on unusually long sentences while keeping
            # their audio and highlight in the same playback passage.
            while text:
                end = min(len(text), 480)
                if end < len(text):
                    space = text.rfind(' ', 1, end + 1)
                    if space > 0:
                        end = space
                for chunk in self.voice.synthesize(text[:end], syn_config=config):
                    yield chunk.audio_int16_bytes
                text = text[end:].lstrip()

    def write(self, text, path, speed=1.0):
        with wave.open(str(path), 'wb') as audio:
            audio.setparams((1, 2, self.rate, 0, 'NONE', ''))
            for data in self.samples(text, speed):
                audio.writeframesraw(data)
            return audio.getnframes()
