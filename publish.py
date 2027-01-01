"""Saatlik: kanal repolarının 'social-*' artifact'larını (video.mp4 + post.json) Instagram Reels ve TikTok'a koyar.

Her kanal = channels.json'da bir slug; hesap token'ları tokens.enc'de (vault.py). Bir hesap için yuva saati
(hours, UTC) geldiyse ve o yuvada gönderi yoksa, son 30 saatin henüz gönderilmemiş en eski videosu gönderilir.
Ilk 7 gün günde 1 gönderi (yeni hesap ısınması). Durum: state.json (commit'lenir).
Env: SOCIAL_KEY, GITHUB_TOKEN, TT_MODE (inbox|direct), ONLY (virgüllü slug), DRY=1, TELEGRAM_BOT_TOKEN/CHAT_ID (ops.).
"""
import io
import json
import os
import re
import sys
import threading
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

import buffer_tt
import captions
import ig
import tt
import vault

ROOT = Path(__file__).resolve().parent
STATE = ROOT / 'state.json'
GH = 'https://api.github.com'
HDR = {'Authorization': f"Bearer {os.environ.get('GITHUB_TOKEN', '')}", 'Accept': 'application/vnd.github+json'}
NOW = datetime.now(timezone.utc)
DRY = os.environ.get('DRY') == '1'
FORCE = os.environ.get('FORCE') == '1'   # elle deneme: yuva saatini beklemeden ONLY kanallarına şimdi gönder


def _quiet():   # kullanıcı isteği (2026-11-12): TR 21:00–09:00 arası Telegram bildirimi sessiz gelsin
    from datetime import datetime, timedelta, timezone
    h = (datetime.now(timezone.utc) + timedelta(hours=3)).hour
    return {'disable_notification': 'true'} if (h >= 21 or h < 9) else {}


def tg(text):
    t, c = os.environ.get('TELEGRAM_BOT_TOKEN'), os.environ.get('TELEGRAM_CHAT_ID')
    if t and c:
        try:
            requests.post(f'https://api.telegram.org/bot{t}/sendMessage', timeout=20,
                          data={'chat_id': c, 'text': text[:4000], 'disable_web_page_preview': 'true', **_quiet()})
        except requests.RequestException:
            pass


PANEL = os.environ.get('SOCIAL_PANEL_URL') or 'https://social.getfenek.com'
PANEL_SECRET = os.environ.get('SOCIAL_PANEL_SECRET')


def queue_tt(ch, slug, post, mp4):
    """TikTok: videoyu onay paneline koyar (TikTok kuralı: her gönderi kullanıcı onayıyla). Döner: {id, url}."""
    r = requests.post(f'{PANEL}/api/queue', headers={'Authorization': f'Bearer {PANEL_SECRET}'}, timeout=300,
                      data={'slug': slug, 'channel': ch['name'], 'title': post.get('title', ''), 'caption': post['tiktok']},
                      files={'video': ('video.mp4', mp4, 'video/mp4')})
    r.raise_for_status()
    return r.json()


def five_tags(caption, tags=None):
    """Instagram: en fazla 5 etiket (fazlası silinir, metin korunur). Kanalın 'tags' listesi varsa açıklamadaki etiketlerin yerine o konur."""
    if tags:
        caption = re.sub(r'[ \t]{2,}', ' ', re.sub(r'#\w+', '', caption)).rstrip() + '\n\n' + ' '.join(tags[:5])
    seen = []
    def keep(m):
        if len(seen) < 5 and m.group(0).lower() not in seen:
            seen.append(m.group(0).lower()); return m.group(0)
        return ''
    return re.sub(r'[ \t]{2,}', ' ', re.sub(r'#\w+', keep, caption)).strip()


def artifacts(repo, workflow, state):
    since = (NOW - timedelta(hours=30)).strftime('%Y-%m-%dT%H:%M:%SZ')
    r = requests.get(f'{GH}/repos/{repo}/actions/artifacts', headers=HDR, params={'per_page': 100}, timeout=30)
    r.raise_for_status()
    out = []
    for a in r.json().get('artifacts', []):
        if not a['name'].startswith('social-') or a['expired'] or a['created_at'] < since:
            continue
        if workflow:                                          # aynı repoda iki kanal (konusan-meyveler TR/EN)
            run = str(a['workflow_run']['id'])
            wf = state['runs'].get(run)
            if wf is None:
                rr = requests.get(f'{GH}/repos/{repo}/actions/runs/{run}', headers=HDR, timeout=30)
                wf = state['runs'][run] = Path(rr.json().get('path', '')).name if rr.ok else ''
            if wf != workflow:
                continue
        a['_repo'] = repo
        out.append(a)
    return sorted(out, key=lambda a: a['created_at'])


_zip = {}


def fetch(a):
    if a['id'] not in _zip:
        z = requests.get(a['archive_download_url'], headers=HDR, timeout=300)
        z.raise_for_status()
        with zipfile.ZipFile(io.BytesIO(z.content)) as zf:
            _zip[a['id']] = {Path(n).name: zf.read(n) for n in zf.namelist()}
    return _zip[a['id']]


def slot_open(ch, acc, plat, slug, state):
    """Şu an açık yuvanın başlangıcı (yoksa None). Yuva saati + 6 saat içinde (GitHub cron saatlik değil, seyrek çalışıyor), o yuvadan sonra gönderi yoksa açık."""
    since = datetime.fromisoformat(acc['since'])
    hours = ch['hours'][:ch.get('warm', 1)] if NOW - since < timedelta(days=7) else ch['hours']   # 12-19 studio: hafta 1 günde 2
    last = state['last'].get(f'{plat}:{slug}')
    for h in hours:
        for day in (0, 1):
            start = (NOW - timedelta(days=day)).replace(hour=h, minute=0, second=0, microsecond=0)
            if start <= NOW < start + timedelta(hours=6) and (not last or datetime.fromisoformat(last) < start):
                return start
    return None


def refresh_all(data):
    changed = False
    for slug, acc in data['ig'].items():
        if acc.get('api') != 'fb' and NOW - datetime.fromisoformat(acc['refreshed']) > timedelta(days=7):   # fb: sayfa token'ı süresiz
            try:
                acc['token'] = ig.refresh(acc['token'])['access_token']
                acc['refreshed'] = NOW.isoformat(); changed = True
                print(f'::add-mask::{acc["token"]}')
            except Exception as e:  # noqa: BLE001
                tg(f'⚠️ Instagram {slug}: token yenilenemedi — {e}')
    for slug, acc in data['tt'].items():
        if acc['expires'] - time.time() < 3600:
            try:
                acc.update(tt.refresh(data['app'], acc)); changed = True
                print(f'::add-mask::{acc["access"]}'); print(f'::add-mask::{acc["refresh"]}')
            except Exception as e:  # noqa: BLE001
                tg(f'⚠️ TikTok {slug}: token yenilenemedi — {e}')
    return changed


def main():
    chans = {k: v for k, v in json.loads((ROOT / 'channels.json').read_text(encoding='utf-8')).items() if k != '_'}
    only = [s for s in os.environ.get('ONLY', '').split(',') if s]
    state = json.loads(STATE.read_text(encoding='utf-8')) if STATE.exists() else {}
    for k in ('posted', 'last', 'runs', 'fails'):
        state.setdefault(k, {})
    data = vault.load()
    if os.environ.get('GITHUB_ACTIONS'):   # yerelde token ekrana basılmasın (12-10)
        for s in vault.secrets(data):
            print(f'::add-mask::{s}')
    dirty = refresh_all(data)
    tt_mode = os.environ.get('TT_MODE') or 'inbox'
    fmt_lock = threading.Lock()

    def one(slug, ch):   # 12-23: kanallar paralel — IG/Buffer işleme beklemesi sırayla olunca Actions dakikasını yiyordu
        if only and slug not in only:
            return
        accs = {p: data[p][slug] for p in ('ig', 'tt') if slug in data[p] and (not os.environ.get('PLAT') or p == os.environ['PLAT'])}
        if 'tt' not in accs and ch.get('tt_since') and os.environ.get('PLAT') != 'ig':   # sadece Buffer'da bağlı TikTok (12-21 abc)
            try:
                if buffer_tt.channel((data.get('buffer') or {}).get('key'), ch.get('tt_name')):
                    accs['tt'] = {'since': ch['tt_since'], 'username': ch['tt_name']}
            except Exception as e:  # noqa: BLE001
                print(f'{slug}: Buffer kanalı okunamadı {e}')
        due = {p: s for p, acc in accs.items() if (s := slot_open(ch, acc, p, slug, state) or (FORCE and only and NOW))}
        if not due:
            return
        for plat in due:
            # yuvaya özel kaynak (12-02 fenek: 09 UTC İngilizce ig-en, 17 UTC Türkçe Almanca videos.yml)
            wf = (ch.get('slot_wf') or {}).get(str(due[plat].hour), ch.get('workflow')) if isinstance(due[plat], datetime) else ch.get('workflow')
            if plat == 'tt' and ch.get('tt_workflow'):
                wf = ch['tt_workflow']                        # TikTok'a yalnız bu kaynak (2027-01-01 fenek: cümle ~190, yazılı serisi ~60 izlenme)
            try:   # liste = tercih sırası (fenek 17 UTC: önce ig-tr karakter/cümle, o gün yoksa eski videos.yml)
                # 'sahip/repo:workflow' = başka repodan kaynak (12-20 studio 22 UTC: faceless-lab Short'u, yoksa ig-studio)
                arts = []
                for w in (wf if isinstance(wf, list) else [wf]):
                    try:   # bir kaynak okunamazsa (özel repo vb.) diğerine geç
                        arts += artifacts(*(w.rsplit(':', 1) if w and ':' in w else (ch['repo'], w)), state)
                    except Exception as e:  # noqa: BLE001
                        print(f'{slug}: {w} okunamadı: {e}')
            except Exception as e:  # noqa: BLE001
                print(f'{slug}: artifact listesi alınamadı: {e}'); continue
            for a in arts:
                key = f"{plat}:{a.get('_repo', ch['repo'])}#{a['id']}"
                if key in state['posted'] or state['fails'].get(key, 0) >= 3:
                    continue
                try:
                    files = fetch(a)
                    post = json.loads(files['post.json'])
                except Exception as e:  # noqa: BLE001
                    print(f'{key}: indirilemedi {e}'); continue
                if ch.get('no_repeat') and any(k.startswith(f'{plat}:') and v.get('title') == post.get('title') for k, v in list(state['posted'].items())):
                    continue                                  # aynı banka videosu son 10 günde paylaşıldı (12-21 studio)
                if plat == 'ig' or post.get('tiktok'):
                    captions.enhance(slug, post)
                nb = post.get('not_before')
                if nb and datetime.fromisoformat(nb.replace('Z', '+00:00')) > NOW:
                    continue                                  # YouTube'da henüz yayında değil (Marble)
                if post.get('carousel') and plat != 'ig':
                    continue                                  # kaydırmalı gönderi yalnız Instagram (fenek ig-en)
                if plat == 'tt' and not post.get('tiktok'):
                    continue                                  # TikTok açıklaması olmayan eski artifact (12-21)
                mp4 = files.get('video.mp4', b'')
                print(f"→ {plat} {slug}: {post.get('title')} ({len(mp4) / 1e6:.1f} MB)")
                if DRY:
                    break
                bch = None
                try:
                    if plat == 'ig':
                        cap = five_tags(post['instagram'], post.get('tags') or ch.get('tags'))
                        mid = (ig.post_carousel(accs['ig'], post['carousel'], cap) if post.get('carousel')
                               else ig.post_reel(accs['ig'], mp4, cap, thumb_ms=post.get('thumb_ms')))
                        if ch.get('story') and mp4:                   # Reel'i Story olarak da paylaş (takipçiye hatırlatma)
                            try:
                                ig.post_reel(accs['ig'], mp4, '', story=True)
                            except Exception as e:  # noqa: BLE001
                                print(f'story paylaşılamadı: {e}')
                        if post.get('comment') or ch.get('comment'):      # post.json kendi yorumunu getirebilir (fenek ig-en İngilizce)
                            try:
                                ig.comment(accs['ig'], mid, post.get('comment') or ch['comment'])
                            except Exception as e:  # noqa: BLE001
                                print(f'ilk yorum yazılamadı: {e}')
                        ref = mid
                    elif (bch := buffer_tt.channel((data.get('buffer') or {}).get('key'), ch.get('tt_name'))):
                        # 12-21: Buffer'a bağlı TikTok → tam otomatik, herkese açık
                        bp = buffer_tt.post(data['buffer']['key'], bch, mp4, post['tiktok'], brand=bool(ch.get('tt_brand')))
                        ref = bp['id']
                        tg(f"✅ TikTok'ta paylaşıldı — {ch['name']} (@{ch['tt_name']})\n{post.get('title', '')}\n{bp.get('externalLink') or ''}" if bp['status'] == 'sent'
                           else f"⏳ TikTok'a gönderildi, onay bekleniyor — {ch['name']} (@{ch['tt_name']})\n{post.get('title', '')}")
                    elif PANEL_SECRET and not ch.get('tt_inbox'):
                        q = queue_tt(ch, slug, post, mp4)
                        ref = q['id']
                        tg(f"🎵 TikTok — {ch['name']}: yeni video hazır\n{post.get('title', '')}\n👉 Paylaş: {q['url']}")
                    else:
                        ref = tt.post(accs['tt'], mp4, post['tiktok'], tt_mode)
                        if tt_mode == 'inbox':
                            tg(f"🎵 TikTok taslağı geldi — {ch['name']} (@{accs['tt'].get('username', slug)})\n"
                               f"Uygulamada bildirimden aç, açıklamayı yapıştır, Paylaş:\n\n{post['tiktok']}")
                except Exception as e:  # noqa: BLE001
                    state['fails'][key] = state['fails'].get(key, 0) + 1
                    print(f'✗ {key}: {e}')
                    if state['fails'][key] >= 3:
                        tg(f"❌ {ch['name']} {plat.upper()}: 3 denemede gönderilemedi, atlandı.\n{e}")
                    break
                if plat == 'ig':
                    tg(f"✅ Instagram'da paylaşıldı — {ch['name']} (@{accs['ig'].get('username', slug)})\n{post.get('title', '')}\n{ig.permalink(accs['ig'], ref)}")
                elif bch:
                    pass                                      # Buffer: mesaj yukarıda gitti
                elif PANEL_SECRET and not ch.get('tt_inbox'):
                    pass                                      # panel: link Telegram'a yukarıda gitti
                elif tt_mode != 'inbox' and tt.LAST_LEVEL != 'PUBLIC_TO_EVERYONE':
                    tg(f"🔒 TikTok'a gizli yüklendi — {ch['name']} (@{accs['tt'].get('username', slug)})\n{post.get('title', '')}\n"
                       "Profilde videoyu aç → ⋯ → Gizlilik ayarları → Herkes")
                elif tt_mode != 'inbox':
                    tg(f"✅ TikTok'ta paylaşıldı — {ch['name']} (@{accs['tt'].get('username', slug)})\n{post.get('title', '')}")
                state['posted'][key] = {'at': NOW.isoformat(timespec='minutes'), 'ref': str(ref), 'title': post.get('title')}
                if plat == 'ig':   # insights.py formatları karşılaştırır (12-10)
                    with fmt_lock:
                        fm = state.setdefault('fmt', {}); fm[str(ref)] = post.get('format') or state['runs'].get(str(a['workflow_run']['id']), '').replace('.yml', '')
                        state['fmt'] = dict(list(fm.items())[-500:])
                state['last'][f'{plat}:{slug}'] = (NOW.replace(hour=23, minute=59) if FORCE else NOW).isoformat()   # elle gönderim o günün yuvalarını doldurur (yeni hesapta günde 1 kuralı bozulmasın)
                print(f'✓ {key} → {ref}')
                break

    def safe(item):   # bir kanalın hatası diğerlerini ve state kaydını düşürmesin (kayıt düşerse aynı video tekrar gider)
        try:
            one(*item)
        except Exception as e:  # noqa: BLE001
            print(f'{item[0]}: beklenmeyen hata {type(e).__name__}: {e}')
    with ThreadPoolExecutor(8) as ex:
        list(ex.map(safe, chans.items()))
    cutoff = (NOW - timedelta(days=10)).isoformat()
    state['posted'] = {k: v for k, v in state['posted'].items() if v['at'] >= cutoff}
    state['runs'] = dict(list(state['runs'].items())[-300:])
    state['fails'] = dict(list(state['fails'].items())[-300:])
    STATE.write_text(json.dumps(state, indent=1, ensure_ascii=False), encoding='utf-8')
    if dirty and not DRY:
        vault.save(data)


if __name__ == '__main__':
    sys.exit(main())
