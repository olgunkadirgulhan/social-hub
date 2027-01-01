"""Instagram API (Instagram Login): Reels yayını (resumable upload, dosya barındırmaya gerek yok) + ilk yorum + token yenileme."""
import os
import time

import requests

G = 'https://graph.instagram.com'
VER = os.environ.get('IG_GRAPH_VER', 'v24.0')


def _ok(r):
    try:
        j = r.json()
    except ValueError:
        j = {}
    if not r.ok or 'error' in j:
        raise RuntimeError(f'IG {r.status_code}: {str(j.get("error") or r.text)[:400]}')
    return j


def refresh(token):
    """Uzun ömürlü token'ı (60 gün) yeniler; token en az 24 saatlik olmalı."""
    return _ok(requests.get(f'{G}/refresh_access_token', params={'grant_type': 'ig_refresh_token', 'access_token': token},
                            timeout=30))


def base(acc):
    """Facebook girişiyle bağlanan hesaplar (api=fb) graph.facebook.com üzerinden, sayfa token'ı ile çalışır."""
    return 'https://graph.facebook.com' if acc.get('api') == 'fb' else G


def post_reel(acc, mp4, caption, story=False, thumb_ms=None):
    """story=True: aynı video Story olarak (açıklama/sticker yok — API izin vermiyor)."""
    tok, uid, G = acc['token'], acc['user_id'], base(acc)
    for k in range(3):   # 12-10: yeni hesapta rupload geçici 'ProcessingFailedError' verdi → yeni container ile 3 deneme
        cid = _ok(requests.post(f'{G}/{VER}/{uid}/media', timeout=60, data=(
            {'media_type': 'STORIES', 'upload_type': 'resumable', 'access_token': tok} if story else
            {'media_type': 'REELS', 'upload_type': 'resumable', 'caption': caption, 'share_to_feed': 'true',
             **({'thumb_offset': int(thumb_ms)} if thumb_ms else {}), 'access_token': tok})))['id']
        try:
            _ok(requests.post(f'https://rupload.facebook.com/ig-api-upload/{VER}/{cid}', data=mp4, timeout=900,
                              headers={'Authorization': f'OAuth {tok}', 'offset': '0', 'file_size': str(len(mp4))}))
            break
        except RuntimeError as e:
            if k == 2 or 'ProcessingFailed' not in str(e):
                raise
            print(f'yükleme tekrar deneniyor ({k + 1}/3): {e}'); time.sleep(30)
    for _ in range(90):                                      # işleme genelde 30-120 sn
        time.sleep(10)
        st = _ok(requests.get(f'{G}/{VER}/{cid}', params={'fields': 'status_code,status', 'access_token': tok}, timeout=30))
        if st.get('status_code') == 'FINISHED':
            break
        if st.get('status_code') in ('ERROR', 'EXPIRED'):
            raise RuntimeError(f"IG işleme hatası: {st.get('status')}")
    else:
        raise RuntimeError('IG işleme 15 dakikada bitmedi')
    return _ok(requests.post(f'{G}/{VER}/{uid}/media_publish', data={'creation_id': cid, 'access_token': tok},
                             timeout=60))['id']


def _wait(G, cid, tok, tries=60):
    for _ in range(tries):
        st = _ok(requests.get(f'{G}/{VER}/{cid}', params={'fields': 'status_code,status', 'access_token': tok}, timeout=30))
        if st.get('status_code') == 'FINISHED':
            return
        if st.get('status_code') in ('ERROR', 'EXPIRED'):
            raise RuntimeError(f"IG işleme hatası: {st.get('status')}")
        time.sleep(5)
    raise RuntimeError('IG işleme bitmedi')


def post_carousel(acc, image_urls, caption):
    """Kaydırmalı gönderi (2–10 JPEG). Görseller herkese açık URL olmalı (IG sunucusu indirir)."""
    tok, uid, G = acc['token'], acc['user_id'], base(acc)
    kids = []
    for u in image_urls[:10]:
        cid = _ok(requests.post(f'{G}/{VER}/{uid}/media', timeout=60, data={
            'image_url': u, 'is_carousel_item': 'true', 'access_token': tok}))['id']
        _wait(G, cid, tok)
        kids.append(cid)
    pid = _ok(requests.post(f'{G}/{VER}/{uid}/media', timeout=60, data={
        'media_type': 'CAROUSEL', 'children': ','.join(kids), 'caption': caption, 'access_token': tok}))['id']
    _wait(G, pid, tok)
    return _ok(requests.post(f'{G}/{VER}/{uid}/media_publish', data={'creation_id': pid, 'access_token': tok},
                             timeout=60))['id']


def comment(acc, media_id, text):
    return _ok(requests.post(f'{base(acc)}/{VER}/{media_id}/comments', data={'message': text, 'access_token': acc['token']},
                             timeout=30))


def permalink(acc, media_id):
    try:
        return requests.get(f'{base(acc)}/{VER}/{media_id}', params={'fields': 'permalink', 'access_token': acc['token']},
                            timeout=30).json().get('permalink', '')
    except Exception:  # noqa: BLE001
        return ''
