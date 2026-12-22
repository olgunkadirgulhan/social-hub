"""ig-studio.yml: sıradaki Studio örnek videosunu seçer → out/video.mp4 + out/post.json (social-hub slug 'studio', @fennecvideo).
Hafta 1 günde 2 (yuva 0,1), sonra günde 3. Banka biterse başa döner."""
import json, os, sys, subprocess
from datetime import datetime, timezone
START = datetime(2026, 12, 19, tzinfo=timezone.utc)
bank = json.load(open(os.path.join(os.path.dirname(__file__), 'bank.json')))
now = datetime.now(timezone.utc); # 12-21: yuva hangi cron'un tetiklediğinden gelir (GitHub 1-3 saat geciktiriyor; saate bakınca aynı video tekrar seçiliyordu)
slot = {'20 12 * * *': 0, '20 16 * * *': 1, '20 21 * * *': 2}.get(os.environ.get('SCHED', ''), int(os.environ.get('SLOT') or 0))
d = max((now - START).days - (1 if slot == 2 and os.environ.get('SCHED') and now.hour < 12 else 0), 0)
if d < 7 and slot == 2 and not os.environ.get('FORCE'):
    sys.exit('hafta 1: günde 2, bu yuva boş')
# 12-20: Salı+Cuma 2. yuva → kaydırmalı gönderi (carousels.json; görseller public fenek-shorts @SHA, render_carousels.py ile Mac'te)
CSHA = 'c1add2289cf0bf5e46735066e7681d494d3fcb76'
if slot == 1 and now.weekday() in (1, 4) or os.environ.get('CAROUSEL'):
    cs = json.load(open(os.path.join(os.path.dirname(__file__), 'carousels.json')))
    n = sum(1 for k in range(d + 1) if (START.weekday() + k) % 7 in (1, 4)) - 1
    c = cs[max(n, 0) % len(cs)]
    urls = [f'https://raw.githubusercontent.com/olgunkadirgulhan/fenek-shorts/{CSHA}/ig_carousel/studio/{c["id"]}/{i:02d}.jpg' for i in range(1, len(c['slides']) + 3)]
    os.makedirs('out', exist_ok=True)
    json.dump({'title': f'Studio carousel: {c["id"]}', 'instagram': c['cap'] + '\n\nSave this 🔖 and send it to a creator friend 📤\nFollow @fennecvideo for more 🦊', 'carousel': urls},
              open('out/post.json', 'w'), ensure_ascii=False)
    print('carousel', c['id']); sys.exit(0)
# 12-22: banka artık yeni 3D motorun videoları (bank.json: file, kind, hook, body, tags, until). Sıra = IG'de en son paylaşılan yeni videodan sonraki
# (state.json; yuva atlansa da kaymaz). Tur dönünce title'a tur no eklenmez: state 10 günde temizlenir. Filigran videoya hazır basılı.
st = json.load(open(os.path.join(os.path.dirname(__file__), '..', 'state.json')))
pos = {b['file']: i for i, b in enumerate(bank)}
done = sorted((v['at'], pos[f]) for k, v in st['posted'].items() if k.startswith('ig:') and (f := str(v.get('title')).split(': ')[-1]) in pos)
idx = (done[-1][1] + 1) % len(bank) if done else 0
today = now.strftime('%Y-%m-%d')
while bank[idx].get('until', '9999') < today:
    idx = (idx + 1) % len(bank)
v = bank[idx]; name = v['file']
os.makedirs('out', exist_ok=True)
subprocess.run(['gh', 'release', 'download', 'studio-bank', '-p', name, '-O', 'out/video.mp4', '--clobber'], check=True)
cap = f"{v['hook']}\n\n{v['body']}\n\nMake yours: fennecvideo.com"
json.dump({'title': f'Studio #{idx + 1}: {name}', 'instagram': cap, 'tiktok': cap, 'kind': v['kind'], 'hook': v['hook'], 'body': v['body'], 'vtags': v['tags']},
          open('out/post.json', 'w'), ensure_ascii=False)
print(idx, name)
