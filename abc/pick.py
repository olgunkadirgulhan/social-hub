"""ig-abc.yml: sıradaki Fenek ABC oyun videosunu seçer → out/video.mp4 + out/post.json (slug 'abc', @fenekabc). Günde 2 (12-20 kullanıcı): yuva 0 = UTC 15 (TR 18), yuva 1 = UTC 23 (ABD doğu 18).
Videolar: harflerle-oyna tools/ad/daily.mjs → release 'abc-bank'. Her oyun seviye 1 / 250 / 500. Banka biterse başa döner."""
import json, os, subprocess
from datetime import datetime, timezone
START = datetime(2026, 12, 20, tzinfo=timezone.utc)
bank = json.load(open(os.path.join(os.path.dirname(__file__), 'bank.json')))
now = datetime.now(timezone.utc)
# 12-21: yuva tetikleyen cron'dan gelir (GitHub geciktirince gece yarısını geçip aynı video tekrar seçiliyordu)
sched = os.environ.get('SCHED', ''); slot = 1 if sched.startswith('20 22') or (not sched and now.hour >= 20) else 0
late = 1 if slot and sched and now.hour < 12 else 0
d = max((now - START).days - late, 0) * 2 + slot + int(os.environ.get('SHIFT') or 0)
row = bank[d % len(bank)]; g, title, sub = row[:3]
FOOT = ("Fenek ABC: 40 learning games for ages 4–7. Letters, chess, sudoku, clocks, puzzles, coloring. No ads, works offline, 10 languages.\n\n"
        "👉 Free on Google Play & App Store (link in bio)\nFollow for a new idea every day 🦊")
if len(row) > 3:   # 12-20 bank 2: yazma / boyama / anne-baba videoları (hazır başlık + metin)
    cap = f"{title}\n\n{sub}\n\n{FOOT}"
else:              # oyun videoları: seviye 1 / 250 / 500
    cap = f"{title} 👀\n\n{sub}. Level 1 is easy… level 500 is a real challenge. How far can your little one go?\n\n{FOOT}"
os.makedirs('out', exist_ok=True)
subprocess.run(['gh', 'release', 'download', 'abc-bank', '-p', g + '.mp4', '-O', 'out/video.mp4', '--clobber'], check=True)
json.dump({'title': f'ABC #{d % len(bank) + 1}: {g}', 'instagram': cap, 'tiktok': cap}, open('out/post.json', 'w'), ensure_ascii=False)
print(d, g)
