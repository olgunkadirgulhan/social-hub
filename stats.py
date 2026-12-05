"""IG gönderi istatistikleri (elle çalıştırılır: stats.yml). Token yazdırmaz."""
import json, sys, requests
import vault, ig
slug = sys.argv[1] if len(sys.argv) > 1 else 'fenek'
acc = vault.load()['ig'][slug]
B, t, uid = ig.base(acc) + '/' + ig.VER, acc['token'], acc['user_id']
g = lambda p, **k: requests.get(f'{B}/{p}', params=dict(access_token=t, **k), timeout=30).json()
print(g(uid, fields='followers_count,media_count'))
r = g(f'{uid}/media', fields='id,timestamp,media_product_type,like_count,comments_count,caption', limit=60)
for m in r.get('data', []):
    ins = g(f"{m['id']}/insights", metric='reach,views,shares,saved')
    v = {x['name']: x['values'][0]['value'] for x in ins.get('data', [])} or ins.get('error', {}).get('code')
    c = (m.get('caption') or '').split('\n')[0][:48]
    print(m['timestamp'][5:13], m.get('media_product_type', '')[:5], 'L', m.get('like_count'), 'C', m.get('comments_count'), v, '|', c)
print(r.get('error'))
