import json
import os
from pathlib import Path
import wave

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
if PIPER_VOICE.is_file() and PIPER_VOICE.with_suffix('.onnx.json').is_file():
    BUILTIN_VOICES[str(PIPER_VOICE)] = 'Lessac · US English'


def piper_config(path):
    """The JSON beside a Piper voice model, always UTF-8: its keys include IPA characters."""
    return json.loads(Path(str(path) + '.json').read_text(encoding='utf-8'))


class Narrator:
    def __init__(self, path=DEFAULT_VOICE, low_ram=False):
        import onnxruntime as ort
        ort.disable_telemetry_events()
        opts = ort.SessionOptions()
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
        if self.is_kokoro:
            from kokoro_onnx import Kokoro
            from kokoro_onnx.config import SAMPLE_RATE
            models = model_dir()
            session = ort.InferenceSession(str(models / 'kokoro-v1.0.onnx'),
                                           sess_options=opts, providers=['CPUExecutionProvider'])
            self.voice = Kokoro.from_session(session, str(models / 'voices-v1.0.bin'))
            self.rate = SAMPLE_RATE
            self.switch_kokoro(self.voice_id)
        else:
            from piper import PiperVoice
            from piper.config import PiperConfig
            config = PiperConfig.from_dict(piper_config(path))
            if config.phoneme_type.value not in ('espeak', 'text'):
                raise ValueError('Choose a Piper voice with the bundled eSpeak or text phonemizer.')
            self.voice = PiperVoice(config=config, session=ort.InferenceSession(
                str(path), sess_options=opts, providers=['CPUExecutionProvider']))
            self.rate = config.sample_rate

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
