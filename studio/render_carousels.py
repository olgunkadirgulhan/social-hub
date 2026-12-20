"""carousels.json → fenek-shorts/ig_carousel/studio/<id>/NN.jpg (1080x1350, tweet tarzı, @fennecvideo markalı). Mac'te çalıştır."""
import json, os, sys, textwrap
from PIL import Image, ImageDraw, ImageFont
H = os.path.dirname(os.path.abspath(__file__)); OUT = sys.argv[1]
FS = '/System/Library/Fonts/Supplemental/'; B = lambda s: ImageFont.truetype(FS + 'Arial Bold.ttf', s); R = lambda s: ImageFont.truetype(FS + 'Arial.ttf', s)
ICON = Image.open(os.path.expanduser('~/Projects/fennec-studio/web/icons/icon-512.png')).convert('RGBA').resize((110, 110))
mask = Image.new('L', (110, 110), 0); ImageDraw.Draw(mask).ellipse((0, 0, 109, 109), fill=255)
OR = (255, 122, 48); W, HH = 1080, 1350

def base(n, tot):
    im = Image.new('RGB', (W, HH), 'white'); d = ImageDraw.Draw(im)
    im.paste(ICON, (80, 90), mask)
    d.text((215, 102), 'Fennec Video', font=B(42), fill='black'); d.text((215, 155), '@fennecvideo', font=R(34), fill=(110, 110, 110))
    d.rounded_rectangle((900, 105, 1000, 160), 28, fill=(40, 40, 40)); d.text((950, 133), f'{n}/{tot}', font=B(30), fill='white', anchor='mm')
    d.rectangle((0, HH - 14, W, HH), fill=OR)
    d.text((W // 2, HH - 60), 'fennecvideo.com', font=B(32), fill=OR, anchor='mm')
    return im, d

EMO=__import__('re').compile('[\U0001F000-\U0001FFFF\u2600-\u27BF\uFE0F]')
def para(d, y, text, font, fill, width, gap=14, x=80):
    text = EMO.sub('', text).strip()
    if fill == OR and not text.startswith('fennec'): text += '  →'
    for line in textwrap.wrap(text, width):
        d.text((x, y), line, font=font, fill=fill); y += font.size + gap
    return y

for c in json.load(open(os.path.join(H, 'carousels.json'))):
    tot = len(c['slides']) + 2; os.makedirs(f"{OUT}/{c['id']}", exist_ok=True)
    im, d = base(1, tot); y = 330
    for i, l in enumerate(c['cover']):
        f = B(84) if i == 0 else R(70)
        y = para(d, y, l, f, OR if l == c['cover'][-1] else 'black', 21 if i == 0 else 25, 20) if l else y + 60
    im.save(f"{OUT}/{c['id']}/01.jpg", quality=90)
    for k, (t, body) in enumerate(c['slides'], 2):
        im, d = base(k, tot); d.rectangle((80, 330, 94, 330 + 80), fill=OR)
        y = para(d, 330, t, B(72), 'black', 22, 18, 125) + 50
        para(d, y, body, R(60), (35, 35, 35), 30, 24)
        im.save(f"{OUT}/{c['id']}/{k:02d}.jpg", quality=90)
    im, d = base(tot, tot); y = 380
    for l, f, col in [('Found this useful?', B(84), 'black'), ('', None, None), ('•  Save it for later', R(62), 'black'),
                      ('•  Send it to a creator friend', R(62), 'black'), ('•  Follow @fennecvideo', R(62), 'black'), ('', None, None),
                      ('Make the videos in 2 minutes:', R(56), (90, 90, 90)), ('fennecvideo.com', B(90), OR)]:
        y = para(d, y, l, f, col, 30) if l else y + 50
    im.save(f"{OUT}/{c['id']}/{tot:02d}.jpg", quality=90)
    print(c['id'], tot)
