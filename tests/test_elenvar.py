"""Cameras from Elenvar: the connection code, the picker, the streams of a camera item, and a revoked or changed token."""
import base64
import http.server
import json
import threading

import pytest

from test_signin import PW, app, client  # noqa: F401 - the fixture of a fresh application

JPEG = b'\xff\xd8\xff' + b'x' * 50


class FakeElenvar(http.server.BaseHTTPRequestHandler):
    tokens = {'elv_' + 'a' * 30}

    def log_message(self, *a):
        pass

    def do_GET(self):
        ok = self.headers.get('Authorization', '').removeprefix('Bearer ') in self.tokens
        body, kind = b'{}', 'application/json'
        if ok and self.path == '/api/display/v1/cameras':
            body = json.dumps({'display': 'TV', 'cameras': [{'id': 3, 'name': 'Gate', 'recorder': 'NVR 1', 'state': 'online'},
                                                            {'id': 5, 'name': 'Yard', 'recorder': 'NVR 1', 'state': 'offline'}]}).encode()
        elif ok and self.path == '/api/display/v1/cameras/3/snapshot':
            body, kind = JPEG, 'image/jpeg'
        elif ok:
            ok = None
        self.send_response(200 if ok else 404 if ok is None else 401)
        self.send_header('Content-Type', kind)
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)


@pytest.fixture
def elenvar():
    s = http.server.ThreadingHTTPServer(('127.0.0.1', 0), FakeElenvar)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield f'http://127.0.0.1:{s.server_port}'
    s.shutdown()


def code(url, token='elv_' + 'a' * 30):
    return 'elenvar1.' + base64.urlsafe_b64encode(json.dumps({'u': url, 't': token}).encode()).decode().rstrip('=')


def test_connect_and_add(app, elenvar):  # noqa: F811
    c, dev = app.signed_in, client(app, '127.0.0.1')
    put = lambda x: c.put('/api/elenvar', json={'code': x})
    assert client(app).get('/api/elenvar').status_code == 401
    for bad in ('', 'hello', 'elenvar1.@@', code('file:///etc/passwd'), code('http://x/?a=b'), code(elenvar, 'crc_nope')):
        assert put(bad).json()['detail'] == 'This is not a connection code of Elenvar'
    assert 'refused' in put(code(elenvar, 'elv_' + 'z' * 30)).json()['detail'] and 'does not answer' in put(code('http://127.0.0.1:9')).json()['detail']
    assert c.get('/api/elenvar').json() == {'connected': False} and c.get('/api/elenvar/cameras').status_code == 409
    split = code(elenvar)
    r = put(split[:40] + '\n ' + split[40:])                       # as it comes out of an e-mail
    assert r.json() == {'connected': True, 'url': elenvar, 'display': 'TV', 'verify': True} and 'elv_' not in r.text
    assert [x['name'] for x in c.get('/api/elenvar/cameras').json()['cameras']] == ['Gate', 'Yard']
    assert c.get('/api/elenvar/cameras/3/snapshot').content == JPEG
    # a grid of two cameras: the token is stored encrypted and only the player of the device gets it
    aid = c.post('/api/assets/camera', json={'name': 'Gates', 'streams': [{'elenvar': 3, 'name': 'Gate'}, {'elenvar': 5, 'name': 'Yard', 'quality': 'main'}]}).json()['id']
    assert 'elv_' not in c.get('/api/assets').text + c.get(f'/api/assets/camera/{aid}').text
    urls = [s['url'] for s in dev.get(f'/api/player/camera/{aid}', headers={'X-Caracal-Local': app._LOCAL_KEY}).json()['streams']]
    host = elenvar.removeprefix('http://')
    assert urls == [f"http://caracal:elv_{'a' * 30}@{host}/api/display/v1/cameras/{i}/stream.ts?quality={q}" for i, q in ((3, 'sub'), (5, 'main'))]
    # another code of the same Elenvar (the first one was lost): the cameras in the playlist go on with it
    new = 'elv_' + 'b' * 30
    FakeElenvar.tokens = {new}
    assert c.get('/api/elenvar/cameras').status_code == 400 and put(code(elenvar, new)).status_code == 200
    assert all(new in s['url'] for s in dev.get(f'/api/player/camera/{aid}', headers={'X-Caracal-Local': app._LOCAL_KEY}).json()['streams'])
    assert c.delete('/api/elenvar').status_code == 200 and c.get('/api/elenvar').json() == {'connected': False}
    assert c.post('/api/assets/camera', json={'name': 'x', 'streams': [{'elenvar': 3}]}).status_code == 409
    FakeElenvar.tokens = {'elv_' + 'a' * 30}
