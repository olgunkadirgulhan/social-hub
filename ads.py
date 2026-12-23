"""Meta reklam GÜNLÜK OKUMA raporu (12-10) — yalnızca okur, hiçbir kampanyayı değiştirmez, para harcamaz.
Hesap: reklamlar.md (Orkun, TRY). Token: connect.py fb ile saklanan kullanıcı token'ı (ads_read, ~60 gün).
Env: SOCIAL_KEY, TELEGRAM_*; ONLY=fenek; AD_ACCOUNT (varsayılan act_1637869394704601); DATE=yesterday|last_7d|maximum."""
import os
from datetime import datetime, timezone

import requests

import ig
import vault
from publish import tg

ACT = os.environ.get('AD_ACCOUNT') or 'act_1637869394704601'
INSTALL = ('mobile_app_install', 'omni_app_install', 'app_install')


def act(rows, names):
    # Meta aynı yüklemeyi mobile_app_install + omni_app_install olarak iki kez verir → topla DEĞİL, en büyüğünü al (12-15 düzeltme)
    return max([float(a['value']) for a in rows or [] if a.get('action_type') in names] or [0])


def report(slug, preset):
    acc = vault.load()['ig'][slug]
    tok = acc.get('user_token')
    if not tok:
        return '💸 Reklam raporu: kullanıcı token\'ı yok → bir kez `python3 connect.py fb fenek getfenek` gerekli.'
    age = (datetime.now(timezone.utc) - datetime.fromisoformat(acc['user_token_at'])).days
    r = requests.get(f'https://graph.facebook.com/{ig.VER}/{ACT}/insights', timeout=60, params={
        'access_token': tok, 'level': 'campaign', 'date_preset': preset,
        'fields': 'campaign_name,spend,impressions,clicks,ctr,actions,cost_per_action_type', 'limit': 50}).json()
    if 'error' in r:
        return f"💸 Reklam raporu alınamadı: {r['error'].get('message', '')[:200]}"
    rows = [x for x in r.get('data', []) if float(x.get('spend', 0)) > 0]
    title = {'yesterday': 'dün', 'last_7d': 'son 7 gün', 'maximum': 'başlangıçtan beri'}.get(preset, preset)
    if not rows:
        return f'💸 Reklam ({title}): harcama yok.'
    out, T = [f'💸 Meta reklam — {title}'], [0, 0, 0]
    for x in sorted(rows, key=lambda x: -float(x['spend'])):
        sp, ins, cl = float(x['spend']), act(x.get('actions'), INSTALL), int(x.get('clicks', 0))
        T[0] += sp; T[1] += ins; T[2] += cl
        out.append(f"• {x['campaign_name'][:40]}: ₺{sp:.0f} · {cl} tık · CTR %{float(x.get('ctr', 0)):.2f} · "
                   f"{ins:.0f} yükleme" + (f" · ₺{sp / ins:.1f}/yükleme" if ins else ''))
    out.append(f"Toplam: ₺{T[0]:.0f} · {T[2]} tık · {T[1]:.0f} yükleme" + (f" · ₺{T[0] / T[1]:.1f}/yükleme" if T[1] else ''))
    if age >= 50:
        out.append(f'⚠️ Reklam okuma izni {60 - age} gün içinde bitiyor → connect.py fb fenek getfenek')
    return '\n'.join(out)


if __name__ == '__main__':
    for s in (os.environ.get('ONLY') or 'fenek').split(','):
        txt = report(s, os.environ.get('DATE') or 'yesterday')
        if not os.environ.get('GITHUB_ACTIONS'):   # repo herkese açık (12-23): rapor yalnız Telegram'a
            print(txt)
        tg(txt)
