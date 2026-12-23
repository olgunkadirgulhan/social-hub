"""Haftalık Instagram raporu (12-10): son 7 günün Reels'leri — erişim, izlenme, kaydetme, paylaşma, izlenme süresi;
format karşılaştırması (state.json 'fmt': publish.py yazar) + hesap: takipçi, profil ziyareti, link tıklaması. Telegram'a gider.
Çalışma: report.yml (Pazartesi). Env: SOCIAL_KEY, TELEGRAM_*; ONLY=fenek (varsayılan), DAYS=7. Token yazdırmaz."""
import json
import os
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

import ig
import vault
from publish import tg

ROOT = Path(__file__).resolve().parent
METRICS = 'reach,views,saved,shares,total_interactions,ig_reels_avg_watch_time'
AD = {'oyun': 'Oyun (I say/You say)', 'cumle': 'Cümle', 'skit': 'Mini skeç', 'kelime': 'Kelime', 'videos': 'Eski Almanca video',
      'ig-tr': 'TR karışık', 'ig-en': 'İngilizce', 'ig-games': 'Oyun videosu'}


def report(slug, days):
    acc = vault.load()['ig'][slug]
    B, t, uid = ig.base(acc) + '/' + ig.VER, acc['token'], acc['user_id']
    g = lambda p, **k: requests.get(f'{B}/{p}', params=dict(access_token=t, **k), timeout=30).json()  # noqa: E731
    fmt = json.loads((ROOT / 'state.json').read_text(encoding='utf-8')).get('fmt', {})
    since = datetime.now(timezone.utc) - timedelta(days=days)
    me = g(uid, fields='username,followers_count')
    acct = g(f'{uid}/insights', metric='reach,profile_views,website_clicks,follows_and_unfollows', period='day',
             metric_type='total_value', since=int(since.timestamp()), until=int(datetime.now(timezone.utc).timestamp()))
    tot = {x['name']: (x.get('total_value') or {}).get('value') for x in acct.get('data', [])}
    rows = []
    for m in g(f'{uid}/media', fields='id,timestamp,caption,media_product_type', limit=40).get('data', []):
        if datetime.fromisoformat(m['timestamp'].replace('+0000', '+00:00')) < since:
            continue
        ins = g(f"{m['id']}/insights", metric=METRICS if m.get('media_product_type') == 'REELS' else 'reach,views,saved,shares,total_interactions')
        v = {x['name']: x['values'][0]['value'] for x in ins.get('data', [])}
        if not v:
            continue
        v['fmt'] = fmt.get(m['id']) or ('carousel' if m.get('media_product_type') == 'FEED' else '?')
        v['cap'] = (m.get('caption') or '').split('\n')[0][:45]
        rows.append(v)
    if not rows:
        return f'📊 @{me.get("username")}: son {days} günde gönderi/veri yok.'
    score = lambda r: r.get('reach', 0) + 5 * (r.get('saved', 0) + r.get('shares', 0))  # noqa: E731  (kaydet/paylaş = asıl büyüme)
    by = defaultdict(list)
    for r in rows:
        by[r['fmt']].append(r)
    avg = lambda rs, k: sum(r.get(k, 0) for r in rs) / len(rs)  # noqa: E731
    fl = sorted(by.items(), key=lambda kv: -avg(kv[1], 'reach'))
    out = [f"📊 @{me.get('username')} — son {days} gün ({len(rows)} gönderi)",
           f"Takipçi {me.get('followers_count')} · erişim (reklam dahil) {tot.get('reach', '?')} · profil ziyareti {tot.get('profile_views', '?')} · link tıklaması {tot.get('website_clicks', '?')}",
           '', 'Format (ort. erişim · kaydet · paylaş · izlenme sn):']
    for f, rs in fl:
        out.append(f"• {AD.get(f, f)} ×{len(rs)}: {avg(rs, 'reach'):.0f} · {avg(rs, 'saved'):.1f} · {avg(rs, 'shares'):.1f} · "
                   f"{avg(rs, 'ig_reels_avg_watch_time') / 1000:.1f}")
    rows.sort(key=score, reverse=True)
    out += ['', '🏆 En iyi 3:'] + [f"• {r['reach']} erişim, {r.get('saved', 0)} kaydet, {r.get('shares', 0)} paylaş — {r['cap']}" for r in rows[:3]]
    out += ['', '🔻 En zayıf 2:'] + [f"• {r['reach']} erişim — {r['cap']}" for r in rows[-2:]]
    if '?' in by:
        out.append('\n(? = format kaydı 12-10 öncesi; yeni gönderilerde dolu gelir)')
    return '\n'.join(out)


if __name__ == '__main__':
    days = int(os.environ.get('DAYS') or 7)
    for s in (os.environ.get('ONLY') or 'fenek').split(','):
        txt = report(s, days)
        if not os.environ.get('GITHUB_ACTIONS'):   # repo herkese açık (12-23): rapor yalnız Telegram'a
            print(txt)
        tg(txt)
