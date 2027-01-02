"""Paylaşımdan hemen önce açıklama + etiket (12-21 kullanıcı: 'en çok tıklanan etiketler, çok iyi, umut veren açıklama').
Etiketler TikTok'un kendi izlenme sayacından ölçüldü (12-21): #animation 839B, #ai 751B, #history 359B, #facts 332B, #smallbusiness 260B,
#contentcreator 214B, #youtuber 113B, #storytelling 104B, #didyouknow 102B, #realestate 99B, #marketing 77B, #aivideo 69B, #youtubeshorts 34B, #cardealer 2.6B;
#keşfet 2.8T, #deutsch 71B, #almanya 23B, #almanca 1.4B, #öğren 545M, #almancaöğreniyorum 516M. Sadece konuya uyanlar, en fazla 5.
KURAL: umut ver ama kazanç/izlenme/seviye GARANTİSİ verme."""
import re
import zlib

_BIZ = ['#smallbusiness', '#contentcreator', '#marketing', '#aivideo', '#smallbusinessowner']
_FACT = ['#facts', '#contentcreator', '#didyouknow', '#aivideo', '#ai']
_HIST = ['#history', '#contentcreator', '#didyouknow', '#aivideo', '#ai']
_ART = ['#animation', '#contentcreator', '#storytelling', '#aivideo', '#ai']

# tür: (kanca, umut veren gövde, etiketler)
STUDIO = {
    'business': ("Your shop deserves to be seen 📣", "You already do the hard part: the work itself. Telling people about it shouldn't need a film crew or a big budget.", _BIZ),
    'product': ("One photo of your product can become an ad 🛍️", "Every brand you admire started with one small product and someone who kept showing it to people.", _BIZ),
    'car': ("Every car on your lot has a story 🚗", "Big dealers have big ad teams. Now you can put a real video behind every car too.", ['#smallbusiness', '#marketing', '#cardealer', '#aivideo', '#contentcreator']),
    'listing': ("Somebody is dreaming of this home right now 🏡", "Help them find it. One listing, one video, no film crew.", ['#realestate', '#smallbusiness', '#marketing', '#aivideo', '#contentcreator']),
    'skit': ("You're funnier than you think 😂", "That joke in your head? It can be a cartoon today. You don't need to draw a single frame.", _ART),
    'dialogue': ("Two characters. One idea. Yours 🎭", "You never needed drawing skills to tell a good story. You only needed a way to start.", _ART),
    'real': ("A story you'll want to finish 🎬", "The best stories come from ordinary people with something to say. Yours counts too.", ['#storytelling', '#contentcreator', '#aivideo', '#ai', '#animation']),
    'photos': ("Your old photos still have something to say 📸", "Pick the ones that matter and let them move again.", ['#storytelling', '#contentcreator', '#aivideo', '#ai', '#animation']),
    'versus': ("Who wins? Pick a side 🥊", "Curiosity is all you need to start a channel. This one began with a single question.", _FACT),
    'bigger': ("It's bigger than you think 🌍", "So is what you can make. This whole video began with one sentence.", _FACT),
    'howlong': ("How long would it really take? 🤔", "Starting takes less time than you think. This video began with one question.", _FACT),
    'realcost': ("What does it really cost? 💸", "Starting a channel used to mean a camera, a mic and weeks of editing. Now it can start with one sentence.", _FACT),
    'thennow': ("Remember these prices? 😳", "Times change, and so does what one person can create alone.", _HIST),
    'pastyou': ("Would you survive this year? ⏳", "People have always found a way through hard times. Tell their stories, you don't need a studio for it.", _HIST),
}
STUDIO_END = ["Day one looks small for everyone. Start anyway 🧡", "Your first video doesn't have to be perfect. It has to exist 🧡", "You don't have to show your face to be heard 🧡",
              "No camera? No problem. Your idea is enough to begin 🧡", "Someone out there needs exactly what you know 🧡", "Start small today. Future you will be glad you did 🧡"]
LAB = ['#contentcreator', '#youtuber', '#youtubeshorts', '#aivideo', '#ai']
LANG = {'ar': 'Arabic', 'de': 'German', 'es': 'Spanish', 'fr': 'French', 'it': 'Italian', 'pt': 'Portuguese', 'ru': 'Russian', 'tr': 'Turkish', 'uk': 'Ukrainian'}

FENEK = ["Bugün bir cümle, yarın bir sohbet. Almanca böyle öğrenilir 🧡", "Dün bilmediğin bir şeyi bugün biliyorsun. İlerleme tam olarak bu 🌱",
         "Aksanın olsun, hatan olsun. Konuşan herkes öyle başladı 💪", "Günde 5 dakika az gibi görünür, ama birikir. Devam et 🌱",
         "Almanca zor diyorlar. Sen yine de buradasın, bu çok şey demek 🧡", "Hayalin Almanya'ysa ilk adım belki de bu video 🇩🇪",
         "Unutmak normal, bırakmak değil. Bir kez daha tekrar et 💪", "Yapamıyorum deme, henüz yapamıyorum de. Bugün bir adım daha attın 🌱"]
FENEK_TAGS = ['#almanca', '#almanya', '#almancaöğreniyorum', '#deutsch', '#keşfet']
FENEK_EXAM = ['#almanca', '#öğren', '#almancaöğreniyorum', '#9sinif', '#keşfet']

# Fenek ABC: ebeveyne seslenir (çocuğa değil). Ölçüm 12-21: #parenting 128B, #toddlermom 73B, #coloring 40B, #handwriting 26B, #kindergarten 24B, #kidsactivities 20B, #preschool 14B
ABC = ["You're doing better than you think. Five calm minutes together still count 🧡", "Every child gets there in their own time. Yours will too 🌱",
       "One day they'll read to you. It starts with moments like this 🧡", "Little hands, big progress. Celebrate the small wins 🌟",
       "They don't need a perfect parent. They need you, cheering 🧡", "Today a wobbly line, one day their own name 🌱"]


def _pick(lst, title):
    return lst[zlib.crc32(title.encode()) % len(lst)]


def _strip(s):
    return re.sub(r'[ \t]{2,}', ' ', re.sub(r'#\w+', '', s)).strip()


def enhance(slug, post):
    """post'u yerinde günceller (instagram / tiktok / tags). Kaydırmalı gönderilere ve diğer kanallara dokunmaz."""
    title = post.get('title') or ''
    if post.get('carousel'):
        return post
    if slug == 'studio':
        end = _pick(STUDIO_END, title)
        m = re.match(r'Studio #\d+: ([a-z]+)_(?:.*_)?([a-z]{2})\.mp4$', title)
        if post.get('hook'):   # 12-22 yeni 3D motor bankası: metin videonun kendisine ait (studio/bank.json)
            tags = post['vtags']
            how = ("Made with Fennec Studio: type the lines, pick the characters and the place, and they say it for you." if post.get('kind') == 'talk'
                   else "Made with Fennec Studio's own 3D engine: write what happens, pick one of 12 looks and watch it play." if post.get('kind') == 'film'
                   else "Made with Fennec Studio: pick a cartoon presenter, type the words, and they say it for you." if post.get('kind') == 'presenter'
                   else "Made with Fennec Studio: type a name, pick a 3D scene, download the video.")
            core = f"{post['hook']}\n\n{post['body']}\n\n{how}\n\n{end}"
        elif m and m[1] in STUDIO:
            hook, body, tags = STUDIO[m[1]]
            lang = f" In {LANG[m[2]]}, too." if m[2] in LANG else ''
            core = f"{hook}\n\n{body}\n\nMade with Fennec Studio: one sentence in, a video with voice and captions out.{lang}\n\n{end}"
        elif title.startswith('Faceless Lab: '):
            tags = LAB
            core = f"{title[14:]}\n\nEvery channel you follow once had zero subscribers. Learn one thing today, use it in your next video.\n\n{end}"
        else:
            return post
        post['instagram'] = f"{core}\n\n👉 Make yours: fennecvideo.com (link in bio)\n💬 Comment PROMPTS and I'll DM you my free prompt pack\n🔖 Save this for the day you start"
        post['tiktok'] = f"{core}\n\n👉 fennecvideo.com\n\n{' '.join(tags)}"
        post['tags'] = tags
    elif slug == 'abc':
        g = title.split(': ')[-1]
        tags = ['#parenting', '#toddlermom', '#coloring' if g.startswith(('color', 'draw')) else '#handwriting' if g.startswith('write') else '#kindergarten', '#kidsactivities', '#preschool']
        parts = post.get('instagram', '').split('\n\n')
        head = '\n\n'.join(parts[:2])                                 # başlık + videonun kendi metni
        hope = _pick(ABC, title)
        post['instagram'] = '\n\n'.join([head, hope] + parts[2:])
        post['tiktok'] = (f"{head}\n\n{hope}\n\n📌 Save it for your next quiet moment together\n💬 Which one would your little one try first?\n"
                          f"🦊 For parents of 4–7 year olds: getfenek.com/abc\n\n{' '.join(tags)}")
        post['tags'] = tags
    elif slug == 'fenek' and post.get('tiktok'):
        hope = _pick(FENEK, title)
        tags = FENEK_EXAM if re.search(r'9\. ?s[ıi]n[ıi]f', title, re.I) else FENEK_TAGS
        post['tiktok'] = (f"{_strip(post['tiktok']).splitlines()[0].strip()}\n\n{hope}\n\n📌 Kaydet, yarın tekrar et\n💬 Hangisi sana yeniydi? Yoruma yaz\n🦊 Her gün ücretsiz pratik: getfenek.com\n\n{' '.join(tags)}")
        head, sep, rest = post.get('instagram', '').partition('\n\n')
        if sep:
            post['instagram'] = f"{head}\n\n{hope}\n\n{rest}"
    return post
