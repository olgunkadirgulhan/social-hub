"""Yerelde (Mac) hesap bağlama — tarayıcıda hesaba giriş yapılır, token şifreli olarak tokens.enc'e yazılır ve push edilir.

  python connect.py ig <slug>     Instagram hesabını bağla (tarayıcıda o hesapla giriş → İzin ver)
  python connect.py fb <slug>      Facebook ile bağla (Fenek Social uygulaması, yapılandırma 'social'): sayfaya bağlı Instagram hesabı, süresiz sayfa token'ı
  python connect.py igpaste <slug>  Meta panelinde "Generate token" ile alınan token panodan (pbpaste) okunur — yönlendirme sayfası gerekmez
  python connect.py tt <slug>     TikTok hesabını bağla
  python connect.py status        bağlı hesaplar
Uygulama bilgileri: ~/Documents/Fenek-Gizli/social/apps.json (ig_app_id, ig_app_secret, tt_client_key, tt_client_secret).
Yönlendirme: https://olgunkadirgulhan.github.io/oauth/ → http://localhost:8787/cb (sayfa kodu buraya iletir).
"""
import hashlib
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
TT_REDIRECT = f'http://localhost:{PORT}/cb'   # TikTok Login Kit for Desktop: localhost + PKCE (hex SHA256)


def wait_code(url, state, browser=None):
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
    subprocess.run(['open', '-a', browser, url]) if browser else webbrowser.open(url)
    print('Tarayıcıda giriş yap ve izin ver… (bekleniyor)')
    while 'code' not in got and 'error' not in got:
        srv.handle_request()
    if got.get('state') != state or 'code' not in got:
        sys.exit(f"olmadı: {got.get('error_description') or got.get('error') or 'state uyuşmadı'}")
    return got['code'].split('#')[0]


def git_push(msg):   # önce kaydet, sonra çek: kaydedilmemiş tokens.enc varken rebase çalışmaz
    subprocess.run(['git', 'add', 'tokens.enc'], cwd=ROOT, check=True)
    subprocess.run(['git', 'commit', '-qm', msg], cwd=ROOT, check=True)
    subprocess.run(['git', 'pull', '-q', '--rebase'], cwd=ROOT, check=True)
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
    plat, slug = cmd, (sys.argv[2] if len(sys.argv) > 2 else 'fenek')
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
    elif plat == 'fb':
        # 2026-11-10: yeni Meta uygulamalarında Instagram girişi kapalı; Facebook girişi (Login for Business, user token yapılandırması)
        # → uzun ömürlü kullanıcı token'ı → sayfa token'ı (süresi dolmaz) + sayfaya bağlı Instagram iş hesabı. Uygulama geliştirme modunda kalır.
        G, V, redir = 'https://graph.facebook.com', ig.VER, f'http://localhost:{PORT}/'
        url = 'https://www.facebook.com/v21.0/dialog/oauth?' + urllib.parse.urlencode({
            'client_id': app['fb_app_id'], 'config_id': app.get('fb_config_id', '1133254489402524'), 'redirect_uri': redir,
            'response_type': 'code', 'state': state})
        code = wait_code(url, state, browser='Google Chrome')
        short = ig._ok(requests.get(f'{G}/{V}/oauth/access_token', timeout=30, params={
            'client_id': app['fb_app_id'], 'client_secret': app['fb_app_secret'], 'redirect_uri': redir, 'code': code}))['access_token']
        long = ig._ok(requests.get(f'{G}/{V}/oauth/access_token', timeout=30, params={
            'grant_type': 'fb_exchange_token', 'client_id': app['fb_app_id'], 'client_secret': app['fb_app_secret'],
            'fb_exchange_token': short}))['access_token']
        pages = ig._ok(requests.get(f'{G}/{V}/me/accounts', timeout=30, params={
            'fields': 'name,access_token,instagram_business_account{id,username}', 'access_token': long}))['data']
        if not pages:   # Login for Business: seçilen sayfalar granular_scopes'ta; me/accounts boş kalabilir
            dbg = ig._ok(requests.get(f'{G}/{V}/debug_token', timeout=30, params={
                'input_token': long, 'access_token': f"{app['fb_app_id']}|{app['fb_app_secret']}"}))['data']
            me = ig._ok(requests.get(f'{G}/{V}/me', timeout=30, params={'fields': 'name', 'access_token': long}))
            print('Facebook hesabı:', me.get('name'), '| izinler:', ', '.join(g['scope'] + ('(' + str(len(g.get('target_ids', []))) + ')' if 'target_ids' in g else '') for g in dbg.get('granular_scopes', [])))
            ids = {t for g in dbg.get('granular_scopes', []) if g['scope'] in ('pages_show_list', 'pages_read_engagement') for t in g.get('target_ids', [])}
            for pid in ids:
                pg = requests.get(f'{G}/{V}/{pid}', timeout=30, params={'fields': 'name,access_token,instagram_business_account{id,username}', 'access_token': long}).json()
                if 'name' in pg: pages.append(pg)
        want = sys.argv[3].lstrip('@') if len(sys.argv) > 3 else None
        pick = [p for p in pages if p.get('instagram_business_account') and (not want or want in (p['instagram_business_account'].get('username'), p['name']))]
        if not pick:
            sys.exit('Instagram hesabı bağlı sayfa bulunamadı: ' + ', '.join(f"{p['name']} (@{(p.get('instagram_business_account') or {}).get('username', '—')})" for p in pages))
        p = pick[0]; acct = p['instagram_business_account']
        old = data['ig'].get(slug, {})
        data['ig'][slug] = {'api': 'fb', 'token': p['access_token'], 'user_id': acct['id'], 'username': acct['username'], 'page': p['name'],
                            'refreshed': now, 'since': old.get('since', now),
                            'user_token': long, 'user_token_at': now}   # 12-10: reklam OKUMA (ads.py, ads_read); ~60 gün geçerli
        print(f"✓ Instagram @{acct['username']} (sayfa: {p['name']}) → {slug}")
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
    elif plat == 'telegram':   # bot token panodan okunur, ekrana yazılmaz; sohbet kimliği getUpdates'ten
        import time
        tok = subprocess.run(['pbpaste'], capture_output=True, text=True).stdout.strip()
        subprocess.run(['pbcopy'], input='', text=True)
        me = requests.get(f'https://api.telegram.org/bot{tok}/getMe', timeout=20).json()
        if not me.get('ok'):
            sys.exit('panodaki şey bot token değil (BotFather → /mybots → bot → API Token → kopyala)')
        print(f"bot @{me['result']['username']} — Telegram'da bu bota bir mesaj yaz (ör. merhaba)… (bekleniyor)")
        chat = None
        for _ in range(60):
            for u in requests.get(f'https://api.telegram.org/bot{tok}/getUpdates', timeout=20).json().get('result', []):
                m = u.get('message') or u.get('channel_post') or {}
                chat = (m.get('chat') or {}).get('id') or chat
            if chat:
                break
            time.sleep(3)
        if not chat:
            sys.exit('mesaj gelmedi; bota yazıp tekrar dene')
        for k, v in (('TELEGRAM_BOT_TOKEN', tok), ('TELEGRAM_CHAT_ID', str(chat))):
            subprocess.run(['gh', 'secret', 'set', k, '-R', 'olgunkadirgulhan/social-hub'], input=v, text=True, check=True)
        requests.post(f'https://api.telegram.org/bot{tok}/sendMessage', timeout=20,
                      data={'chat_id': chat, 'text': '✅ Instagram/TikTok bildirimleri bağlandı.'})
        print('✓ Telegram bağlandı (social-hub)')
        return
    elif plat == 'tt':
        verifier = rnd.token_urlsafe(48)
        url = 'https://www.tiktok.com/v2/auth/authorize/?' + urllib.parse.urlencode({
            'client_key': app['tt_client_key'], 'scope': TT_SCOPES, 'response_type': 'code', 'redirect_uri': TT_REDIRECT,
            'state': state, 'disable_auto_auth': '1', 'code_challenge': hashlib.sha256(verifier.encode()).hexdigest(),
            'code_challenge_method': 'S256'})
        code = wait_code(url, state, 'Google Chrome')
        acc = tt.token(app, code=code, grant_type='authorization_code', redirect_uri=TT_REDIRECT, code_verifier=verifier)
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
