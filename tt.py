"""TikTok Content Posting API. mode 'inbox': video hesabın TikTok bildirimlerine taslak düşer (açıklama yapıştırılıp
Paylaş'a basılır; denetim gerekmez). mode 'direct': doğrudan paylaşım (TikTok denetimi geçene kadar sadece 'yalnızca ben')."""
import time

import requests

API = 'https://open.tiktokapis.com/v2'
LAST_LEVEL = ''   # son doğrudan gönderinin gizlilik düzeyi (denetim öncesi SELF_ONLY)


def _post(path, tok, body):
    r = requests.post(API + path, json=body, timeout=60,
                      headers={'Authorization': f'Bearer {tok}', 'Content-Type': 'application/json; charset=UTF-8'})
    try:
        j = r.json()
    except ValueError:
        j = {}
    err = j.get('error') or {}
    if not r.ok or err.get('code') not in (None, 'ok'):
        raise RuntimeError(f"TikTok {r.status_code}: {err.get('code')} {err.get('message') or r.text[:300]}")
    return j.get('data') or {}


def token(app, **form):
    r = requests.post(f'{API}/oauth/token/', timeout=30, headers={'Content-Type': 'application/x-www-form-urlencoded'},
                      data={'client_key': app['tt_client_key'], 'client_secret': app['tt_client_secret'], **form})
    j = r.json()
    if not r.ok or 'access_token' not in j:
        raise RuntimeError(f"TikTok token: {j.get('error')} {j.get('error_description')}")
    return {'access': j['access_token'], 'refresh': j['refresh_token'], 'open_id': j['open_id'],
            'expires': int(time.time()) + int(j['expires_in']), 'scope': j.get('scope', '')}


def refresh(app, acc):
    return token(app, grant_type='refresh_token', refresh_token=acc['refresh'])


def post(acc, mp4, caption, mode='inbox'):
    tok, size = acc['access'], len(mp4)
    chunk = size if size <= 64_000_000 else 10_000_000       # 64 MB altı tek parça; üstü 10 MB parçalar (son parça artanı alır)
    n = max(1, size // chunk)
    src = {'source': 'FILE_UPLOAD', 'video_size': size, 'chunk_size': chunk, 'total_chunk_count': n}
    if mode == 'direct':
        info = _post('/post/publish/creator_info/query/', tok, {})
        levels = info.get('privacy_level_options') or ['SELF_ONLY']
        level = 'PUBLIC_TO_EVERYONE' if 'PUBLIC_TO_EVERYONE' in levels else levels[0]
        global LAST_LEVEL
        LAST_LEVEL = level
        d = _post('/post/publish/video/init/', tok, {'source_info': src, 'post_info': {
            'title': caption[:2200], 'privacy_level': level, 'disable_comment': False, 'disable_duet': False,
            'disable_stitch': False, 'is_aigc': True}})
    else:
        d = _post('/post/publish/inbox/video/init/', tok, {'source_info': src})
    for i in range(n):
        a = i * chunk
        b = size if i == n - 1 else a + chunk
        r = requests.put(d['upload_url'], data=mp4[a:b], timeout=900,
                         headers={'Content-Type': 'video/mp4', 'Content-Range': f'bytes {a}-{b - 1}/{size}'})
        if r.status_code not in (200, 201, 206):
            raise RuntimeError(f'TikTok yükleme {r.status_code}: {r.text[:300]}')
    return d['publish_id']


def status(acc, publish_id):
    return _post('/post/publish/status/fetch/', acc['access'], {'publish_id': publish_id})
