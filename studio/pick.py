"""ig-studio.yml: sıradaki Studio örnek videosunu seçer → out/video.mp4 + out/post.json (social-hub slug 'studio', @fennecvideo).
Hafta 1 günde 2 (yuva 0,1), sonra günde 3. Sıra: önce İngilizce, sonra diğer diller ("her dilde" vurgusu). Banka biterse başa döner."""
import json, os, sys, subprocess
from datetime import datetime, timezone
START = datetime(2026, 12, 20, tzinfo=timezone.utc)
FMT = {'versus': ('an X vs Y showdown', 'Who wins? 🥊'), 'thennow': ('a "Then vs Now" price video', 'Prices then vs now 😳'),
       'realcost': ('a "Real Cost" money video', 'The real cost will shock you 💸'), 'pastyou': ('a "what if you lived in year X" story', 'Would you survive this year? ⏳'),
       'howlong': ('a "How long would it take?" video', 'How long would it take? 🤔'), 'dialogue': ('a two-character cartoon dialogue', 'Cartoon dialogue, zero animation skills 🎭'),
       'bigger': ('a "Bigger than you think" scale video', 'Bigger than you think 🌍'), 'car': ('a car dealer ad', 'Car ad in minutes 🚗'),
       'business': ('a local business promo', 'Your business promo, no camera 📣'), 'listing': ('a real-estate listing video', 'Listing video without a film crew 🏡'),
       'product': ('a product ad', 'Product ad from one photo 🛍️'), 'real': ('a realistic AI story', 'Realistic AI video 🎬'),
       'photos': ('a photo-to-video clip', 'Your photos → a video 📸'), 'skit': ('a cartoon skit', 'Cartoon skit in minutes 😂')}
LANG = {'en': 'English', 'ar': 'Arabic', 'de': 'German', 'es': 'Spanish', 'fr': 'French', 'it': 'Italian', 'pt': 'Portuguese', 'ru': 'Russian', 'tr': 'Turkish', 'uk': 'Ukrainian'}
bank = json.load(open(os.path.join(os.path.dirname(__file__), 'bank.json')))
now = datetime.now(timezone.utc); slot = {12: 0, 16: 1, 21: 2}.get(now.hour, int(os.environ.get('SLOT', '0')))
d = max((now - START).days, 0)
if d < 7 and slot == 2 and not os.environ.get('FORCE'):
    sys.exit('hafta 1: günde 2, bu yuva boş')
idx = (min(d, 7) * 2 + max(d - 7, 0) * 3 + slot) % len(bank)
name = bank[idx]; parts = name[:-4].split('_'); kind, lang = parts[0], parts[-1]
what, hook = FMT.get(kind, ('a video', 'Made with AI 🎬'))
lng = '' if lang == 'en' else f' — in {LANG.get(lang, lang)}'
cap = (f"{hook}\n\nI typed one sentence and Fennec Studio made {what}{lng} in about 2 minutes. No editing, no camera, no voice recording.\n\n"
       f"Faceless channel? Small business? Make yours 👉 fennecvideo.com (link in bio)\n\nFollow for a new AI video every day 🦊")
os.makedirs('out', exist_ok=True)
subprocess.run(['gh', 'release', 'download', 'studio-bank', '-p', name, '-O', 'out/video.mp4', '--clobber'], check=True)
json.dump({'title': f'Studio #{idx + 1}: {name}', 'instagram': cap}, open('out/post.json', 'w'), ensure_ascii=False)
print(idx, name)
