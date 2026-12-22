"""Makes WAV files (48 kHz, mono) from text; app/speech.py starts it as a process of its own, so that the memory of the
models is free again after the sentence.

  voice.py hd FOLDER LANG     Supertonic 3 (int8): reads a JSON list of [text, target] from stdin, one file after another
  voice.py piper MODEL.onnx   Piper: the same input
  voice.py bench FOLDER       prints the seconds of work per second of speech on this device
"""
import json
import os
import re
import sys
import time
import unicodedata
import wave
from pathlib import Path

import numpy as np

RATE = 48000


def resample(x, rate):
    """Through the spectrum. Linear interpolation leaves mirrored high tones in the sound, heard as a metallic voice."""
    pad = rate // 10                      # silence around, so that the ends do not run into each other
    x = np.concatenate([np.zeros(pad), x, np.zeros(pad)])
    n = int(round(len(x) * RATE / rate))
    spectrum = np.fft.rfft(x)
    out = np.zeros(n // 2 + 1, dtype=complex)
    k = min(len(out), len(spectrum))
    out[:k] = spectrum[:k]
    return np.fft.irfft(out, n) * (n / len(x))


def save(x, rate, target):
    x = resample(np.asarray(x, dtype=np.float64), rate)
    x *= .95 / max(1e-4, float(np.abs(x).max()))
    tmp = Path(f'{target}.part')
    with wave.open(str(tmp), 'wb') as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(RATE)
        f.writeframes((x * 32767).astype('<i2').tobytes())
    tmp.replace(target)


class HD:
    """Supertonic 3: text -> length, text -> a latent refined from noise in a few steps -> sound."""
    STEPS, CHUNK, DIM = 5, 512 * 6, 24 * 6      # samples per latent frame, its size (from tts.json of the model)

    def __init__(self, folder):
        import onnxruntime as ort
        folder, options = Path(folder), ort.SessionOptions()
        options.intra_op_num_threads = max(1, min(4, (os.cpu_count() or 2) - 1))   # a core stays for the page on the screen
        options.inter_op_num_threads = 1
        load = lambda name: ort.InferenceSession(str(folder / name), options, providers=['CPUExecutionProvider'])
        self.length, self.text = load('duration_predictor.int8.onnx'), load('text_encoder.int8.onnx')
        self.step, self.sound = load('vector_estimator.int8.onnx'), load('vocoder.int8.onnx')
        self.index = json.loads((folder / 'unicode_indexer.json').read_text())
        style = json.loads((folder / 'M4.json').read_text())
        self.style = {k: np.array(style[k]['data'], dtype=np.float32).reshape(style[k]['dims']) for k in ('style_ttl', 'style_dp')}

    def __call__(self, text, lang):
        text = unicodedata.normalize('NFKD', text)
        text = re.sub(r'[\u2010-\u2015]', '-', re.sub(r'[„“”«»]', '"', text)).replace('’', "'").replace('/', ' ')
        ids = [self.index[ord(ch)] for ch in f'<{lang}>{text}</{lang}>' if ord(ch) < len(self.index)]
        ids = np.array([[i for i in ids if i >= 0]], dtype=np.int64)
        mask = np.ones((1, 1, ids.shape[1]), dtype=np.float32)
        seconds = self.length.run(None, {'text_ids': ids, 'style_dp': self.style['style_dp'], 'text_mask': mask})[0]
        ttl = self.style['style_ttl']
        emb = self.text.run(None, {'text_ids': ids, 'style_ttl': ttl, 'text_mask': mask})[0]
        samples = int(float(np.ravel(seconds)[0]) * 44100)
        frames = max(1, (samples + self.CHUNK - 1) // self.CHUNK)
        x = np.random.default_rng(1).standard_normal((1, self.DIM, frames)).astype(np.float32)
        full = np.ones((1, 1, frames), dtype=np.float32)
        for i in range(self.STEPS):
            x = self.step.run(None, {'noisy_latent': x, 'text_emb': emb, 'style_ttl': ttl, 'text_mask': mask, 'latent_mask': full,
                                     'current_step': np.array([i], dtype=np.float32), 'total_step': np.array([self.STEPS], dtype=np.float32)})[0]
        return np.ravel(self.sound.run(None, {'latent': x})[0])[:samples], 44100


def piper(model):
    from piper import PiperVoice, SynthesisConfig
    voice, config = PiperVoice.load(model), SynthesisConfig(length_scale=1.08)    # a little slower: easier to follow in a hall

    def make(text):
        parts, rate = [], 22050
        for chunk in voice.synthesize(text, config):
            rate = chunk.sample_rate
            parts += [np.asarray(chunk.audio_float_array), np.zeros(rate // 5)]
        return np.concatenate(parts), rate
    return make


def main():
    what, model = sys.argv[1:3]
    if what == 'bench':
        make = HD(model)
        started = time.time()
        x, rate = make('Dobrý den, tohle je zkouška hlasu na tomto zařízení.', 'cs')
        print(f'{(time.time() - started) / (len(x) / rate):.2f}')
        return
    jobs = json.load(sys.stdin)
    if what == 'hd':
        hd = HD(model)
        make = lambda text: hd(text, sys.argv[3])
    else:
        make = piper(model)
    for text, target in jobs:
        save(*make(text), target)


if __name__ == '__main__':
    main()
