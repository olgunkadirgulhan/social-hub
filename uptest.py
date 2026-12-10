"""IG yükleme testi (12-10): container + yükleme + işleme durumu; YAYINLAMAZ. Env: SLUG, MP4 (yol)."""
import os, sys, time, requests
import ig, vault
a = vault.load()['ig'][os.environ.get('SLUG', 'english')]; G, t, V = ig.base(a), a['token'], ig.VER
mp4 = open(os.environ['MP4'], 'rb').read()
for k in range(3):
    c = requests.post(f"{G}/{V}/{a['user_id']}/media", timeout=60, data={'media_type': 'REELS', 'upload_type': 'resumable', 'caption': 'test', 'access_token': t}).json()
    print('container', c.get('id'), c.get('error'))
    u = requests.post(f"https://rupload.facebook.com/ig-api-upload/{V}/{c['id']}", data=mp4, timeout=300,
                      headers={'Authorization': f'OAuth {t}', 'offset': '0', 'file_size': str(len(mp4))})
    print('upload', k, u.status_code, u.text[:200])
    if u.ok:
        for _ in range(30):
            time.sleep(10)
            s = requests.get(f"{G}/{V}/{c['id']}", params={'fields': 'status_code,status', 'access_token': t}, timeout=30).json()
            if s.get('status_code') != 'IN_PROGRESS':
                break
        print('işleme', s); sys.exit(0 if s.get('status_code') == 'FINISHED' else 1)
    time.sleep(20)
sys.exit(1)
