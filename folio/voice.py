import json
from pathlib import Path
import wave

from .runtime import ROOT, model_dir
MODEL_DIR = ROOT / 'voices/kokoro'
PIPER_VOICE = ROOT / 'voices/en_US-lessac-medium.onnx'
DEFAULT_VOICE = 'kokoro:af_heart'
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
    def __init__(self, path=DEFAULT_VOICE):
        import onnxruntime as ort
        ort.disable_telemetry_events()
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = 4
        opts.inter_op_num_threads = 1

        self.voice_id = str(path)
        if self.voice_id.startswith('kokoro:'):
            from kokoro_onnx import Kokoro
            from kokoro_onnx.config import SAMPLE_RATE
            self.speaker = self.voice_id.removeprefix('kokoro:')
            models = model_dir()
            session = ort.InferenceSession(str(models / 'kokoro-v1.0.onnx'),
                                           sess_options=opts, providers=['CPUExecutionProvider'])
            self.voice = Kokoro.from_session(session, str(models / 'voices-v1.0.bin'))
            self.style = self.voice.get_voice_style(self.speaker)
            self.lang = 'en-gb' if self.speaker.startswith('b') else 'en-us'
            self.rate = SAMPLE_RATE
        else:
            from piper import PiperVoice
            from piper.config import PiperConfig
            config = PiperConfig.from_dict(piper_config(path))
            if config.phoneme_type.value not in ('espeak', 'text'):
                raise ValueError('Choose a Piper voice with the bundled eSpeak or text phonemizer.')
            self.voice = PiperVoice(config=config, session=ort.InferenceSession(
                str(path), sess_options=opts, providers=['CPUExecutionProvider']))
            self.rate = config.sample_rate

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
