"""Yerelde (Mac) hesap bağlama — tarayıcıda hesaba giriş yapılır, token şifreli olarak tokens.enc'e yazılır ve push edilir.

  python connect.py ig <slug>     Instagram hesabını bağla (tarayıcıda o hesapla giriş → İzin ver)
  python connect.py igpaste <slug>  Meta panelinde "Generate token" ile alınan token panodan (pbpaste) okunur — yönlendirme sayfası gerekmez
  python connect.py tt <slug>     TikTok hesabını bağla
  python connect.py status        bağlı hesaplar
Uygulama bilgileri: ~/Documents/Fenek-Gizli/social/apps.json (ig_app_id, ig_app_secret, tt_client_key, tt_client_secret).
Yönlendirme: https://olgunkadirgulhan.github.io/oauth/ → http://localhost:8787/cb (sayfa kodu buraya iletir).
"""
import http.server
import json
import secrets as rnd
import subprocess
import sys
import urllib.parse
import webbrowser
from datetime import datetime, timezone
from pathlib import Path

import requests

import ig
import tt
import vault

ROOT = Path(__file__).resolve().parent
GIZLI = Path.home() / 'Documents' / 'Fenek-Gizli' / 'social'
REDIRECT = 'https://olgunkadirgulhan.github.io/oauth/'
PORT = 8787
IG_SCOPES = 'instagram_business_basic,instagram_business_content_publish,instagram_business_manage_comments'
TT_SCOPES = 'user.info.basic,video.upload,video.publish'


def wait_code(url, state):
    got = {}

    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            got.update({k: v[0] for k, v in q.items()})
            ok = 'code' in got and got.get('state') == state
            self.send_response(200); self.send_header('Content-Type', 'text/html; charset=utf-8'); self.end_headers()
            self.wfile.write(('<h2>✅ Bağlandı, bu sekmeyi kapatabilirsin.</h2>' if ok else
                              f'<h2>❌ Olmadı: {got.get("error_description") or got.get("error") or "kod yok"}</h2>').encode())

        def log_message(self, *a):
            pass

    srv = http.server.HTTPServer(('127.0.0.1', PORT), H)
    webbrowser.open(url)
    print('Tarayıcıda giriş yap ve izin ver… (bekleniyor)')
    while 'code' not in got and 'error' not in got:
        srv.handle_request()
    if got.get('state') != state or 'code' not in got:
        sys.exit(f"olmadı: {got.get('error_description') or got.get('error') or 'state uyuşmadı'}")
    return got['code'].split('#')[0]


def git_push(msg):
    subprocess.run(['git', 'pull', '-q', '--rebase'], cwd=ROOT, check=True)
    subprocess.run(['git', 'add', 'tokens.enc'], cwd=ROOT, check=True)
    subprocess.run(['git', 'commit', '-qm', msg], cwd=ROOT, check=True)
    subprocess.run(['git', 'push', '-q'], cwd=ROOT, check=True)


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else 'status'
    subprocess.run(['git', 'pull', '-q', '--rebase'], cwd=ROOT)
    data = vault.load()
    data['app'].update(json.loads((GIZLI / 'apps.json').read_text()))
    chans = json.loads((ROOT / 'channels.json').read_text(encoding='utf-8'))
    if cmd == 'status':
        for slug in (k for k in chans if k != '_'):
            i, t = data['ig'].get(slug), data['tt'].get(slug)
            print(f"{slug:8} IG: {'@' + i['username'] if i else '—':24} TikTok: {'@' + t.get('username', '?') if t else '—'}")
        return
    plat, slug = cmd, sys.argv[2]
    assert slug in chans, f'bilinmeyen kanal: {slug}'
    state = rnd.token_urlsafe(16)
    now = datetime.now(timezone.utc).isoformat()
    app = data['app']
    if plat == 'igpaste':
        # Uygulama geliştirme modunda kalır (yalnız kendi hesaplarımız, uygulama incelemesi gerekmez); token 60 gün, publish.py yeniler
        tok = subprocess.run(['pbpaste'], capture_output=True, text=True).stdout.strip()
        if not tok.startswith('IG') or len(tok) < 50:
            sys.exit('Panoda Instagram token yok (IG… ile başlamalı). Meta panelinde Generate token → Copy.')
        me = ig._ok(requests.get(f'{ig.G}/{ig.VER}/me', params={'fields': 'user_id,username,account_type', 'access_token': tok}, timeout=30))
        old = data['ig'].get(slug, {})
        data['ig'][slug] = {'token': tok, 'user_id': me['user_id'], 'username': me['username'], 'refreshed': now, 'since': old.get('since', now)}
        print(f"✓ Instagram @{me['username']} ({me.get('account_type')}) → {slug}")
        subprocess.run(['pbcopy'], input='', text=True)   # token panoda kalmasın
    elif plat == 'ig':
        url = 'https://www.instagram.com/oauth/authorize?' + urllib.parse.urlencode({
            'force_reauth': 'true', 'client_id': app['ig_app_id'], 'redirect_uri': REDIRECT, 'response_type': 'code',
            'scope': IG_SCOPES, 'state': state})
        code = wait_code(url, state)
        r = requests.post('https://api.instagram.com/oauth/access_token', timeout=30, data={
            'client_id': app['ig_app_id'], 'client_secret': app['ig_app_secret'], 'grant_type': 'authorization_code',
            'redirect_uri': REDIRECT, 'code': code}).json()
        if 'access_token' not in r:
            sys.exit(f'token alınamadı: {r}')
        long = requests.get('https://graph.instagram.com/access_token', timeout=30, params={
            'grant_type': 'ig_exchange_token', 'client_secret': app['ig_app_secret'], 'access_token': r['access_token']}).json()
        me = ig._ok(requests.get(f'{ig.G}/{ig.VER}/me', params={'fields': 'user_id,username,account_type',
                                                               'access_token': long['access_token']}, timeout=30))
        old = data['ig'].get(slug, {})
        data['ig'][slug] = {'token': long['access_token'], 'user_id': me['user_id'], 'username': me['username'],
                            'refreshed': now, 'since': old.get('since', now)}
        print(f"✓ Instagram @{me['username']} ({me.get('account_type')}) → {slug}")
    elif plat == 'tt':
        url = 'https://www.tiktok.com/v2/auth/authorize/?' + urllib.parse.urlencode({
            'client_key': app['tt_client_key'], 'scope': TT_SCOPES, 'response_type': 'code', 'redirect_uri': REDIRECT,
            'state': state, 'disable_auto_auth': '1'})
        code = wait_code(url, state)
        acc = tt.token(app, code=code, grant_type='authorization_code', redirect_uri=REDIRECT)
        info = requests.get('https://open.tiktokapis.com/v2/user/info/?fields=open_id,display_name', timeout=30,
                            headers={'Authorization': f"Bearer {acc['access']}"}).json().get('data', {}).get('user', {})
        acc['username'] = info.get('username') or info.get('display_name') or slug
        acc['since'] = data['tt'].get(slug, {}).get('since', now)
        data['tt'][slug] = acc
        print(f"✓ TikTok @{acc['username']} → {slug}")
    else:
        sys.exit(__doc__)
    vault.save(data)
    git_push(f'{plat}: {slug} bağlandı')


if __name__ == '__main__':
    main()
