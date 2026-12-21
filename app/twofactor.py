"""Two-factor sign-in with an authenticator app (TOTP, RFC 6238), the same as in CARACAL Fleet: a QR code once, a code at
every sign-in (each one works only once) and ten one-time recovery codes, stored as hashes."""
import base64
import hashlib
import hmac
import io
import secrets
import struct
import time
from urllib.parse import quote, urlencode

import segno

STEP, DIGITS, WINDOW, RECOVERY_CODES = 30, 6, 1, 10


def new_secret():
    return base64.b32encode(secrets.token_bytes(20)).decode().rstrip('=')


def code_at(secret, counter):
    key = base64.b32decode(secret + '=' * (-len(secret) % 8))
    digest = hmac.new(key, struct.pack('>Q', counter), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    return str((struct.unpack('>I', digest[offset:offset + 4])[0] & 0x7FFFFFFF) % 10 ** DIGITS).zfill(DIGITS)


def match(secret, code, last=0, now=None):
    """The time step of a valid code (newer than the last one used), or None."""
    code = ''.join(ch for ch in str(code or '') if ch in '0123456789')
    if len(code) != DIGITS or not secret:
        return None
    step = int((now if now is not None else time.time()) // STEP)
    for counter in range(step - WINDOW, step + WINDOW + 1):
        if counter > (last or 0) and hmac.compare_digest(code_at(secret, counter), code):
            return counter
    return None


def recovery_hash(code):
    return hashlib.sha256(str(code or '').replace('-', '').replace(' ', '').lower().encode()).hexdigest()


def recovery_codes():
    return [f'{secrets.token_hex(3)}-{secrets.token_hex(3)}' for _ in range(RECOVERY_CODES)]


def uri(secret, username, issuer):
    return f'otpauth://totp/{quote(issuer)}:{quote(username)}?' + urlencode({'secret': secret, 'issuer': issuer, 'digits': DIGITS, 'period': STEP})


def qr_svg(text):
    out = io.BytesIO()
    segno.make(text, error='m').save(out, kind='svg', border=4, dark='#000000', light='#ffffff', xmldecl=False, svgns=True, omitsize=True)
    return out.getvalue().decode()
