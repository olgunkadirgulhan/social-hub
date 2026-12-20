"""ig-abc.yml: sıradaki Fenek ABC oyun videosunu seçer → out/video.mp4 + out/post.json (slug 'abc', @fenekabc). Günde 2 (12-20 kullanıcı): yuva 0 = UTC 15 (TR 18), yuva 1 = UTC 23 (ABD doğu 18).
Videolar: harflerle-oyna tools/ad/daily.mjs → release 'abc-bank'. Her oyun seviye 1 / 250 / 500. Banka biterse başa döner."""
import json, os, subprocess
from datetime import datetime, timezone
START = datetime(2026, 12, 20, tzinfo=timezone.utc)
bank = json.load(open(os.path.join(os.path.dirname(__file__), 'bank.json')))
now = datetime.now(timezone.utc); slot = 1 if now.hour >= 20 else 0
d = max((now - START).days, 0) * 2 + slot + int(os.environ.get('SHIFT') or 0)
g, title, sub = bank[d % len(bank)]
cap = (f"{title} 👀\n\n{sub}. Level 1 is easy… level 500 is a real challenge. How far can your little one go?\n\n"
       f"Fenek ABC: 40 learning games for ages 4–7. Letters, chess, sudoku, clocks, puzzles, coloring. 500 levels each, works offline, 10 languages.\n\n"
       f"👉 Free on Google Play & App Store (link in bio)\nFollow for a new game every day 🦊")
os.makedirs('out', exist_ok=True)
subprocess.run(['gh', 'release', 'download', 'abc-bank', '-p', g + '.mp4', '-O', 'out/video.mp4', '--clobber'], check=True)
json.dump({'title': f'ABC #{d % len(bank) + 1}: {g}', 'instagram': cap}, open('out/post.json', 'w'), ensure_ascii=False)
print(d, g)
