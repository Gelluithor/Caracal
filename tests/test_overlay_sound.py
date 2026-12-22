"""The sound of a notification and the reading after it (player/overlay.py), with a pretended aplay."""
import io
import os
import queue
import stat
import subprocess
import threading
import time
import urllib.error
import urllib.request
import wave
from pathlib import Path

import pytest

SOURCE = (Path(__file__).parents[1] / 'player' / 'overlay.py').read_text(encoding='utf-8')


def wav(seconds):
    out = io.BytesIO()
    with wave.open(out, 'wb') as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(8000)
        w.writeframes(b'\x10\x10' * int(8000 * seconds))
    return out.getvalue()


@pytest.fixture
def overlay(tmp_path, monkeypatch):
    """The sound part of the overlay (all of it needs a screen); aplay does what the test writes into its script."""
    def make(script):
        tool = tmp_path / 'aplay'
        tool.write_text(f'#!/bin/sh\nfor f; do :; done\nn=$(basename "$f")\nlog={tmp_path}/log\n{script}\n')
        tool.chmod(tool.stat().st_mode | stat.S_IEXEC)
        monkeypatch.setenv('PATH', f'{tmp_path}:{os.environ["PATH"]}')

        def local_get(url, timeout):
            if not url.endswith('part=0'):
                raise urllib.error.HTTPError(url, 404, '', None, None)
            return io.BytesIO(wav(.2))
        ns = {'Path': Path, 'os': os, 'subprocess': subprocess, 'threading': threading, 'queue': queue, 'time': time,
              'urllib': urllib, 'ENV': dict(os.environ), 'CARACAL_BASE': '', 'local_get': local_get}
        part = SOURCE[SOURCE.index('# Notification sounds:'):SOURCE.index('\ndef local_post(')]
        exec(compile(part, 'overlay.py', 'exec'), ns)
        ns['SOUND_DIR'] = tmp_path / 'sounds'
        ns['log'] = lambda: (tmp_path / 'log').read_text().split() if (tmp_path / 'log').exists() else []
        return ns
    return make


def heard(ns, name, seconds):
    end = time.time() + seconds
    while time.time() < end:
        if name in ns['log']():
            return True
        time.sleep(.05)
    return False


def test_reads_after_the_chime(overlay):
    ns = overlay('echo "$n" >> $log')
    ns['play_sound']('info', 70, '', speak=1)
    assert heard(ns, 'speech-0.wav', 5)
    assert ns['log']() == ['info-70-s48.wav', 'speech-0.wav']


def test_reads_after_a_sound_of_fifteen_seconds(overlay, tmp_path):
    # uploaded sounds are cut to 15 s: playing one takes a little longer than that
    ns = overlay('case "$n" in long*) sleep 15.3;; esac; echo "$n" >> $log')
    (tmp_path / 'long.wav').write_bytes(wav(15))
    ns['custom_sound_file'] = lambda *a: tmp_path / 'long.wav'
    ns['play_sound']('info', 70, '', custom='x', speak=1)
    assert heard(ns, 'speech-0.wav', 20)
    assert ns['log']() == ['long.wav', 'speech-0.wav']


@pytest.mark.parametrize('device', ['', 'hdmi:CARD=vc4hdmi0'])
def test_reads_after_an_output_that_hangs(overlay, device):
    # the sound was heard, but aplay does not end; it is not played again on another output either
    ns = overlay('echo "$n" >> $log; case "$n" in info*) exec sleep 60;; esac')
    ns['play_sound']('info', 70, device, speak=1)
    assert heard(ns, 'speech-0.wav', 9)
    assert ns['log']() == ['info-70-s48.wav', 'speech-0.wav']


@pytest.mark.parametrize('device', ['', 'hdmi:CARD=vc4hdmi0'])
def test_reads_when_the_output_is_busy_for_a_moment(overlay, device):
    ns = overlay('case "$n" in speech*) [ -e $log.busy ] || { touch $log.busy; echo "audio open error: Device or resource busy" >&2; exit 1; };; esac; echo "$n" >> $log')
    ns['play_sound']('info', 70, device, speak=1)
    assert heard(ns, 'speech-0.wav', 6)
