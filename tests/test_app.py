"""The CARACAL web application: session, playlist, website logins, player endpoints, settings and security.

Runs the app in-process with a temporary data folder (CARACAL_DATA). Grafana is replaced by a stub.
"""
import importlib.util
import json
import os
import re
import sys
import tempfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
PW = 'admin-password-1'


@pytest.fixture(scope='module')
def app_mod():
    data = Path(tempfile.mkdtemp(prefix='caracal-test-'))
    os.environ['CARACAL_DATA'] = str(data)
    os.environ['CARACAL_FLEET_KEY_FILE'] = str(data / 'fleet-key')
    (data / 'fleet-key').write_text('fleet-test-key')
    spec = importlib.util.spec_from_file_location('caracal_app', ROOT / 'app' / 'main.py')
    mod = importlib.util.module_from_spec(spec)
    sys.dont_write_bytecode = True
    spec.loader.exec_module(mod)
    mod._grafana_discover = lambda url, tag: [{'title': f'{tag} {i}', 'url': f'{url.rstrip("/")}/d/{tag}{i}'} for i in range(2)]
    mod.request_player_restart = lambda: mod._test_restarts.append(1)
    mod.request_reboot = lambda: mod._test_reboots.append(1)
    mod._test_restarts, mod._test_reboots = [], []
    return mod


def from_loopback(app, port):
    """The app as seen from 127.0.0.1 (the player and the overlay run on the device itself)."""
    async def wrapped(scope, receive, send):
        if scope['type'] in ('http', 'websocket'):
            scope = {**scope, 'client': ('127.0.0.1', port)}
        await app(scope, receive, send)
    return wrapped


@pytest.fixture(scope='module')
def client(app_mod):
    c = TestClient(from_loopback(app_mod.app, 50000))
    assert c.get('/api/setup-status').json() == {'needed': True, 'passkeys': False}
    assert c.post('/api/setup', data={'username': 'admin', 'password': 'short'}).status_code == 400
    assert c.post('/api/setup', data={'username': 'admin', 'password': PW}).status_code == 200
    assert c.post('/api/setup', data={'username': 'x', 'password': PW}).status_code == 409
    return c


@pytest.fixture(scope='module')
def local(app_mod):
    """What the player and the overlay send: the key from the data folder, from the loopback address."""
    c = TestClient(from_loopback(app_mod.app, 50001))
    c.headers['X-Caracal-Local'] = (Path(os.environ['CARACAL_DATA']) / 'local.key').read_text().strip()
    return c


@pytest.fixture(scope='module')
def fleet(app_mod):
    c = TestClient(from_loopback(app_mod.app, 50002))
    c.headers['X-Fleet-Key'] = 'fleet-test-key'
    return c


def ids(client):
    return [a['id'] for a in client.get('/api/assets').json()]


def test_session_and_pages(app_mod, client):
    page = client.get('/')
    assert page.status_code == 200 and '{{VERSION}}' not in page.text and 'app.js?v=' in page.text
    assert "script-src 'self'" in page.headers['content-security-policy'] and page.headers['x-frame-options'] == 'DENY'
    assert client.get('/api/me').json()['username'] == 'admin'
    anon = TestClient(app_mod.app)
    assert anon.get('/api/assets').status_code == 401
    assert anon.post('/api/login', data={'username': 'admin', 'password': 'wrong'}).status_code == 401
    assert anon.post('/api/login', data={'username': 'admin', 'password': PW}).status_code == 200
    assert anon.get('/api/assets').status_code == 200
    anon.post('/api/logout')
    assert anon.cookies.get('session') in (None, '')
    s = client.get('/api/system').json()
    assert {'hostname', 'cpu', 'ram', 'disk', 'uptime', 'version', 'runtime'} <= set(s)
    assert client.get('/api/system').headers['cache-control'] == 'no-store'


def test_playlist(app_mod, client, local):
    r = client.post('/api/v9/assets/web', json={'name': 'Web', 'source': 'https://example.com', 'duration': 3, 'scale': '1,25'})
    assert r.status_code == 200 and r.json()['scale'] == 1.25
    web = r.json()['id']
    assert client.post('/api/v9/assets/web', json={'name': 'Bad', 'source': 'ftp://x'}).status_code == 400
    assert client.post('/api/v9/assets/web', json={'name': 'Big', 'source': 'https://x', 'scale': 5}).status_code == 400
    up = client.post('/api/assets/upload', data={'name': 'Pic', 'duration': '10'}, files={'file': ('pic.png', b'\x89PNG\r\n\x1a\n', 'image/png')})
    assert up.status_code == 200
    assert client.post('/api/assets/upload', data={'name': 'Exe'}, files={'file': ('x.exe', b'MZ', 'application/octet-stream')}).status_code == 400
    g = client.post('/api/assets/grafana-tag', data={'name': 'Dash', 'grafana_url': 'https://grafana.example/', 'tag': 'tv', 'duration': '40'})
    assert g.status_code == 200 and g.json()['dashboards'] == 2
    col = g.json()['id']
    items = {a['name']: a for a in client.get('/api/assets').json()}
    assert items['Web']['duration'] == 5 and items['Pic']['kind'] == 'image' and items['Pic']['source'].startswith('/media/')
    media = items['Pic']['source']
    assert client.get(media).status_code == 200

    # editing
    assert client.put(f'/api/assets/{web}', json={'name': 'Web 2', 'source': 'https://example.org', 'duration': 20}).status_code == 200
    assert client.put(f'/api/assets/{web}', json={'name': '', 'source': 'https://example.org'}).status_code == 400
    assert client.put(f'/api/v7/assets/{web}/scale', json={'scale': 0.8}).json()['scale'] == 0.8
    assert client.put(f"/api/v7/assets/{items['Pic']['id']}/scale", json={'scale': 1}).status_code == 400
    assert client.put(f'/api/grafana-collections/{col}', json={'name': 'Dash 2', 'grafana_url': 'https://g2.example', 'tag': 'tv2', 'kiosk': False}).json()['dashboards'] == 2
    assert client.put(f'/api/assets/{web}/dark', json={'dark': 'force'}).json()['dark'] == 'force'
    assert client.put(f"/api/assets/{items['Pic']['id']}/dark", json={'dark': 'dark'}).status_code == 400
    assert client.put('/api/player/settings', json={'web_dark': 'dim'}).status_code == 400
    assert client.put('/api/player/settings', json={'web_dark': 'dark'}).json() == {'web_dark': 'dark', 'layout': {}, 'lang': 'en'}
    assert client.post('/api/grafana/discover', data={'grafana_url': 'https://g', 'tag': 'x'}).json()['count'] == 2

    # what the player gets
    assert TestClient(app_mod.app).get('/api/player/playlist-expanded').status_code == 403
    expanded = local.get('/api/player/playlist-expanded').json()
    dashboards = [x for x in expanded if x.get('parent_id') == col]
    assert len(dashboards) == 2 and dashboards[0]['id'] == col * 100000 and 'kiosk=1' not in dashboards[0]['source']
    assert dashboards[0]['source'].endswith('?theme=dark') and dashboards[0]['dark'] == 'dark'
    assert next(x for x in expanded if x['id'] == web)['dark'] == 'force'
    assert [x['id'] for x in local.get('/api/player/playlist').json()] == ids(client)
    options = client.get('/api/v5/player/live-options').json()
    assert {'type': 'collection', 'id': col, 'name': 'Dash 2', 'count': 2} in options

    # order
    order = ids(client)
    assert client.put('/api/playlist/reorder', json={'ids': order[::-1]}).json()['ids'] == order[::-1]
    assert ids(client) == order[::-1]
    assert client.put('/api/playlist/reorder', json={'ids': order[:1]}).status_code == 409
    # deleting frees the media file
    client.delete(f"/api/assets/{items['Pic']['id']}")
    assert not (app_mod.MEDIA / Path(media).name).exists()
    client.put('/api/player/settings', json={'web_dark': 'off'})


def test_logins(app_mod, client, local):
    r = client.post('/api/profiles', data={'name': 'Zabbix', 'login_url': 'https://z/login', 'target_url': 'https://z/', 'username': 'u', 'password': 'p'})
    assert r.status_code == 200
    p = client.get('/api/profiles').json()[0]
    assert 'password' not in p and 'username_enc' not in p and p['auth_type'] == 'form'
    web = client.post('/api/v9/assets/web', json={'name': 'Z', 'source': 'https://z/', 'auth_profile_id': p['id']}).json()['id']
    secret = local.get(f"/api/player/profile/{p['id']}").json()
    assert secret['username'] == 'u' and secret['password'] == 'p'
    assert TestClient(app_mod.app).get(f"/api/player/profile/{p['id']}").status_code == 403
    assert client.put(f"/api/profiles/{p['id']}", json={'name': 'Basic', 'auth_type': 'http', 'target_url': 'https://z/', 'username': '', 'password': ''}).status_code == 200
    again = local.get(f"/api/player/profile/{p['id']}").json()
    assert again['auth_type'] == 'http' and again['login_url'] == 'https://z/' and again['password'] == 'p'
    client.delete(f"/api/profiles/{p['id']}")
    assert next(a for a in client.get('/api/assets').json() if a['id'] == web)['auth_profile_id'] is None
    client.delete(f'/api/assets/{web}')


def test_player_control(app_mod, client, local):
    web = client.post('/api/v9/assets/web', json={'name': 'Live', 'source': 'https://live.example'}).json()['id']
    local.post('/api/v2/player/heartbeat', json={'current_id': web, 'current_name': 'Live', 'frozen': False, 'remaining': 9, 'duration': 30})
    st = client.get('/api/v2/player/status').json()
    assert st['current_id'] == web and st['player_online'] is True
    assert client.post('/api/v6/player/control', json={'action': 'jump'}).status_code == 400
    assert client.post('/api/v6/player/control', json={'action': 'show', 'item_id': 999999}).status_code == 404
    cid = client.post('/api/v6/player/control', json={'action': 'freeze', 'item_id': web}).json()['command_id']
    cmd = local.get('/api/v6/player/command').json()
    assert cmd['command_id'] == cid and cmd['action'] == 'freeze' and cmd['item_id'] == web
    restart_before = cmd['restart_id']
    assert client.post('/api/v3/player/restart').status_code == 200 and app_mod._test_restarts
    assert local.get('/api/v6/player/command').json()['restart_id'] == restart_before   # host: systemd restarts it
    assert client.post('/api/system/reboot', json={}).status_code == 400
    assert client.post('/api/system/reboot', json={'confirm': 'REBOOT'}).status_code == 200 and app_mod._test_reboots
    assert client.get('/api/v4/player/overlay-settings').json() == {'enabled': True, 'size': 16}
    assert client.put('/api/v4/player/overlay-settings', json={'enabled': False, 'size': 24}).json()['size'] == 24
    assert client.get('/api/v4/player/overlay-settings').json() == {'enabled': False, 'size': 24}
    assert client.put('/api/v4/player/overlay-settings', json={'size': 0}).status_code == 400
    client.put('/api/v4/player/overlay-settings', json={'enabled': True, 'size': 16})
    client.delete(f'/api/assets/{web}')


def test_fleet_api(app_mod, fleet, client):
    assert TestClient(app_mod.app).get('/api/fleet/v1/snapshot').status_code in (401, 403)
    snap = fleet.get('/api/fleet/v1/snapshot').json()
    assert snap['api_version'] == 2 and {'assets', 'profiles', 'player', 'notifications', 'admin', 'overlay', 'player_settings', 'display'} <= set(snap)
    r = fleet.post('/api/fleet/v1/assets/web', json={'name': 'F', 'source': 'https://f.example', 'dark': 'dark'})
    fid = r.json()['id']
    assert fleet.put(f'/api/fleet/v1/assets/{fid}', json={'duration': 12, 'dark': ''}).status_code == 200
    a = next(x for x in client.get('/api/assets').json() if x['id'] == fid)
    assert a['duration'] == 12 and a['dark'] is None
    assert fleet.post('/api/fleet/v1/control', json={'action': 'show', 'item_id': fid}).json()['ok']
    assert fleet.put('/api/fleet/v1/player/settings', json={'web_dark': 'force'}).json()['web_dark'] == 'force'
    assert fleet.put('/api/fleet/v1/player/overlay', json={'size': 2}).status_code == 400
    assert fleet.delete(f'/api/fleet/v1/assets/{fid}').status_code == 200
    fleet.put('/api/fleet/v1/player/settings', json={'web_dark': 'off'})


def test_display_health(app_mod, local, client):
    assert TestClient(app_mod.app).post('/api/display/health', json={'black': True}).status_code == 403
    local.post('/api/display/health', json={'black': True})
    assert app_mod._display_info()['black_since']
    local.post('/api/display/health', json={'black': False})
    assert app_mod._display_info()['black_since'] is None


def test_removed_patch_endpoints(client):
    """The layers of old admin UIs are gone; the current UI, player and agent do not use them."""
    for method, path in [('post', '/api/assets/url'), ('post', '/api/player/restart'), ('get', '/api/player/status'),
                         ('post', '/api/player/control'), ('post', '/api/v2/player/control'), ('get', '/api/v3/player/overlay-state'),
                         ('put', '/api/assets/reorder'), ('post', '/api/v5/player/control')]:
        # 422: /api/assets/reorder now only matches PUT /api/assets/{id} with an invalid id
        assert getattr(client, method)(path).status_code in (404, 405, 422), path


def fake_onvif():
    """An ONVIF camera (two profiles) or, for the user "nvr", a recorder with 16 channels and two profiles each;
    requires a password digest."""
    import threading
    from http.server import BaseHTTPRequestHandler, HTTPServer

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_POST(self):
            body = self.rfile.read(int(self.headers['Content-Length'])).decode()
            nvr = '<Username>nvr</Username>' in body
            if 'PasswordDigest' not in body or not ('<Username>admin</Username>' in body or nvr):
                self.send_response(401)
                self.end_headers()
                return
            port = self.server.server_address[1]
            if 'GetCapabilities' in body:
                xml = f'<tds:Capabilities><tt:Media><tt:XAddr>http://127.0.0.1:{port}/onvif/media</tt:XAddr></tt:Media></tds:Capabilities>'
            elif 'GetProfiles' in body and nvr:
                xml = ''.join(f'<trt:Profiles token="ch{c}{q}"><tt:Name>Channel {c} {q}</tt:Name><tt:VideoSourceConfiguration>'
                              f'<tt:SourceToken>src{c}</tt:SourceToken></tt:VideoSourceConfiguration></trt:Profiles>'
                              for c in range(1, 17) for q in ('main', 'sub'))
            elif 'GetProfiles' in body:
                xml = ('<trt:Profiles token="main"><tt:Name>Main</tt:Name><tt:VideoEncoderConfiguration><tt:Resolution><tt:Width>1920</tt:Width>'
                       '<tt:Height>1080</tt:Height></tt:Resolution></tt:VideoEncoderConfiguration></trt:Profiles>'
                       '<trt:Profiles token="sub"><tt:Name>Sub</tt:Name></trt:Profiles>')
            else:
                token = re.search(r'<ProfileToken>([^<]+)</ProfileToken>', body).group(1)
                xml = f'<trt:MediaUri><tt:Uri>rtsp://127.0.0.1:554/{token}</tt:Uri></trt:MediaUri>'
            out = ('<s:Envelope xmlns:s="http://www.w3.org/2003/05/soap-envelope" xmlns:tt="http://www.onvif.org/ver10/schema" '
                   'xmlns:tds="http://www.onvif.org/ver10/device/wsdl" xmlns:trt="http://www.onvif.org/ver10/media/wsdl">'
                   f'<s:Body><x>{xml}</x></s:Body></s:Envelope>').encode()
            self.send_response(200)
            self.send_header('Content-Type', 'application/soap+xml')
            self.send_header('Content-Length', str(len(out)))
            self.end_headers()
            self.wfile.write(out)
    srv = HTTPServer(('127.0.0.1', 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv.server_address[1]


def test_cameras(app_mod, client, local, fleet):
    r = client.post('/api/assets/camera', json={'name': 'Vstup', 'duration': 20, 'layout': '2x2', 'streams': [
        {'name': 'Brána', 'url': 'rtsp://admin:tajne%40heslo@10.0.0.5:554/stream1'},
        {'url': 'http://10.0.0.6/mjpeg', 'username': 'view', 'password': 'pw2'}]})
    assert r.status_code == 200, r.text
    cid = r.json()['id']
    listed = next(a for a in client.get('/api/assets').json() if a['id'] == cid)
    assert listed['kind'] == 'camera' and 'secret_enc' not in listed and 'heslo' not in listed['source']
    assert json.loads(listed['source'])['streams'][0]['url'] == 'rtsp://10.0.0.5:554/stream1'
    details = client.get(f'/api/assets/camera/{cid}').json()
    assert details['streams'][0]['username'] == 'admin' and details['streams'][0]['has_password'] and 'password' not in details['streams'][0]
    assert TestClient(app_mod.app).get(f'/api/player/camera/{cid}').status_code == 403
    cam = local.get(f'/api/player/camera/{cid}').json()
    assert cam['layout'] == '2x2' and cam['streams'][0]['url'] == 'rtsp://admin:tajne%40heslo@10.0.0.5:554/stream1'
    assert cam['streams'][1]['url'] == 'http://view:pw2@10.0.0.6/mjpeg'
    # an empty password keeps the stored one
    client.put(f'/api/assets/camera/{cid}', json={'name': 'Vstup 2', 'streams': [{'url': 'rtsp://10.0.0.5:554/stream1', 'username': 'admin'}]})
    assert local.get(f'/api/player/camera/{cid}').json()['streams'] == [{'name': '', 'url': 'rtsp://admin:tajne%40heslo@10.0.0.5:554/stream1'}]
    assert client.post('/api/assets/camera', json={'name': 'x', 'streams': [{'url': 'file:///etc/passwd'}]}).status_code == 400
    assert client.post('/api/assets/camera', json={'name': 'x', 'streams': []}).status_code == 400
    assert any(x['id'] == cid and x['kind'] == 'camera' for x in local.get('/api/player/playlist-expanded').json())
    # Fleet: the snapshot has no credentials; cameras are added and changed like other items
    snap = fleet.get('/api/fleet/v1/snapshot').text
    assert 'tajne' not in snap and 'pw2' not in snap
    fid = fleet.post('/api/fleet/v1/assets/camera', json={'name': 'Sklad', 'streams': [{'url': 'rtsp://10.0.0.9/live', 'username': 'u', 'password': 'p'}]}).json()['id']
    assert fleet.put(f'/api/fleet/v1/assets/camera/{fid}', json={'name': 'Sklad 2', 'layout': '2', 'streams': [{'url': 'rtsp://10.0.0.9/live2'}]}).status_code == 200
    assert local.get(f'/api/player/camera/{fid}').json()['streams'][0]['url'] == 'rtsp://u:p@10.0.0.9/live2'
    for i in (cid, fid):
        client.delete(f'/api/assets/{i}')


def test_onvif(client, fleet):
    port = fake_onvif()
    r = client.post('/api/cameras/onvif', json={'host': '127.0.0.1', 'port': port, 'username': 'admin', 'password': 'x'})
    assert r.status_code == 200, r.text
    assert r.json()['streams'] == [{'name': 'Main 1920×1080', 'url': 'rtsp://127.0.0.1:554/main', 'source': ''},
                                   {'name': 'Sub', 'url': 'rtsp://127.0.0.1:554/sub', 'source': ''}]
    # a recorder: every channel, not only the first nine profiles
    nvr = client.post('/api/cameras/onvif', json={'host': '127.0.0.1', 'port': port, 'username': 'nvr', 'password': 'x'}).json()['streams']
    assert len(nvr) == 32 and nvr[-1] == {'name': 'Channel 16 sub', 'url': 'rtsp://127.0.0.1:554/ch16sub', 'source': 'src16'}
    assert client.post('/api/cameras/onvif', json={'host': '127.0.0.1', 'port': port, 'username': 'nobody', 'password': 'x'}).status_code == 401
    assert client.post('/api/cameras/onvif', json={'host': 'bad host!', 'port': 80}).status_code == 400
    assert fleet.post('/api/fleet/v1/cameras/onvif', json={'host': '127.0.0.1', 'port': port, 'username': 'admin', 'password': 'x'}).json()['streams'][1]['name'] == 'Sub'
    found = client.post('/api/cameras/discover')   # 503 where the network has no multicast route
    assert found.status_code == 503 or isinstance(found.json()['cameras'], list)


def test_validity(client, local, fleet):
    """Items shown only from / until a time are left out of the player's playlist outside it."""
    import time as _time
    now = _time.time()
    a = client.post('/api/v9/assets/web', json={'name': 'Akce', 'source': 'https://example.com/akce'}).json()['id']
    playing = lambda: [x['id'] for x in local.get('/api/player/playlist-expanded').json()]
    assert a in playing()
    assert client.put(f'/api/assets/{a}/validity', json={'valid_from': now + 3600, 'valid_until': None}).status_code == 200
    assert a not in playing()
    listed = next(x for x in client.get('/api/assets').json() if x['id'] == a)
    assert listed['valid_from'] == now + 3600 and listed['valid_until'] is None
    client.put(f'/api/assets/{a}/validity', json={'valid_from': now - 3600, 'valid_until': now - 60})
    assert a not in playing()
    assert client.put(f'/api/assets/{a}/validity', json={'valid_from': now, 'valid_until': now - 10}).status_code == 400
    assert client.put(f'/api/assets/{a}/validity', json={'valid_from': 'zitra'}).status_code == 400
    # Fleet: set with the item, changed and removed with an update
    b = fleet.post('/api/fleet/v1/assets/web', json={'name': 'Víkend', 'source': 'https://example.com/v',
                                                       'valid_until': now + 7200}).json()['id']
    assert b in playing()
    fleet.put(f'/api/fleet/v1/assets/{b}', json={'valid_from': now + 60})
    assert b not in playing()
    fleet.put(f'/api/fleet/v1/assets/{b}', json={'valid_from': None, 'valid_until': None})
    assert b in playing()
    assert 'valid_until' in fleet.get('/api/fleet/v1/snapshot').json()['assets'][0]
    for i in (a, b):
        client.delete(f'/api/assets/{i}')


def test_camera_preview(app_mod, client, fleet, monkeypatch, tmp_path):
    """A picture of a stream through mpv (replaced here by a script writing a JPEG)."""
    fake = tmp_path / 'mpv'
    fake.write_text('#!/bin/sh\nfor a; do case "$a" in --vo-image-outdir=*) d="${a#*=}";; esac; done\n'
                    'case "$*" in *nothing*) exit 2;; esac\nprintf "\\377\\330jpeg" > "$d/00000001.jpg"\n')
    fake.chmod(0o755)
    monkeypatch.setenv('PATH', f"{tmp_path}:{os.environ['PATH']}")
    r = client.post('/api/cameras/preview', json={'url': 'rtsp://10.0.0.5/live', 'username': 'a', 'password': 'b'})
    assert r.status_code == 200, r.text
    import base64 as _b64
    assert _b64.b64decode(r.json()['image']).startswith(b'\xff\xd8')
    assert client.post('/api/cameras/preview', json={'url': 'rtsp://10.0.0.5/nothing'}).status_code == 502
    assert client.post('/api/cameras/preview', json={'url': 'file:///etc/passwd'}).status_code == 400
    cid = fleet.post('/api/fleet/v1/assets/camera', json={'name': 'Brána', 'streams': [{'url': 'rtsp://10.0.0.9/live'}]}).json()['id']
    assert fleet.post('/api/fleet/v1/cameras/preview', json={'id': cid, 'index': 0}).status_code == 200
    assert fleet.post('/api/fleet/v1/cameras/preview', json={'id': cid, 'index': 3}).status_code == 404
    client.delete(f'/api/assets/{cid}')


def test_plays(app_mod, client, local, fleet):
    """Every item on the screen is one play; the same item again (a playlist of one) too; a player that stops ends it."""
    a = fleet.post('/api/fleet/v1/assets/web', json={'name': 'Hraje', 'source': 'https://example.com/p', 'duration': 5}).json()['id']
    beat = lambda **d: local.post('/api/v2/player/heartbeat', json=d)
    beat(current_id=None)   # whatever earlier tests left on the screen ends
    start = fleet.get('/api/fleet/v1/plays').json()['last_id']
    beat(current_id=a, current_name='Hraje', remaining=5, duration=5)
    beat(current_id=a, current_name='Hraje', remaining=4, duration=5)
    beat(current_id=a, current_name='Hraje', remaining=5, duration=5)    # shown again
    beat(current_id=None)
    plays = fleet.get(f'/api/fleet/v1/plays?after={start}').json()['plays']
    assert [(p['name'], p['kind'], p['asset_id']) for p in plays] == [('Hraje', 'web', a)] * 2
    assert all(p['ended'] >= p['started'] for p in plays)
    # an unfinished play stops the list there, so the position never skips one
    beat(current_id=a, current_name='Hraje', remaining=5, duration=5)
    assert len(fleet.get(f'/api/fleet/v1/plays?after={start}').json()['plays']) == 2
    beat(current_id=None)
    assert fleet.get('/api/fleet/v1/plays', headers={'X-Fleet-Key': 'wrong'}).status_code in (401, 403)
    client.delete(f'/api/assets/{a}')


def test_takeover(app_mod, client, local, fleet):
    """An emergency message replaces the playlist at once and ends by itself or when CARACAL Fleet ends it."""
    a = fleet.post('/api/fleet/v1/assets/web', json={'name': 'Normál', 'source': 'https://example.com/n'}).json()['id']
    assert fleet.post('/api/fleet/v1/takeover', json={}).status_code == 400
    assert fleet.post('/api/fleet/v1/takeover', json={'title': 'Evakuace', 'message': 'Ven', 'level': 'nope'}).status_code == 200
    items = local.get('/api/player/playlist-expanded').json()
    assert [(x['id'], x['kind'], x['name']) for x in items] == [(-1, 'takeover', 'Evakuace')]
    cmd = local.get('/api/v6/player/command').json()
    assert (cmd['action'], cmd['item_id']) == ('freeze', -1)
    t = local.get('/api/player/takeover').json()
    assert t['level'] == 'critical' and t['message'] == 'Ven'
    assert fleet.get('/api/fleet/v1/snapshot').json()['takeover']['title'] == 'Evakuace'
    assert 'takeover.js' in client.get('/takeover').text
    fleet.delete('/api/fleet/v1/takeover')
    assert a in [x['id'] for x in local.get('/api/player/playlist-expanded').json()]
    assert local.get('/api/v6/player/command').json()['action'] == 'unfreeze'
    # with an end: the player's next question ends it
    fleet.post('/api/fleet/v1/takeover', json={'title': 'Krátce', 'until': __import__('time').time() - 1})
    local.get('/api/v6/player/command')
    assert fleet.get('/api/fleet/v1/snapshot').json()['takeover'] is None
    client.delete(f'/api/assets/{a}')


def test_widgets(app_mod, client, fleet, monkeypatch):
    page = client.get('/widgets?type=clock')
    assert page.status_code == 200 and '/static/widgets.js' in page.text and 'https:' in page.headers['Content-Security-Policy']
    monkeypatch.setattr(app_mod, '_fetch_feed', lambda url: 'csv;' + url)
    assert client.get('/api/widgets/feed?url=https://e.com/a.csv').json() == {'text': 'csv;https://e.com/a.csv'}
    # from another computer only with a session of the admin UI
    lan = TestClient(app_mod.app)
    assert lan.get('/api/widgets/feed?url=https://e.com/a.csv').status_code == 401
    monkeypatch.undo()
    assert client.get('/api/widgets/feed?url=file:///etc/passwd').status_code == 400
    assert fleet.post('/api/fleet/v1/assets/web', json={'name': 'W', 'source': 'http://127.0.0.1:8080/widgets?type=clock'}).status_code == 200


def test_layout_and_qr(app_mod, client, local, fleet):
    """Zones next to the playlist (a side panel, a bar at the bottom) and the QR code of the QR widget."""
    assert fleet.put('/api/fleet/v1/player/settings', json={'layout': {'side': {'width': 30}}}).status_code == 400
    r = fleet.put('/api/fleet/v1/player/settings', json={'layout': {'side': {'width': 80, 'position': 'left', 'widget': 'type=clock'},
                                                                    'ticker': {'height': 2, 'widget': 'type=ticker&text=Ahoj'}}})
    assert r.status_code == 200
    lay = local.get('/api/player/layout').json()
    assert lay == {'side': {'width': 40, 'widget': 'type=clock', 'position': 'left'}, 'ticker': {'height': 5, 'widget': 'type=ticker&text=Ahoj'}}
    assert fleet.get('/api/fleet/v1/snapshot').json()['player_settings']['layout'] == lay
    fleet.put('/api/fleet/v1/player/settings', json={'layout': {}})
    assert local.get('/api/player/layout').json() == {}
    svg = client.get('/api/widgets/qr?text=https://example.com')
    assert svg.status_code == 200 and svg.headers['content-type'].startswith('image/svg') and b'<svg' in svg.content


@pytest.fixture
def api_stub():
    """A small JSON API on 127.0.0.1 that records what the watcher sends and answers with the next prepared body."""
    import http.server
    import threading
    seen, answers = [], []

    class Handler(http.server.BaseHTTPRequestHandler):
        def _answer(self):
            length = int(self.headers.get('Content-Length') or 0)
            seen.append({'method': self.command, 'path': self.path, 'headers': dict(self.headers),
                         'body': self.rfile.read(length).decode() if length else ''})
            body = json.dumps(answers.pop(0) if answers else []).encode()
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        do_GET = do_POST = do_PUT = do_PATCH = _answer

        def log_message(self, *args):
            pass
    server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f'http://127.0.0.1:{server.server_port}', seen, answers
    server.shutdown()


def test_watcher_with_any_request(client, fleet, api_stub):
    """Watchers send any request: method, a body with {{secret}}, more headers; JSON-RPC errors and level mapping."""
    url, seen, answers = api_stub
    body = '{"jsonrpc": "2.0", "method": "problem.get", "params": {"groupids": ["7"]}, "auth": "{{secret}}", "id": 1}'
    w = {'name': 'Zabbix', 'url': url + '/api_jsonrpc.php', 'method': 'POST', 'body': body, 'content_type': 'application/json-rpc',
         'headers': 'X-Tenant: brno\nX-Time: {{now}}', 'auth_type': 'template', 'secret': 'to"ken', 'list_path': 'result',
         'id_field': 'eventid', 'title_template': '{name}', 'level_field': 'severity',
         'level_map': '5=critical, 4=critical, 3=warning, 2=warning'}
    answers.append({'jsonrpc': '2.0', 'result': [{'eventid': '11', 'name': 'Disk full', 'severity': '4'},
                                                 {'eventid': '12', 'name': 'Ping slow', 'severity': '2'},
                                                 {'eventid': '13', 'name': 'Info', 'severity': '1'}], 'id': 1})
    r = client.post('/api/notify/watchers/preview', json=w)
    assert r.status_code == 200, r.text
    assert [(x['title'], x['level']) for x in r.json()['samples']] == [('Disk full', 'critical'), ('Ping slow', 'warning'), ('Info', 'info')]
    sent = seen[-1]
    assert sent['method'] == 'POST' and sent['path'] == '/api_jsonrpc.php'
    assert sent['headers']['Content-Type'] == 'application/json-rpc' and sent['headers']['X-Tenant'] == 'brno'
    assert sent['headers']['X-Time'].isdigit() and 'Authorization' not in sent['headers']
    assert json.loads(sent['body'])['auth'] == 'to"ken'   # JSON-escaped, the body stays valid JSON
    # an API error inside HTTP 200 is shown as such (Zabbix: wrong token)
    answers.append({'jsonrpc': '2.0', 'error': {'code': -32602, 'message': 'Invalid params.', 'data': 'Not authorized.'}, 'id': 1})
    r = client.post('/api/notify/watchers/preview', json=w)
    assert r.status_code == 400 and 'Invalid params. – Not authorized.' in r.json()['detail']
    # bearer token (Zabbix 6.4+) and a plain GET keep working as before
    answers.append([{'id': 1}])
    assert client.post('/api/notify/watchers/preview', json={'name': 'G', 'url': url + '/items', 'auth_type': 'bearer', 'secret': 'abc'}).status_code == 200
    assert seen[-1]['method'] == 'GET' and seen[-1]['headers']['Authorization'] == 'Bearer abc' and seen[-1]['body'] == ''
    # bad input is refused before saving
    assert client.post('/api/notify/watchers', json={**w, 'method': 'DELETE'}).status_code == 400
    assert client.post('/api/notify/watchers', json={**w, 'headers': 'no colon here'}).status_code == 400
    assert client.post('/api/notify/watchers', json={**w, 'level_map': '5=fatal'}).status_code == 400
    # saved: the request is part of the watcher; a different body starts it again
    wid = client.post('/api/notify/watchers', json=w).json()['id']
    saved = next(x for x in client.get('/api/notify/watchers').json() if x['id'] == wid)
    assert saved['method'] == 'POST' and saved['body'] == body and saved['level_map'].startswith('5=critical') and 'secret' not in saved
    assert client.put(f'/api/notify/watchers/{wid}', json={'body': body.replace('"7"', '"8"')}).json()['reset'] is True
    assert client.put(f'/api/notify/watchers/{wid}', json={'title_template': '{name}!'}).json()['reset'] is False
    # Fleet learns from this endpoint that the node has it
    opts = fleet.get('/api/fleet/v1/notify/watchers/options').json()
    assert opts['methods'] == ['GET', 'POST', 'PUT', 'PATCH'] and 'template' in opts['auth'] and 'secret' in opts['placeholders']
    client.delete(f'/api/notify/watchers/{wid}')


def test_reload_command(client, local, fleet):
    """The page on the screen loaded again: from the admin UI and from Fleet."""
    cid = client.post('/api/v6/player/control', json={'action': 'reload'}).json()['command_id']
    assert local.get('/api/v6/player/command').json()['action'] == 'reload'
    r = fleet.post('/api/fleet/v1/player/reload').json()
    assert r['ok'] and r['command_id'] == cid + 1
    assert fleet.post('/api/fleet/v1/control', json={'action': 'reload'}).status_code == 200


def test_scroll_and_multi_view(client, local, fleet):
    """Where a website starts, several things on one screen, and the live scrolling commands."""
    web = client.post('/api/v9/assets/web', json={'name': 'Long', 'source': 'https://e.com/long', 'duration': 30}).json()['id']
    assert client.put(f'/api/assets/{web}/scroll', json={'y': 1200}).json()['y'] == 1200
    assert client.put(f'/api/assets/{web}/scroll', json={'y': -5}).status_code == 400
    item = next(x for x in local.get('/api/player/playlist-expanded').json() if x['id'] == web)
    assert item['scroll_y'] == 1200
    # 2 to 4 cells, websites or the node's widgets
    assert client.post('/api/assets/multi', json={'name': 'M', 'layout': '2', 'cells': [{'source': 'https://a.e.com'}]}).status_code == 400
    assert client.post('/api/assets/multi', json={'name': 'M', 'layout': '9', 'cells': []}).status_code == 400
    assert client.post('/api/assets/multi', json={'name': 'M', 'layout': '2', 'cells': [{'source': 'ftp://x'}, {'source': 'https://b.e.com'}]}).status_code == 400
    mid = client.post('/api/assets/multi', json={'name': 'M', 'layout': '2', 'duration': 40, 'cells': [
        {'source': 'https://a.e.com', 'dark': 'force', 'scale': 1.5}, {'source': 'caracal-widget:type=clock'}]}).json()['id']
    multi = next(x for x in local.get('/api/player/playlist-expanded').json() if x['id'] == mid)
    assert multi['kind'] == 'multi' and multi['layout'] == '2' and multi['duration'] == 40
    assert multi['cells'][0]['dark'] == 'force' and multi['cells'][0]['scale'] == 1.5 and multi['cells'][1]['dark'] == 'off'
    assert client.put(f'/api/assets/{mid}/scroll', json={'cell': 0, 'y': 300}).json()['y'] == 300
    assert client.put(f'/api/assets/{mid}/scroll', json={'cell': 7, 'y': 300}).status_code == 400
    assert json.loads(next(a for a in client.get('/api/assets').json() if a['id'] == mid)['source'])['cells'][0]['scroll_y'] == 300
    # an edit keeps what it does not send
    assert client.put(f'/api/assets/multi/{mid}', json={'name': 'M2'}).status_code == 200
    stored = next(a for a in client.get('/api/assets').json() if a['id'] == mid)
    assert stored['name'] == 'M2' and json.loads(stored['source'])['layout'] == '2'
    # the same from CARACAL Fleet
    fid = fleet.post('/api/fleet/v1/assets/multi', json={'name': 'F', 'layout': '2v', 'cells': [{'source': 'https://a.e.com'}, {'source': 'https://b.e.com'}]}).json()['id']
    assert fleet.put(f'/api/fleet/v1/assets/{fid}/scroll', json={'cell': 1, 'y': 50}).json()['y'] == 50
    assert fleet.put(f'/api/fleet/v1/assets/multi/{fid}', json={'layout': '2'}).status_code == 200
    # scrolling live: the player gets dy / y and the cell, and reports where it is
    client.post('/api/v6/player/control', json={'action': 'scroll', 'dy': 400, 'cell': 1})
    cmd = local.get('/api/v6/player/command').json()
    assert cmd['action'] == 'scroll' and cmd['extra']['dy'] == 400 and cmd['extra']['cell'] == 1
    fleet.post('/api/fleet/v1/control', json={'action': 'scroll_to', 'y': 0})
    assert local.get('/api/v6/player/command').json()['action'] == 'scroll_to'
    local.post('/api/v2/player/heartbeat', json={'current_id': web, 'current_name': 'Long', 'scroll': {'item_id': web, 'cell': 0, 'x': 0, 'y': 900, 'max': 4000}})
    assert client.get('/api/v2/player/status').json()['scroll']['y'] == 900
    assert fleet.get('/api/fleet/v1/snapshot').json()['player']['scroll']['max'] == 4000
    for a in (web, mid, fid):
        client.delete(f'/api/assets/{a}')


def test_screen_power(client, local, fleet):
    """The screen off and on: the wish is kept, the player gets it with its commands and reports what it could do."""
    assert local.get('/api/v6/player/command').json()['screen'] == 'on'
    assert client.put('/api/player/screen', json={'state': 'dim'}).status_code == 400
    assert client.put('/api/player/screen', json={'state': 'off'}).json()['state'] == 'off'
    assert local.get('/api/v6/player/command').json()['screen'] == 'off'
    local.post('/api/v2/player/heartbeat', json={'current_id': None, 'current_name': '', 'screen': {'state': 'off', 'picture': 'off', 'cec': 'ok', 'tv': 'standby'}})
    st = client.get('/api/v2/player/status').json()
    assert st['screen_power'] == 'off' and st['screen']['tv'] == 'standby'
    snap = fleet.get('/api/fleet/v1/snapshot').json()['player']
    assert snap['screen_power'] == 'off' and snap['screen']['cec'] == 'ok'
    assert fleet.put('/api/fleet/v1/player/screen', json={'state': 'on'}).json()['state'] == 'on'
    assert local.get('/api/v6/player/command').json()['screen'] == 'on'
    assert TestClient(client.app).put('/api/player/screen', json={'state': 'off'}).status_code == 401   # not signed in


def test_cast(app_mod, client, local, fleet):
    """A cast holds the screen with a lease: renewed by its session, ended by the service, the administration,
    CARACAL Fleet, an emergency message or a lease that ran out. Only critical notifications come on the screen
    (or none, or all: the notification settings)."""
    import time
    assert TestClient(client.app).put('/api/player/cast', json={}).status_code == 403   # not from this device
    assert local.get('/api/player/cast').json() == {}
    assert local.get('/api/v6/player/command').json()['cast'] is None
    r = local.put('/api/player/cast', json={'who': 'Michal', 'source': 'moonlight', 'lease': 9999}).json()
    session = r['session']
    assert r['until'] - time.time() <= 121   # the lease is capped
    assert local.get('/api/v6/player/command').json()['cast']['who'] == 'Michal'
    assert 'session' not in local.get('/api/player/cast').json()
    assert client.get('/api/v2/player/status').json()['cast']['source'] == 'moonlight'
    assert fleet.get('/api/fleet/v1/snapshot').json()['cast']['who'] == 'Michal'
    # someone else is refused while it runs; the session renews it
    busy = local.put('/api/player/cast', json={'who': 'Eva'})
    assert busy.status_code == 409 and busy.json()['detail']['who'] == 'Michal'
    assert local.put('/api/player/cast', json={'session': session, 'lease': 10}).status_code == 200
    assert local.put('/api/player/cast', json={'session': 'wrong'}).status_code == 410
    # only critical notifications during a cast
    client.post('/api/notify/clear', json={})
    token = client.post('/api/notify/tokens', json={'name': 'cast-test'}).json()['token']
    for level in ('info', 'critical'):
        assert client.post('/api/notify/v1', json={'title': level, 'level': level}, headers={'Authorization': f'Bearer {token}'}).status_code in (200, 202)
    shown = local.get('/api/notify/overlay').json()
    assert shown['cast'] is True and shown['current']['level'] == 'critical'
    # the settings can hide all of them during a cast (even critical ones, e.g. sent for every new ticket)...
    assert client.put('/api/notify/settings', json={'cast': 'bad'}).status_code == 400
    assert client.put('/api/notify/settings', json={'cast': 'none'}).status_code == 200
    assert client.get('/api/notify/settings').json()['cast'] == 'none'
    assert local.get('/api/notify/overlay').json()['current'] is None   # the one on the screen goes too
    client.post('/api/notify/clear', json={})
    assert client.post('/api/notify/v1', json={'title': 'ticket', 'level': 'critical'}, headers={'Authorization': f'Bearer {token}'}).status_code in (200, 202)
    shown = local.get('/api/notify/overlay').json()
    assert shown['current'] is None and shown['waiting'] == 1   # it waits for the end of the cast
    # ...or show all of them
    client.put('/api/notify/settings', json={'cast': 'all'})
    client.post('/api/notify/clear', json={})
    client.post('/api/notify/v1', json={'title': 'info', 'level': 'info'}, headers={'Authorization': f'Bearer {token}'})
    assert local.get('/api/notify/overlay').json()['current']['level'] == 'info'
    client.put('/api/notify/settings', json={'cast': 'critical'})
    # the administration ends it: the service learns it at its next renewal
    assert TestClient(client.app).delete('/api/v6/player/cast').status_code == 401
    assert client.delete('/api/v6/player/cast').json()['ended'] is True
    assert local.put('/api/player/cast', json={'session': session}).status_code == 410
    # the service ends its own cast, never one started after its own ended; CARACAL Fleet ends one
    a = local.put('/api/player/cast', json={'who': 'A'}).json()['session']
    assert local.delete('/api/player/cast', params={'session': 'old'}).json()['ended'] is False
    assert local.get('/api/player/cast').json()['who'] == 'A'
    assert local.delete('/api/player/cast', params={'session': a}).json()['ended'] is True
    local.put('/api/player/cast', json={'who': 'B'})
    assert fleet.delete('/api/fleet/v1/player/cast').json()['ended'] is True
    # a lease that ran out
    s2 = local.put('/api/player/cast', json={'who': 'C', 'lease': 5}).json()['session']
    c = json.loads(app_mod._CAST_FILE.read_text())
    c['until'] = time.time() - 1
    app_mod._CAST_FILE.write_text(json.dumps(c))
    assert local.get('/api/v6/player/command').json()['cast'] is None
    assert local.put('/api/player/cast', json={'session': s2}).status_code == 410
    # an emergency message wins over a cast and refuses new ones
    local.put('/api/player/cast', json={'who': 'D'})
    fleet.post('/api/fleet/v1/takeover', json={'title': 'Evakuace'})
    assert local.get('/api/v6/player/command').json()['cast'] is None
    assert local.put('/api/player/cast', json={'who': 'E'}).status_code == 409
    fleet.delete('/api/fleet/v1/takeover')
    assert local.put('/api/player/cast', json={'who': 'F'}).status_code == 200
    local.delete('/api/player/cast')
