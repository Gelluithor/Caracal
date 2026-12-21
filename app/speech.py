"""Notifications read aloud. Two voices, both on the device itself (no text ever leaves it):

  basic    eSpeak NG, part of the image: at once, on any board, sounds like a robot
  natural  Piper (a neural voice), downloaded once per language (about 60 MB) to DATA/voices

The natural voice runs in a process of its own, so its memory is free again after the sentence; without its files, or
when it fails, the basic one speaks. The result is a WAV file, kept for the next time the same text is read.
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

LANGS = {'cs': 'Čeština', 'sk': 'Slovenčina', 'en': 'English', 'de': 'Deutsch', 'pl': 'Polski'}
VOICE_URL = 'https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/'
VOICES = {'cs': 'cs/cs_CZ/jirka/medium/cs_CZ-jirka-medium', 'sk': 'sk/sk_SK/lili/medium/sk_SK-lili-medium',
          'en': 'en/en_GB/alba/medium/en_GB-alba-medium', 'de': 'de/de_DE/thorsten/medium/de_DE-thorsten-medium',
          'pl': 'pl/pl_PL/gosia/medium/pl_PL-gosia-medium'}
# SHA-256 of the models: a file that differs is not used
SUMS = {'cs': 'cbd5c900acacc8e8cbecd64347abb8de39c00a9d3104bed06fee92e4f319efc8',
        'sk': 'd8e21603e0165252849efe0bcb3fbffd1b3193c36bd1f556e1106911e8015526',
        'en': '401369c4a81d09fdd86c32c5c864440811dbdcc66466cde2d64f7133a66ad03b',
        'de': '7e64762d8e5118bb578f2eea6207e1a35a8e0c30595010b666f983fc87bb7819',
        'pl': '38f66464240ed74f186e6b7dc13c6e3b22e023426299f25c2b3cc9dfa9373fbc'}
TEXT_MAX, CACHE_MAX, TIMEOUT = 400, 40, 60
_lock, _download = threading.Lock(), {}


def clean(text):
    """What a person would read: no addresses, emoji and markup; long runs of digits and letters (ids) are skipped."""
    text = re.sub(r'https?://\S+|www\.\S+', ' ', str(text or ''))
    text = re.sub(r'\b(?=\w*\d)(?=\w*[a-f])[0-9a-f-]{16,}\b', ' ', text)
    text = re.sub(r'[*_`#|<>{}\[\]\\~^=]+', ' ', text)
    text = re.sub('[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0F\u200d]', ' ', text)
    text = re.sub(r'[\r\n]+', '. ', text)
    text = re.sub(r'\s+', ' ', re.sub(r'\s*\.(\s*\.)+', '.', text)).strip()
    if len(text) > TEXT_MAX:
        text = text[:TEXT_MAX].rsplit(' ', 1)[0]
    return text


def sentence(title, message):
    title, message = clean(title), clean(message)
    if title and message and title.lower() not in message.lower():
        return f"{title}{'' if title[-1] in '.!?:' else '.'} {message}"
    return message or title


def _files(data, lang):
    base = Path(data) / 'voices' / VOICES[lang].rsplit('/', 1)[1]
    return Path(f'{base}.onnx'), Path(f'{base}.onnx.json')


def installed(data, lang):
    return lang in VOICES and all(f.is_file() for f in _files(data, lang))


def status(data):
    with _lock:
        jobs = {k: dict(v) for k, v in _download.items()}
    return {'basic': bool(shutil.which('espeak-ng')), 'natural': _piper(), 'languages': [
        {'lang': k, 'name': v, 'installed': installed(data, k), **{x: jobs.get(k, {}).get(x) for x in ('state', 'done', 'total', 'error')}}
        for k, v in LANGS.items()]}


def _piper():
    import importlib.util
    return importlib.util.find_spec('piper') is not None


def download(data, lang):
    """Starts the download of a natural voice in the background; its progress is in status()."""
    if lang not in VOICES:
        raise ValueError('lang')
    with _lock:
        if _download.get(lang, {}).get('state') == 'running':
            return
        _download[lang] = {'state': 'running', 'done': 0, 'total': 0, 'error': ''}

    def work():
        try:
            for target, suffix in zip(reversed(_files(data, lang)), ('.onnx.json', '.onnx')):
                target.parent.mkdir(parents=True, exist_ok=True)
                tmp, h = target.with_name(target.name + '.part'), hashlib.sha256()
                request = urllib.request.Request(VOICE_URL + VOICES[lang] + suffix, headers={'User-Agent': 'CARACAL'})
                with urllib.request.urlopen(request, timeout=30) as r, tmp.open('wb') as f:
                    if suffix == '.onnx':
                        _download[lang]['total'] = int(r.headers.get('Content-Length') or 0)
                    while chunk := r.read(262144):
                        f.write(chunk)
                        h.update(chunk)
                        if suffix == '.onnx':
                            _download[lang]['done'] += len(chunk)
                if suffix == '.onnx' and h.hexdigest() != SUMS[lang]:
                    tmp.unlink()
                    raise RuntimeError('checksum')
                tmp.replace(target)
            _download[lang].update(state='done')
        except Exception as e:  # noqa: BLE001 - shown in the administration
            _download[lang].update(state='error', error=str(e)[:200])
    threading.Thread(target=work, daemon=True, name='voice').start()


def remove(data, lang):
    if lang in VOICES:
        for f in _files(data, lang):
            f.unlink(missing_ok=True)
        with _lock:
            _download.pop(lang, None)


def wav(data, text, lang, voice):
    """The path of a WAV file with the text read aloud, or None."""
    lang = lang if lang in LANGS else 'en'
    natural = voice == 'natural' and _piper() and installed(data, lang)
    folder = Path(data) / 'speech'
    folder.mkdir(exist_ok=True)
    out = folder / (hashlib.sha256(json.dumps([text, lang, natural]).encode()).hexdigest()[:32] + '.wav')
    if out.is_file() and out.stat().st_size > 44:
        os.utime(out)
        return out
    tmp, started = out.with_suffix('.part'), time.time()
    commands = [['espeak-ng', '-v', lang, '-s', '150', '-w', str(tmp), '--stdin']]
    if natural:
        commands.insert(0, [sys.executable, '-m', 'piper', '-m', str(_files(data, lang)[0]), '-f', str(tmp)])
    for cmd in commands:
        try:
            r = subprocess.run(cmd, input=text.encode(), capture_output=True, timeout=TIMEOUT)
            if r.returncode == 0 and tmp.is_file() and tmp.stat().st_size > 44:
                tmp.replace(out)
                print('speech:', 'natural' if '-m' in cmd else 'basic', lang, f'{time.time() - started:.1f} s', flush=True)
                for old in sorted(folder.glob('*.wav'), key=lambda p: p.stat().st_mtime)[:-CACHE_MAX]:
                    old.unlink(missing_ok=True)
                return out
            print('speech:', cmd[0], (r.stderr or b'').decode(errors='replace')[-300:], flush=True)
        except (OSError, subprocess.SubprocessError) as e:
            print('speech:', cmd[0], str(e)[:200], flush=True)
    tmp.unlink(missing_ok=True)
    return None
