"""Signing in: failed attempts, the second factor, passkeys, the player's browser and notifications read aloud."""
import importlib.util
import os
import sys
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).parent))
from softkey import SoftKey  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
PW, HOST, ORIGIN = 'admin-password-1', 'tv.example.com', 'https://tv.example.com'


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setenv('CARACAL_DATA', str(tmp_path))
    monkeypatch.setenv('CARACAL_FLEET_KEY_FILE', str(tmp_path / 'fleet-key'))
    (tmp_path / 'fleet-key').write_text('fleet-test-key')
    spec = importlib.util.spec_from_file_location('caracal_signin', ROOT / 'app' / 'main.py')
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    c = client(mod)
    assert c.post('/api/setup', data={'username': 'admin', 'password': PW}).status_code == 200
    mod.signed_in = c
    return mod


def client(mod, ip='10.0.0.5'):
    async def wrapped(scope, receive, send):
        await mod.app({**scope, 'client': (ip, 1)} if scope['type'] == 'http' else scope, receive, send)
    return TestClient(wrapped, base_url=ORIGIN)


def login(c, password=PW, code='', username='admin'):
    return c.post('/api/login', data={'username': username, 'password': password, 'code': code})


def test_cookie_and_attempts(app):
    r = login(client(app))
    assert r.status_code == 200 and 'Secure' in r.headers['set-cookie'] and 'HttpOnly' in r.headers['set-cookie']
    bad = client(app, '10.0.0.9')
    assert [login(bad, 'wrong').status_code for _ in range(11)] == [401] * 10 + [429]
    assert login(client(app)).status_code == 200                    # another address is not locked out
    # behind a proxy on the device: the visitors are told apart by the address the proxy adds last
    proxy = client(app, '127.0.0.1')
    for _ in range(10):
        proxy.post('/api/login', data={'username': 'x', 'password': 'y'}, headers={'X-Forwarded-For': '1.1.1.1, 9.9.9.9'})
    form = {'username': 'admin', 'password': PW}
    assert proxy.post('/api/login', data=form, headers={'X-Forwarded-For': '9.9.9.9'}).status_code == 429
    assert proxy.post('/api/login', data=form, headers={'X-Forwarded-For': '9.9.9.9, 8.8.8.8'}).status_code == 200


def test_attempts_from_many_addresses(app):
    for i in range(30):
        assert login(client(app, f'10.1.0.{i}'), 'wrong').status_code == 401
    assert login(client(app, '10.2.0.1')).status_code == 429


def test_two_factor(app):
    c, tf = app.signed_in, app.twofactor
    key = c.post('/api/account/totp/setup').json()['secret']
    now = int(time.time() // 30)
    assert c.post('/api/account/totp/enable', json={'code': '000000'}).status_code == 400
    codes = c.post('/api/account/totp/enable', json={'code': tf.code_at(key, now - 1)}).json()['recovery_codes']
    assert len(codes) == 10 and c.get('/api/account').json()['totp'] is True
    assert c.post('/api/account/totp/setup').status_code == 409      # a stolen session cannot replace it
    n = client(app)
    assert login(n).json()['detail'] == 'totp_required' and login(n, 'wrong').json()['detail'] == 'Wrong user name or password'
    assert login(n, code='123456').json()['detail'] == 'invalid_totp'
    good = tf.code_at(key, now)
    assert login(n, code=good).status_code == 200 and login(client(app), code=good).status_code == 401   # once
    assert login(client(app), code=codes[0].upper()).status_code == 200 and login(client(app), code=codes[0]).status_code == 401
    assert c.post('/api/account/totp/disable', json={'password': 'wrong'}).status_code == 403
    assert c.post('/api/account/totp/disable', json={'password': PW}).status_code == 200 and login(client(app)).status_code == 200


def add_key(c, key, origin=None):
    b = c.post('/api/account/passkeys/begin', json={'password': PW})
    assert b.status_code == 200, b.text
    return c.post('/api/account/passkeys', json={'key': b.json()['key'], 'name': 'Bitwarden', 'response': key.create(b.json()['options'], origin)})


def use_key(c, key, **kw):
    b = c.post('/api/login/passkey/begin').json()
    return b, c.post('/api/login/passkey', json={'key': b['key'], 'response': key.get(b['options'], **kw)})


def test_passkeys(app):
    c, key = app.signed_in, SoftKey(ORIGIN)
    assert c.post('/api/account/passkeys/begin', json={'password': 'wrong'}).status_code == 403
    assert client(app).post('/api/account/passkeys/begin', json={'password': PW}).status_code == 401
    assert add_key(c, key, 'https://evil.example').status_code == 400
    assert add_key(c, key).status_code == 200 and add_key(c, key).status_code == 409
    assert c.get('/api/setup-status').json()['passkeys'] is True
    n = client(app)
    begun, r = use_key(n, key)
    assert r.status_code == 200 and n.get('/api/me').json()['username'] == 'admin'
    # the same answer again, another page, another host, a stranger's key, a key without the person's verification
    assert client(app).post('/api/login/passkey', json={'key': begun['key'], 'response': key.get(begun['options'])}).status_code == 400
    assert use_key(client(app), key, origin='https://tv.example.com.evil.example')[1].status_code == 400
    assert use_key(client(app), key, origin='http://tv.example.com')[1].status_code == 400
    assert use_key(client(app), key, rp='evil.example')[1].status_code == 400
    assert use_key(client(app), SoftKey(ORIGIN))[1].status_code == 400
    key.verified = False
    assert use_key(client(app), key)[1].status_code == 400
    key.verified = True
    # a registration cannot be finished as a sign-in; an IP address cannot have passkeys
    assert client(app).post('/api/login/passkey/begin', headers={'Host': '192.168.1.5:8080'}).json()['detail'] == 'passkey_host'
    kid = c.get('/api/account').json()['passkeys'][0]['id']
    assert c.delete(f'/api/account/passkeys/{kid}').status_code == 200 and use_key(client(app), key)[1].status_code == 400


def test_copied_key(app):
    key = SoftKey(ORIGIN, counter=5)
    assert add_key(app.signed_in, key).status_code == 200
    key.counter = 6
    assert use_key(client(app), key)[1].status_code == 200
    assert use_key(client(app), key)[1].status_code == 400          # the counter must grow


def test_password_and_fleet_recovery(app):
    c = app.signed_in
    other = client(app)
    assert login(other).status_code == 200
    assert c.put('/api/account/password', json={'password': PW, 'new_password': 'short'}).status_code == 400
    assert c.put('/api/account/password', json={'password': PW, 'new_password': 'another-password-2'}).status_code == 200
    assert c.get('/api/me').status_code == 200 and other.get('/api/me').status_code == 401
    key = c.post('/api/account/totp/setup').json()['secret']
    c.post('/api/account/totp/enable', json={'code': app.twofactor.code_at(key, int(time.time() // 30))})
    f = client(app, '127.0.0.1')
    assert f.post('/api/fleet/v1/admin', json={'username': 'admin', 'password': PW}, headers={'X-Fleet-Key': 'fleet-test-key'}).status_code == 200
    assert login(client(app)).status_code == 200                    # the lost phone does not lock the screen out
    assert f.get('/api/fleet/v1/snapshot', headers={'X-Fleet-Key': 'kl\u00ed\u010d'.encode('latin-1', 'replace')}).status_code == 401


def test_feed_is_not_open_through_a_proxy(app, monkeypatch):
    monkeypatch.setattr(app, '_fetch_feed', lambda url: 'internal ' + url)
    url = '/api/widgets/feed?url=http://10.0.0.1/secret'
    assert client(app, '127.0.0.1').get(url).status_code == 401
    assert client(app, '127.0.0.1').get(url, headers={'Cookie': 'caracal_player=x'}).status_code == 401
    assert client(app, '127.0.0.1').get(url, headers={'Cookie': 'caracal_player=' + app._PLAYER_COOKIE}).status_code == 200
    assert app.signed_in.get(url).status_code == 200


def test_speech(app, tmp_path, monkeypatch):
    s = app.speech
    assert s.sentence('Zálohování', 'Server DB01 https://x.example/a?b=1 🚀 **hotovo**') == 'Zálohování. Server DB01 hotovo'
    assert s.sentence('Výpadek', 'Výpadek serveru') == 'Výpadek serveru'
    c, local = app.signed_in, {'X-Caracal-Local': app._LOCAL_KEY}
    dev = client(app, '127.0.0.1')
    show = lambda: dev.get('/api/notify/overlay', headers=local).json()['current']
    put = lambda **k: c.put('/api/notify/settings', json=k)
    assert put(speech='nonsense').status_code == 400 and put(quiet_from='22:00').status_code == 400 and put(quiet_tz='Mars/Base').status_code == 400
    c.post('/api/notify/test', json={'title': 'A'})
    assert show()['speak'] is False
    c.post('/api/notify/clear')
    assert put(speech='warning', speech_lang='cs').json()['speech'] == 'warning'
    for level, speak, want in (('info', None, False), ('info', 1, True), ('warning', None, True), ('critical', 0, False)):
        c.post('/api/notify/test', json={'title': level, 'level': level, **({} if speak is None else {'speak': speak})})
        assert show()['speak'] is want, level
        c.post('/api/notify/clear')
    # quiet hours: all day but a minute; only critical notifications are heard
    put(quiet_from='00:00', quiet_to='23:59', quiet_tz='Europe/Prague', sound='all')
    monkeypatch.setattr(app, '_quiet_now', lambda st, now=None: True)
    for level, want in (('warning', False), ('critical', True)):
        c.post('/api/notify/test', json={'title': level, 'level': level, 'sound': 1})
        cur = show()
        assert (cur['sound'], cur['speak']) == (want, want)
        nid = cur['id']
        c.post('/api/notify/clear')
    assert c.get(f'/api/notify/speech/{nid}/overlay').status_code == 403
    if s.status(tmp_path)['basic']:
        r = dev.get(f'/api/notify/speech/{nid}/overlay', headers=local)
        assert r.status_code == 200 and r.content[:4] == b'RIFF' and len(r.content) > 5000


def test_speech_language(app):
    s = app.speech
    for text, want in (('Výpadek kamery. Kamera u vchodu neodpovídá.', 'cs'), ('Server je dole', 'cs'), ('Kúrenie sa pokazilo, prosím volajte údržbu', 'sk'),
                       ('The camera at the entrance is down', 'en'), ('Die Tür ist offen', 'de'), ('Kamera nie działa, proszę sprawdzić', 'pl'),
                       ('Příliš žluťoučký kůň', 'cs'), ('Vytápění', 'cs')):
        assert s.language(text, 'en') == want, text
    assert s.language('DB01', 'pl') == 'pl' and s.language('', 'cs') == 'cs' and s.language('Test', 'en') == 'en'
    assert s.spoken('Konec v 14:35, začátek v 8:00, 41 °C', 'cs') == 'Konec v 14 35, začátek v 8 hodin, 41 stupňů'
    assert s.spoken('v 8:00 hodin', 'cs') == 'v 8 hodin' and s.spoken('10:20:30:40', 'en').count(':') <= 2
    assert s.sentences('Pozor. Zavřete dveře. Děkujeme') == ['Pozor. Zavřete dveře.', 'Děkujeme.']
    long = s.sentences('slovo ' * 60)
    assert all(len(x) <= 161 for x in long) and ' '.join(long).count('slovo') == 60
    assert s.sentences('x' * 400) and s.sentences('') == []


def test_speech_parts(app, tmp_path, monkeypatch):
    """The better voice reads by sentences; what it does not manage the others read; a slow device never uses it."""
    import json
    s = app.speech
    runs, broken = [], set()

    def run(command, stdin):
        runs.append('hd' if 'hd' in command else 'piper' if 'piper' in command else 'basic')
        if runs[-1] in broken:
            return False
        targets = [t for _, t in json.loads(stdin)] if runs[-1] != 'basic' else [command[command.index('-w') + 1]]
        for t in targets:
            open(t, 'wb').write(b'RIFF' + bytes(100))
        return True
    monkeypatch.setattr(s, '_run', run)
    monkeypatch.setattr(s, '_piper', lambda: True)
    monkeypatch.setattr(s, '_memory', lambda: 4000)
    asked = []
    monkeypatch.setattr(s, 'download', lambda data, what, again=True: asked.append(what))
    text = 'Výpadek kamery. Zkontrolujte prosím napájení.'
    assert s.wav(tmp_path, text, 'en', 'natural') and runs == ['basic'] and asked == ['hd']      # nothing downloaded yet
    hd = tmp_path / 'voices' / 'supertonic-3'
    hd.mkdir(parents=True)
    for f in s.HD_FILES:
        (hd / f).write_bytes(b'x')
    (hd / 'speed.json').write_text('{"speed": 0.4}')
    runs.clear()
    a, b = (s.wav(tmp_path, text, 'en', 'natural', i) for i in (0, 1))
    assert a and b and a != b and runs == ['hd'] and s.wav(tmp_path, text, 'en', 'natural', 2) is None
    broken.add('hd')
    assert s.wav(tmp_path, 'Nová zpráva je tady.', 'en', 'natural') and runs == ['hd', 'hd', 'basic']
    (hd / 'speed.json').write_text('{"speed": 2.5}')
    asked.clear()
    assert s.wav(tmp_path, text, 'en', 'natural') and s.wav(tmp_path, text, 'en', 'natural', 1) is None and asked[0] == 'cs'
    monkeypatch.setattr(s, '_memory', lambda: 500)
    (hd / 'speed.json').unlink()
    asked.clear()
    s.prepare(tmp_path, 'de')
    assert asked == ['de']


def test_quiet_hours(app):
    from datetime import datetime, timezone
    at = lambda h, m=0: datetime(2026, 1, 10, h, m, tzinfo=timezone.utc)
    st = {'quiet_from': '22:00', 'quiet_to': '06:00', 'quiet_tz': 'Europe/Prague'}      # UTC+1 in winter
    assert [app._quiet_now(st, at(h)) for h in (20, 21, 4, 5)] == [False, True, True, False]
    assert not app._quiet_now({**st, 'quiet_from': ''}, at(23))
