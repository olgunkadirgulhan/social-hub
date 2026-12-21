"""ig-studio.yml: sıradaki Studio örnek videosunu seçer → out/video.mp4 + out/post.json (social-hub slug 'studio', @fennecvideo).
Hafta 1 günde 2 (yuva 0,1), sonra günde 3. Sıra: önce İngilizce, sonra diğer diller ("her dilde" vurgusu). Banka biterse başa döner."""
import json, os, sys, subprocess
from datetime import datetime, timezone
START = datetime(2026, 12, 19, tzinfo=timezone.utc)
FMT = {'versus': ('an X vs Y showdown', 'Who wins? 🥊'), 'thennow': ('a "Then vs Now" price video', 'Prices then vs now 😳'),
       'realcost': ('a "Real Cost" money video', 'The real cost will shock you 💸'), 'pastyou': ('a "what if you lived in year X" story', 'Would you survive this year? ⏳'),
       'howlong': ('a "How long would it take?" video', 'How long would it take? 🤔'), 'dialogue': ('a two-character cartoon dialogue', 'Cartoon dialogue, zero animation skills 🎭'),
       'bigger': ('a "Bigger than you think" scale video', 'Bigger than you think 🌍'), 'car': ('a car dealer ad', 'Car ad in minutes 🚗'),
       'business': ('a local business promo', 'Your business promo, no camera 📣'), 'listing': ('a real-estate listing video', 'Listing video without a film crew 🏡'),
       'product': ('a product ad', 'Product ad from one photo 🛍️'), 'real': ('a realistic AI story', 'Realistic AI video 🎬'),
       'photos': ('a photo-to-video clip', 'Your photos → a video 📸'), 'skit': ('a cartoon skit', 'Cartoon skit in minutes 😂')}
LANG = {'en': 'English', 'ar': 'Arabic', 'de': 'German', 'es': 'Spanish', 'fr': 'French', 'it': 'Italian', 'pt': 'Portuguese', 'ru': 'Russian', 'tr': 'Turkish', 'uk': 'Ukrainian'}
bank = json.load(open(os.path.join(os.path.dirname(__file__), 'bank.json')))
now = datetime.now(timezone.utc); # 12-21: yuva hangi cron'un tetiklediğinden gelir (GitHub 1-3 saat geciktiriyor; saate bakınca aynı video tekrar seçiliyordu)
slot = {'20 12 * * *': 0, '20 16 * * *': 1, '20 21 * * *': 2}.get(os.environ.get('SCHED', ''), int(os.environ.get('SLOT') or 0))
d = max((now - START).days - (1 if slot == 2 and os.environ.get('SCHED') and now.hour < 12 else 0), 0)
if d < 7 and slot == 2 and not os.environ.get('FORCE'):
    sys.exit('hafta 1: günde 2, bu yuva boş')
idx = (min(d, 7) * 2 + max(d - 7, 0) * 3 + slot) % len(bank)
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
name = bank[idx]; parts = name[:-4].split('_'); kind, lang = parts[0], parts[-1]
what, hook = FMT.get(kind, ('a video', 'Made with AI 🎬'))
lng = '' if lang == 'en' else f' — in {LANG.get(lang, lang)}'
cap = (f"{hook}\n\nI typed one sentence and Fennec Studio made {what}{lng} in about 2 minutes. No editing, no camera, no voice recording.\n\n"
       f"Faceless channel? Small business? Make yours 👉 fennecvideo.com (link in bio)\n\nFollow for a new AI video every day 🦊")
os.makedirs('out', exist_ok=True)
subprocess.run(['gh', 'release', 'download', 'studio-bank', '-p', name, '-O', 'out/raw.mp4', '--clobber'], check=True)
# 12-19: videoya marka — üstte sürekli 'fennecvideo.com', son 3 sn büyük 'Takip et' kartı
dur = float(subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', 'out/raw.mp4'], capture_output=True, text=True).stdout.strip() or 30)
F = '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'; t0 = max(dur - 3.5, 0)
vf = (f"scale=1080:1920:force_original_aspect_ratio=decrease,pad=1080:1920:(ow-iw)/2:(oh-ih)/2,"
      f"drawtext=fontfile={F}:text='Made with fennecvideo.com':fontsize=44:fontcolor=white:box=1:boxcolor=black@0.55:boxborderw=18:x=(w-tw)/2:y=150,"
      f"drawbox=enable='gte(t,{t0})':x=0:y=ih*0.36:w=iw:h=ih*0.28:color=black@0.78:t=fill,"
      f"drawtext=enable='gte(t,{t0})':fontfile={F}:text='FOLLOW @fennecvideo':fontsize=72:fontcolor=0xFF8A3D:x=(w-tw)/2:y=h*0.40,"
      f"drawtext=enable='gte(t,{t0})':fontfile={F}:text='Make your own AI video':fontsize=54:fontcolor=white:x=(w-tw)/2:y=h*0.48,"
      f"drawtext=enable='gte(t,{t0})':fontfile={F}:text='fennecvideo.com':fontsize=70:fontcolor=white:x=(w-tw)/2:y=h*0.55")
subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', 'out/raw.mp4', '-vf', vf, '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '21', '-pix_fmt', 'yuv420p',
                '-c:a', 'aac', '-b:a', '128k', '-movflags', '+faststart', 'out/video.mp4'], check=True)
os.remove('out/raw.mp4')
tt = f"{hook} One sentence in, {what}{lng} out in about 2 minutes. fennecvideo.com 🦊 #facelessyoutube #aivideo #contentcreator #youtubeshorts"
json.dump({'title': f'Studio #{idx + 1}: {name}', 'instagram': cap, 'tiktok': tt}, open('out/post.json', 'w'), ensure_ascii=False)
print(idx, name)
