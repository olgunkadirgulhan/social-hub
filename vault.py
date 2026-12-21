"""Hesap token'ları: tokens.enc (Fernet, anahtar = SOCIAL_KEY secret'ı / yerelde ~/Documents/Fenek-Gizli/social/key.txt).
Yapı: {'app': {ig_app_id, ig_app_secret, tt_client_key, tt_client_secret},
       'ig': {slug: {token, user_id, username, refreshed, since}}, 'tt': {slug: {access, refresh, open_id, expires, since}}}"""
import json
import os
from pathlib import Path

from cryptography.fernet import Fernet

ROOT = Path(__file__).resolve().parent
ENC = ROOT / 'tokens.enc'
LOCAL_KEY = Path.home() / 'Documents' / 'Fenek-Gizli' / 'social' / 'key.txt'


def key():
    k = os.environ.get('SOCIAL_KEY') or (LOCAL_KEY.read_text().strip() if LOCAL_KEY.exists() else '')
    if not k:
        raise SystemExit('SOCIAL_KEY yok')
    return k.encode()


def load():
    if not ENC.exists():
        return {'app': {}, 'ig': {}, 'tt': {}}
    return json.loads(Fernet(key()).decrypt(ENC.read_bytes()))


def save(data):
    ENC.write_bytes(Fernet(key()).encrypt(json.dumps(data, sort_keys=True).encode()))


def secrets(data):
    """Log'da maskelenecek değerler."""
    out = [v for k, v in data.get('app', {}).items() if 'secret' in k]
    for acc in data.get('ig', {}).values():
        out += [acc.get('token'), acc.get('user_token')]
    for acc in data.get('tt', {}).values():
        out += [acc.get('access'), acc.get('refresh')]
    out.append((data.get('buffer') or {}).get('key'))
    return [s for s in out if s]
