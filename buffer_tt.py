"""TikTok'u Buffer (ücretsiz plan, 3 kanal) üzerinden OTOMATİK ve herkese açık yayınlar (12-21; kendi TikTok uygulamamız denetimsiz → sadece gizli).
Anahtar: vault data['buffer']['key']. Kanal eşleşmesi: channels.json 'tt_name' = TikTok kullanıcı adı."""
import base64
import threading
import time

import requests

API, UP = 'https://api.buffer.com', 'https://uploads.buffer.com/uploads'
_ch = None
_lock = threading.Lock()


def _q(key, query, var=None):
    r = requests.post(API, headers={'Authorization': f'Bearer {key}'}, json={'query': query, 'variables': var or {}}, timeout=60)
    try:
        j = r.json()
    except ValueError:
        j = {}
    if not r.ok or j.get('errors') or not j.get('data'):
        raise RuntimeError(f"Buffer {r.status_code}: {str(j.get('errors') or r.text)[:300]}")
    return j['data']


def channel(key, name):
    """(kanal id, organizasyon id) ya da None. Liste çalıştırma başına bir kez çekilir."""
    global _ch
    if not key or not name:
        return None
    with _lock:   # kanallar paralel: liste tamamlanmadan başka iş parçacığı yarım liste görmesin
        if _ch is None:
            found = {}
            for o in _q(key, '{account{organizations{id}}}')['account']['organizations']:
                for c in _q(key, 'query($o:OrganizationId!){channels(input:{organizationId:$o}){id name service}}', {'o': o['id']})['channels']:
                    if c['service'] == 'tiktok':
                        found[c['name'].lower()] = (c['id'], o['id'])
            _ch = found
    return _ch.get(name.lower())


def post(key, ch, mp4, caption, ai=True, brand=False, wait=240):
    """Yükle + hemen paylaş. Döner: {id, status, externalLink}. 'error' olursa hata verir; süre dolarsa son durumu döner (tekrar göndermesin)."""
    cid, org = ch
    b = lambda s: base64.b64encode(s.encode()).decode()  # noqa: E731
    r = requests.post(UP, timeout=900, data=mp4, headers={
        'Authorization': f'Bearer {key}', 'Tus-Resumable': '1.0.0', 'Content-Type': 'application/offset+octet-stream',
        'Upload-Length': str(len(mp4)), 'Upload-Metadata': f"filename {b('video.mp4')},organizationId {b(org)}"})
    if r.status_code != 201:
        raise RuntimeError(f'Buffer yükleme {r.status_code}: {r.text[:300]}')
    d = _q(key, """mutation($i:CreatePostInput!){createPost(input:$i){... on PostActionSuccess{post{id status}} ... on MutationError{message}}}""",
           {'i': {'text': caption[:2200], 'channelId': cid, 'schedulingType': 'automatic', 'mode': 'shareNow',
                  'assets': [{'video': {'id': r.json()['id']}}],
                  'metadata': {'tiktok': {'isAiGenerated': ai, 'isBrandOrganic': brand}}}})['createPost']
    if not d.get('post'):
        raise RuntimeError(f"Buffer gönderi: {d.get('message')}")
    p, end = d['post'], time.time() + wait
    while p['status'] not in ('sent', 'error') and time.time() < end:
        time.sleep(40)   # ücretsiz plan: ayda kanal başına 1000 istek
        try:
            p = _q(key, 'query($p:PostId!){post(input:{id:$p}){id status externalLink error{message}}}', {'p': p['id']})['post']
        except Exception as e:  # noqa: BLE001  gönderi oluştu; durum okunamazsa tekrar gönderme
            print(f'Buffer durum okunamadı: {e}')
    if p['status'] == 'error':
        raise RuntimeError(f"TikTok reddetti: {p.get('error')}")
    return p
