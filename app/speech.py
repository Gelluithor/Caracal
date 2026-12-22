"""Notifications read aloud, on the device itself (no text ever leaves it). Settings know two voices:

  basic    eSpeak NG, part of the image: at once, on any board, sounds like a robot
  natural  the best one this device can manage:
             Supertonic 3 (one model for all languages, 145 MB), when the device makes speech faster than it is spoken
             Piper (about 60 MB per language) on slower boards

The models are downloaded by themselves to DATA/voices; until then, or when a voice fails, the next one reads. The
language is recognized from the text: a voice reading a language that is not its own cannot be understood. The setting
is used for texts that do not tell. The voices run in app/voice.py; a text for Supertonic is read by sentences, so the
first is heard while the next ones are being made. WAV files are kept for the next time the same text is read.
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
# Supertonic 3 (int8) and its voice: address, size, SHA-256
_ST = 'https://huggingface.co/csukuangfj2/sherpa-onnx-supertonic-3-tts-int8-2026-05-11/resolve/cca5a0e6c96e1d2c720986bf7e75fcc81dee3ae4/'
_ST_VOICE = 'https://huggingface.co/Supertone/supertonic-3/resolve/3cadd1ee6394adea1bd021217a0e650ede09a323/'
HD_FILES = {
    'duration_predictor.int8.onnx': (_ST, 3700147, 'c3eb91414d5ff8a7a239b7fe9e34e7e2bf8a8140d8375ffb14718b1c639325db'),
    'text_encoder.int8.onnx': (_ST, 36416150, 'c7befd5ea8c3119769e8a6c1486c4edc6a3bc8365c67621c881bbb774b9902ff'),
    'vector_estimator.int8.onnx': (_ST, 78400833, '20cd86fa5c6effedfda0e7cffe5b0569ca401c440a0c3a1d72bf39286c0db3fd'),
    'vocoder.int8.onnx': (_ST, 25991073, 'e923d60f53f95eb1ce235f1dc33ec56d9c057823c96fa6f8acf98f32b0da6152'),
    'unicode_indexer.json': (_ST_VOICE + 'onnx/', 277676, '9bf7346e43883a81f8645c81224f786d43c5b57f3641f6e7671a7d6c493cb24f'),
    'M4.json': (_ST_VOICE + 'voice_styles/', 291522, 'ca8eefad4fcd989c9379032ff3e50738adc547eeb5e221b82593a6d7b3bac303')}
HD_SPEED, HD_MEMORY = 1.0, 900      # at most so many seconds of work per second of speech; MB of free memory
TEXT_MAX, CACHE_MAX, TIMEOUT, RETRY = 400, 80, 60, 900
VOICE = str(Path(__file__).with_name('voice.py'))
_lock, _download, _making = threading.Lock(), {}, {}

# letters only one of the languages has, and small words
_LETTERS = {'cs': 'řěů', 'sk': 'ľĺŕôä', 'pl': 'łąęćśźżń', 'de': 'üöäß'}
_WORDS = {'cs': 'v u k s o z se je na od ze ve si pro jsou není nebo který která které kde když byl byla bylo bude budou prosím děkujeme dnes zítra hodin '
                'dveře výpadek vypadek chyba oznámení neodpovídá po při už jen do za jste jsme',
          'sk': 'v u k s o z sa je na od zo vo si pre sú nie alebo ktorý ktorá ktoré kde keď bol bola bolo bude budú prosím ďakujeme dnes zajtra hodín '
                'dvere výpadok vypadok chyba oznámenie neodpovedá po pri už len do za ste sme',
          'pl': 'się jest na od ze we dla są nie lub który która które gdzie kiedy był była było będzie będą proszę dziękujemy dziś jutro godzin '
                'drzwi awaria błąd powiadomienie po przy już tylko do za z w i jesteśmy',
          'de': 'der die das ist sind nicht und oder auf von mit für ein eine einen im am zum zur den dem bitte danke heute morgen uhr '
                'fehler ausfall wurde wird werden seit nach bei aus sie wir',
          'en': 'the is are not and or on of with for a an in at to from please thank you today tomorrow has have was were will be been '
                'down failed since after by this that we door'}
_WORDS = {k: set(v.split()) for k, v in _WORDS.items()}
_HOUR = {'cs': 'hodin', 'sk': 'hodín', 'de': 'Uhr', 'pl': '00', 'en': "o'clock"}
_DEGREES = {'cs': 'stupňů', 'sk': 'stupňov', 'de': 'Grad', 'pl': 'stopni', 'en': 'degrees'}


def language(text, default='en'):
    """The language of the text, or the default when it does not tell."""
    words = re.findall(r'[^\W\d_]+', str(text or '').lower())
    score = {k: sum(w in _WORDS[k] for w in words) + 2 * sum(any(ch in w for ch in _LETTERS.get(k, '')) for w in words) for k in LANGS}
    best = max(score.values())
    top = [k for k, v in score.items() if v == best]
    if not best:     # no known word: Czech or Slovak letters still rule out the others
        return default if default in ('cs', 'sk') or not re.search('[áéíýúčďňšťž]', str(text).lower()) else 'cs'
    return default if default in top else top[0]


def spoken(text, lang):
    """Times and degrees as they are said."""
    text = re.sub(r'\b([01]?\d|2[0-3]):00(?::\d\d)?\b', lambda m: f'{int(m[1])} {_HOUR[lang]}', text)
    text = re.sub(r'\b([01]?\d|2[0-3]):([0-5]\d)(?::[0-5]\d)?\b', lambda m: f'{int(m[1])} {m[2]}', text)
    text = re.sub(r'(?<=\d)\s*°\s*[CF]?\b', f' {_DEGREES[lang]}', text)
    if lang == 'cs' or lang == 'sk':
        text = re.sub(rf'\b({_HOUR[lang]}) hod(?:in|ín|\.)?(?!\w)', r'\1', text)
    return text


def sentences(text):
    """Pieces of up to about 160 characters, cut after sentences (or, in a long one, after a comma or a word)."""
    out = []
    for part in re.split(r'(?<=[.!?])\s+(?=\S)', text):
        while len(part) > 160:
            cut = max(part.rfind(', ', 40, 160) + 1, 0) or part.rfind(' ', 40, 160)
            cut = cut if cut > 0 else 160
            out.append(part[:cut].strip())
            part = part[cut:].strip()
        if part and out and len(out[-1]) < 12:       # "Pozor." alone sounds chopped
            out[-1] += ' ' + part
        elif part:
            out.append(part)
    return [x if x[-1] in '.!?' else x.rstrip(',;:') + '.' for x in out]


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


def _hd(data):
    return Path(data) / 'voices' / 'supertonic-3'


def hd_speed(data):
    """Seconds of work per second of speech, measured after the download; None = not downloaded or not measured yet."""
    try:
        return float(json.loads((_hd(data) / 'speed.json').read_text())['speed'])
    except (OSError, ValueError, KeyError, TypeError):
        return None


def hd_ready(data):
    speed = hd_speed(data)
    return speed is not None and speed <= HD_SPEED and all((_hd(data) / f).is_file() for f in HD_FILES)


def _memory():
    """MB of memory that a program can still get (Linux), else None."""
    try:
        return int(re.search(r'MemAvailable:\s+(\d+)', Path('/proc/meminfo').read_text())[1]) // 1024
    except (OSError, TypeError):
        return None


def status(data):
    with _lock:
        jobs = {k: dict(v) for k, v in _download.items()}
    job = lambda k: {x: jobs.get(k, {}).get(x) for x in ('state', 'done', 'total', 'error')}
    return {'basic': bool(shutil.which('espeak-ng')), 'natural': _piper(),
            'hd': {'installed': hd_ready(data), 'speed': hd_speed(data), **job('hd')},
            'languages': [{'lang': k, 'name': v, 'installed': installed(data, k), **job(k)} for k, v in LANGS.items()]}


def _piper():
    import importlib.util
    return importlib.util.find_spec('piper') is not None


def _get(url, target, total, checksum, job):
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp, h = target.with_name(target.name + '.part'), hashlib.sha256()
    with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'CARACAL'}), timeout=30) as r, tmp.open('wb') as f:
        if not total:
            job['total'] += int(r.headers.get('Content-Length') or 0)
        while chunk := r.read(262144):
            f.write(chunk)
            h.update(chunk)
            job['done'] += len(chunk)
    if checksum and h.hexdigest() != checksum:
        tmp.unlink()
        raise RuntimeError('checksum')
    tmp.replace(target)


def _get_hd(data, job):
    folder = _hd(data)
    job['total'] = sum(size for _, size, _ in HD_FILES.values())
    for name, (url, size, checksum) in HD_FILES.items():
        if (folder / name).is_file():
            job['done'] += size
        else:
            _get(url + name, folder / name, size, checksum, job)
    r = subprocess.run([sys.executable, VOICE, 'bench', str(folder)], capture_output=True, timeout=180)
    if r.returncode:
        raise RuntimeError((r.stderr or b'').decode(errors='replace').strip()[-200:] or f'exit code {r.returncode}')
    speed = float(r.stdout)
    (folder / 'speed.json').write_text(json.dumps({'speed': speed}))
    print(f'speech: this device needs {speed:.2f} s per second of speech,', 'Supertonic' if speed <= HD_SPEED else 'Piper', 'reads', flush=True)
    if speed > HD_SPEED:      # too slow here: the room on the card is better free
        for name in HD_FILES:
            (folder / name).unlink(missing_ok=True)


def _get_piper(data, lang, job):
    model, config = _files(data, lang)
    _get(VOICE_URL + VOICES[lang] + '.onnx.json', config, 1, '', {'done': 0})
    _get(VOICE_URL + VOICES[lang] + '.onnx', model, 0, SUMS[lang], job)


def download(data, what, again=True):
    """Starts a download in the background ('hd' or the language of a Piper voice); its progress is in status().
    again=False: not when it failed a while ago."""
    if what != 'hd' and what not in VOICES:
        raise ValueError('lang')
    with _lock:
        job = _download.get(what, {})
        if job.get('state') == 'running' or (not again and job.get('state') == 'error' and time.time() - job['at'] < RETRY):
            return
        job = _download[what] = {'state': 'running', 'done': 0, 'total': 0, 'error': '', 'at': time.time()}

    def work():
        try:
            _get_hd(data, job) if what == 'hd' else _get_piper(data, what, job)
            job.update(state='done')
        except Exception as e:  # noqa: BLE001 - shown in the administration
            job.update(state='error', error=str(e)[:200], at=time.time())
            print('speech: download failed:', what, str(e)[:200], flush=True)
    threading.Thread(target=work, daemon=True, name='voice').start()


def prepare(data, lang):
    """Downloads what the natural voice needs on this device and does not have."""
    if not _piper():
        return
    speed, memory = hd_speed(data), _memory()
    if speed is None and (memory is None or memory >= HD_MEMORY):
        download(data, 'hd', again=False)
    elif not hd_ready(data):
        if speed is not None and speed <= HD_SPEED:
            download(data, 'hd', again=False)     # its files were lost
        if not installed(data, lang):
            download(data, lang, again=False)


def remove(data, lang):
    if lang in VOICES:
        for f in _files(data, lang):
            f.unlink(missing_ok=True)
        with _lock:
            _download.pop(lang, None)


def _run(command, stdin):
    try:
        r = subprocess.run(command, input=stdin.encode(), capture_output=True, timeout=TIMEOUT)
        if r.returncode == 0:
            return True
        error = (r.stderr or b'').decode(errors='replace')
    except (OSError, subprocess.SubprocessError) as e:
        error = str(e)
    print('speech:', ' '.join(command[1:3]) if command[0] == sys.executable else command[0], error[-300:], flush=True)
    return False


def _good(path):
    return path.is_file() and path.stat().st_size > 44


def _tidy(folder):
    for old in sorted(folder.glob('*.wav'), key=lambda p: p.stat().st_mtime)[:-CACHE_MAX]:
        old.unlink(missing_ok=True)


def _one(data, folder, text, lang, voice):
    """A text by Piper or the basic voice."""
    started, natural = time.time(), voice == 'natural' and _piper() and installed(data, lang)
    for name in (['piper'] if natural else []) + ['basic']:
        out = folder / (hashlib.sha256(json.dumps([2, name, lang, text]).encode()).hexdigest()[:32] + '.wav')
        if _good(out):
            os.utime(out)
            return out
        if name == 'piper':
            ok = _run([sys.executable, VOICE, 'piper', str(_files(data, lang)[0])], json.dumps([[text, str(out)]]))
        else:
            tmp = out.with_suffix('.part')
            ok = _run(['espeak-ng', '-v', lang, '-s', '150', '-w', str(tmp), '--stdin'], text) and _good(tmp)
            if ok:
                tmp.replace(out)
        if ok and _good(out):
            print('speech:', name, lang, f'{time.time() - started:.1f} s', flush=True)
            _tidy(folder)
            return out
    return None


def wav(data, text, lang, voice, part=0):
    """The path of a WAV file with a part of the text read aloud (0, 1, ...), or None: there is no such part."""
    lang = language(text, lang if lang in LANGS else 'en')
    text = spoken(text, lang)
    folder = Path(data) / 'speech'
    folder.mkdir(exist_ok=True)
    memory = _memory()
    if voice == 'natural':
        prepare(data, lang)
    if voice != 'natural' or not _piper() or not hd_ready(data) or (memory is not None and memory < HD_MEMORY):
        return _one(data, folder, text, lang, voice) if part == 0 else None
    pieces = sentences(text)
    if part >= len(pieces):
        return None
    target = lambda t: folder / (hashlib.sha256(json.dumps([2, 'hd', lang, t]).encode()).hexdigest()[:32] + '.wav')
    out, key = target(pieces[part]), (lang, text)
    if not _good(out):
        with _lock:
            work = _making.get(key)
            if not work:
                jobs = [[t, str(target(t))] for t in pieces[part:] if not _good(target(t))]

                def make():
                    started = time.time()
                    try:
                        if _run([sys.executable, VOICE, 'hd', str(_hd(data)), lang], json.dumps(jobs)):
                            print('speech: hd', lang, f'{time.time() - started:.1f} s', flush=True)
                    finally:
                        with _lock:
                            _making.pop(key, None)
                work = _making[key] = threading.Thread(target=make, daemon=True, name='speech')
                work.start()
        while not _good(out) and work.is_alive():
            time.sleep(.05)
        _tidy(folder)
    if _good(out):
        os.utime(out)
        return out
    return _one(data, folder, pieces[part], lang, voice)
