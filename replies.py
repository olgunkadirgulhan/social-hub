"""Instagram yorumlarına kısa, kanal diline uygun cevaplar (2026-11-11). Her yorum bir kez; kendi yorumlarımız ve cevaplanmışlar atlanır.
Link yok, satış yok, aynı cevap art arda tekrarlanmaz. Çalışma: publish workflow'unda gönderiden sonra. Env: SOCIAL_KEY, ONLY, DRY=1."""
import json
import os
import random
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests

import ig
import vault

ROOT = Path(__file__).resolve().parent
STATE = ROOT / 'state.json'
PER_ACCOUNT = 15
R = {
    'paw': {'cat': ['Team cat 🐱 noted! Who wins next round?', 'Cat squad 🐱 holding strong!', 'One more vote for the cats 🐱'],
            'dog': ['Team dog 🐶 noted! Who wins next round?', 'Dog squad 🐶 holding strong!', 'One more vote for the dogs 🐶'],
            'q': ['Good question! 🐾 Stay tuned for the next battle.', 'Great one! 🐾 More rivals coming every day.'],
            'any': ['Thanks for watching! 🐾 Team cat or team dog?', 'Love it! 🐾 Who should battle next?', 'Thanks! 🐾 New battle every day.']},
    'fenek': {'q': ['Güzel soru! 🦊 Profildeki linkten Fenek ile her gün ücretsiz pratik yapabilirsin.', 'Harika soru! 🦊 Fenek uygulamasında bu konuyu her gün çalışabilirsin, link profilde.'],
              'any': ['Teşekkürler! 🦊 Her gün düzenli çalışmak için Fenek uygulaması profildeki linkte.', 'Çok güzel! 🦊 Profildeki linkten Fenek ile günlük pratiğe devam edebilirsin.', 'Süpersin! 🦊 Fenek uygulamasıyla her gün birkaç dakika çalışabilirsin, link profilde.']},
    'fenek_en': {'q': ['Great question! 🦊 You can practise this daily for free in the Fenek app, link in bio.', 'Good one! 🦊 Practise a few minutes every day with Fenek, link in bio.'],
                 'any': ['Thank you! 🦊 You can keep practising daily with the free Fenek app, link in bio.', 'Love it! 🦊 Say them out loud once more, and practise daily with Fenek (link in bio).', 'Great job! 🦊 Keep going with daily lessons in the Fenek app, link in bio.']},
    '_': {'q': ['Good question! Stay tuned 🙌'], 'any': ['Thanks for watching! 🙌', 'Thank you! 🙌 New video every day.']},
}


R['english'] = R['fenek_en']
R['brasil'] = {'q': ['Ótima pergunta! 🦊 Você pode praticar todo dia de graça com o app Fenek, link na bio.'],
               'any': ['Obrigado! 🦊 Continue praticando todo dia com o app Fenek grátis, link na bio.', 'Mandou bem! 🦊 Repita as palavras em voz alta; o app grátis está no link da bio.']}
R['arabic'] = {'q': ['سؤال رائع! 🦊 يمكنك التدرّب يوميًا مجانًا مع تطبيق Fenek، الرابط في البايو.'],
               'any': ['شكرًا لك! 🦊 تابع التدرّب كل يوم مع تطبيق Fenek المجاني، الرابط في البايو.', 'رائع! 🦊 كرّر الكلمات بصوت عالٍ، والرابط في البايو للتطبيق المجاني.']}
AI_RULES = {
    'brasil': ('Fenek Brasil: account posting daily English vocabulary videos for Brazilians (English word + Portuguese meaning); free Fenek app via link in bio. '
               'Reply in the SAME language as the comment (Portuguese → Brazilian Portuguese). ALWAYS end with one short natural line that they can practise '
               'daily for free with the Fenek app, link in bio. Max 3 short sentences.'),
    'arabic': ('Fenek Arabic: account posting daily English vocabulary videos for Arabic speakers (English word + Arabic meaning); '
               'free Fenek app via link in bio. Reply in the SAME language as the comment (Arabic comment → Arabic, Egyptian-friendly MSA). '
               'ALWAYS end with one short natural line that they can practise daily for free with the Fenek app, link in bio. Max 3 short sentences.'),
    'english': ('Fenek English: account posting daily English practice videos (words, "I say / you say" speaking games, sentences) for learners worldwide; '
                'free Fenek app via link in bio. ALWAYS end with one short natural line that they can practise daily for free with the Fenek app, link in bio. '
                'Reply in the SAME language as the comment. Max 3 short sentences.'),
    'paw': 'Cat vs dog battle Shorts channel. Reply in English.',
    'fenek': ('Fenek: free language-learning app (English + German lessons), app name Fenek. Account posts every day: morning English practice '
              'videos, evening (20:00 Turkey time) Turkish-language German lessons. ALWAYS end with one short, natural, professional line (in the comment language, wording varied each time) that they can practise every day with the free Fenek app via the link in our bio, e.g. Turkish: \"Profildeki linkten Fenek ile her gün ücretsiz pratik yapabilirsin.\" English: \"You can practise daily for free with the Fenek app, link in bio.\" Max 3 short sentences total. Reply in the SAME language as the comment (Turkish comment → Turkish).'),
}


# Yorumda anahtar kelime → DM'den tıklanabilir link (Meta private reply; instagram_manage_messages izni gerekir).
# İzin yoksa ya da DM gitmezse normal herkese açık cevap yazılır. Yorum başına tek DM.
DM = {
    'brasil': {'key': re.compile(r'(?<![a-zà-ú])come+[çc]+a+r+(?![a-zà-ú])|\b(start|link)\b', re.I),
               'text': ('Oi! 🦊 Aqui está o seu link: https://getfenek.com/get?src=ig_pt_dm\n\nBônus, prompts para praticar inglês no ChatGPT:\n1) "Converse comigo em inglês nível básico e corrija meus erros em português."\n2) "Me dê 10 palavras em inglês sobre [tema] com uma frase curta cada."\n3) "Simule uma entrevista de emprego em inglês comigo."\n\nQuer criar seus próprios vídeos? O Fennec Studio transforma um texto em vídeo com voz em ~2 minutos 👉 https://fennecvideo.com/?src=ig_pt_dm'),
               'public': ['Te mandei o link por DM 🦊 Se não aparecer, veja as solicitações de mensagem.', 'Pronto! 🦊 Confira sua DM (ou as solicitações de mensagem).']},
    'arabic': {'key': re.compile(r'(?<![\u0600-\u06FF])[اأإآ]?ب[دذ]+[أاء]?(?![\u0600-\u06FF])|\b(start|link)\b', re.I),
               'text': ('أهلًا! 🦊 هذا هو الرابط: https://getfenek.com/get?src=ig_ar_dm\n\nهدية: أوامر لممارسة الإنجليزية مع ChatGPT:\n1) "تحدث معي بالإنجليزية بمستوى مبتدئ وصحّح أخطائي بالعربية."\n2) "أعطني 10 كلمات إنجليزية عن [موضوع] مع جملة قصيرة لكل كلمة."\n3) "قم بمحاكاة مقابلة عمل بالإنجليزية معي."\n\nتريد صنع فيديوهاتك الخاصة؟ Fennec Studio يحوّل النص إلى فيديو بصوت في دقيقتين تقريبًا 👉 https://fennecvideo.com/?src=ig_ar_dm'),
               'public': ['أرسلت لك الرابط في الرسائل 🦊 إذا لم تجده، تحقق من طلبات الرسائل.', 'تم! 🦊 تحقق من رسائلك (أو طلبات الرسائل).']},
    'english': {'key': re.compile(r'\b(start|link)\b', re.I),
                'text': ('Hi! 🦊 Here is your link: https://getfenek.com/get?src=ig_en_dm\n\nBonus, ChatGPT prompts to practise English:\n1) "Chat with me in simple English and correct my mistakes gently."\n2) "Give me 10 words about [topic] with one short sentence each."\n3) "Role-play a job interview in English with me."\n\nWant to make your own videos? Fennec Studio turns any text into a voiced video in ~2 minutes 👉 https://fennecvideo.com/?src=ig_en_dm'),
                'public': ['Sent you the link in DM 🦊 Check message requests if you don\'t see it.', 'Done! 🦊 Check your DMs (or message requests).']},
    # 12-20 kullanıcı: TÜM IG hesaplarında yorum→DM; hesaba özel prompt paketi + Fennec Studio ön planda
    'bloop': {'key': re.compile(r'\b(studio|prompts?)\b', re.I),
              'text': ("Hey! 🦊 Want to make funny cartoon Shorts like these? Here's the prompt pack:\n\n"
                       "1) Ideas: \"Give me 10 'normal person vs chaotic person' situations everyone relates to.\"\n"
                       "2) Script: \"Write a 30-sec cartoon skit: 2 characters, setup, escalation, twist ending, max 8 lines.\"\n"
                       "3) Characters: \"Give each character a one-line personality and a funny way of talking.\"\n"
                       "4) Hook: \"Rewrite the first line so nobody can scroll away.\"\n\n"
                       "Then paste the script into Fennec Studio: characters, voices and captions in ~2 minutes 👉 https://fennecvideo.com/?src=ig_bloop_dm") ,
              'public': ['Sent you the prompt pack in DM 🦊 Check message requests if you don\'t see it.', 'Done! 🦊 Check your DMs (or message requests).']},
    'paw': {'key': re.compile(r'\b(studio|prompts?)\b', re.I),
            'text': ("Hey! 🦊 Want to make cat vs dog battle Shorts like these? Here's the prompt pack:\n\n"
                     "1) Ideas: \"Give me 15 funny cat vs dog challenges (speed, sneaking, stealing food...).\"\n"
                     "2) Script: \"Write a 30-sec battle: 3 rounds, a narrator line per round, surprise winner.\"\n"
                     "3) Hook: \"Write 5 opening questions that make viewers pick a team.\"\n"
                     "4) Ending: \"End with a question that makes people comment.\"\n\n"
                     "Then paste it into Fennec Studio: visuals, voice and captions in ~2 minutes 👉 https://fennecvideo.com/?src=ig_paw_dm"),
            'public': ['Sent you the prompt pack in DM 🦊 Check message requests if you don\'t see it.', 'Done! 🦊 Check your DMs (or message requests).']},
    'abc': {'key': re.compile(r'\b(story|stories|abc|link)\b', re.I),
            'text': ("Hi! 🦊 Free letter games for your little one: https://getfenek.com/abc?src=ig_dm\n\n"
                     "Bonus: bedtime story prompts for ChatGPT:\n"
                     "1) \"Write a 1-minute bedtime story for a 4-year-old named [name] who loves [thing]. Calm, happy ending.\"\n"
                     "2) \"Use 5 words that start with the letter [B] and repeat them gently.\"\n"
                     "3) \"Add a funny animal friend and a small lesson about sharing.\"\n\n"
                     "Want it as a real cartoon video with a voice? Paste the story into Fennec Studio 👉 https://fennecvideo.com/?src=ig_abc_dm"),
            'public': ['Sent it to your DMs 🦊 Check message requests if you don\'t see it.', 'Done! 🦊 Check your DMs (or message requests).']},
    # 12-20 @fennecvideo kaydırmalı gönderiler: 'PROMPTS yaz' → prompt paketi DM'den (≤1000 karakter)
    'studio': {'key': re.compile(r'\b(prompts?|guide|link|send|studio)\b', re.I),
               'text': ("Here's your faceless YouTube prompt pack 🦊\n\n"
                        "1) Niche: \"List 15 faceless niches with high ad rates + 3 title examples each.\"\n"
                        "2) Ideas: \"Give me 20 [niche] questions people search that big channels haven't covered.\"\n"
                        "3) Hook: \"Write 5 opening lines for a Short about [topic] that create a question.\"\n"
                        "4) Script: \"60-sec Shorts script on [topic]: hook, 3 surprising facts, twist, loop ending.\"\n"
                        "5) Human tone: \"Rewrite like a curious friend. Short sentences, no AI clichés.\"\n"
                        "6) Plan: \"30-day upload calendar for a new [niche] channel, 1 Short a day.\"\n\n"
                        "Then paste your script into Fennec Studio: voice, visuals and captions in ~2 minutes 👉 https://fennecvideo.com/?src=ig_dm"),
               'public': ['Sent it to your DMs 🦊 Check message requests if you don\'t see it.', 'Done! 🦊 Check your DMs (or message requests).']},
    # ş/s, Ş/S, harf uzatma (başlaaa), 'başlat', 'b a ş l a', büyük/küçük harf fark etmez. 'başta' gibi başka kelimeler tetiklemez.
    'fenek': {'key': re.compile(r'(?<![a-zçğıöşü])b\W?a+\W?[şsŞS]+\W?l+\W?a+t?(?![a-zçğıöşü])', re.I),
              'text': ('Merhaba! 🦊 İstediğin link burada: https://getfenek.com/get?src=ig_dm\n\nBonus, ChatGPT ile Almanca pratik promptları:\n1) "Benimle A1 seviyesinde Almanca sohbet et, hatalarımı Türkçe açıkla."\n2) "Bana [konu] hakkında 10 Almanca kelime ver, her biriyle kısa bir cümle kur."\n3) "Benimle Almanca iş görüşmesi provası yap."\n\nKendi videolarını yapmak ister misin? Fennec Studio yazdığın metni ~2 dakikada sesli videoya çevirir 👉 https://fennecvideo.com/?src=ig_fenek_dm'),
              'public': ['Linki DM\'den gönderdim 🦊 Görünmüyorsa mesaj isteklerine bak.', 'Gönderdim! 🦊 DM kutuna ya da mesaj isteklerine bakabilirsin.']},
}


def send_dm(G, tok, slug, c):
    """Anahtar kelime varsa DM yollar; gittiyse yoruma yazılacak kısa cevabı, yoksa None döner."""
    d = DM.get(slug)
    if not d or not d['key'].search(c.get('text', '')):
        return None
    try:
        ig._ok(requests.post(f'{G}/{ig.VER}/me/messages', timeout=30, params={'access_token': tok},
                             json={'recipient': {'comment_id': c['id']}, 'message': {'text': d['text']}}))
        return random.choice(d['public'])
    except Exception as e:  # noqa: BLE001
        print(f'{slug}: DM gitmedi {e}')
        return None


DM_RULES = {
    'brasil': ('You answer Instagram DIRECT MESSAGES for Fenek Brasil (free app to learn English for Brazilians, Android+iPhone). Download link: '
               'https://getfenek.com/get?src=ig_pt_dm . Warm, max 3 sentences, reply in the message language (Portuguese → Brazilian Portuguese). '
               'Give the link once if they want to learn. Never invent prices, features or promises; if unsure say a team member will reply. Spam/rude/meaningless → SKIP.'),
    'arabic': ('You answer Instagram DIRECT MESSAGES for Fenek Arabic (free app to learn English for Arabic speakers, Android+iPhone). '
               'Download link: https://getfenek.com/get?src=ig_ar_dm . Warm, max 3 sentences, reply in the message language (Arabic → Arabic). '
               'Give the link once if they want to learn. Never invent prices, features or promises; if unsure say a team member will reply. Spam/rude/meaningless → SKIP.'),
    'english': ('You answer Instagram DIRECT MESSAGES for Fenek English (free app to learn English, Android+iPhone). Download link: '
                'https://getfenek.com/get?src=ig_en_dm . Warm, max 3 sentences, reply in the message language; give the link once if they want to learn. '
                'Never invent prices, features or promises; if unsure say a team member will reply. Spam/rude/meaningless → SKIP.'),
    'fenek': ('You answer Instagram DIRECT MESSAGES for Fenek, a free language-learning app (German + English lessons, Turkish UI available, '
              'Android+iPhone). Download link: https://getfenek.com/get . Be warm and short (max 3 sentences), reply in the message language. '
              'Answer what they ask; if they want to learn or ask where/how, give the link once. Never invent prices, features or promises; '
              'if unsure say a team member will reply. Spam/rude/meaningless → SKIP.'),
}


def dm_replies(slug, acc, done, dry):
    """Gelen DM'lere kısa cevap (12-10). Son mesaj karşı taraftansa ve 24 saatten yeniyse; her mesaja bir kez."""
    if slug not in DM_RULES:
        return
    G, tok = ig.base(acc), acc['token']
    try:
        cs = ig._ok(requests.get(f'{G}/{ig.VER}/me/conversations', timeout=30, params={
            'platform': 'instagram', 'limit': 20, 'access_token': tok,
            'fields': 'participants,messages.limit(1){id,from,message,created_time}'}))['data']
    except Exception as e:  # noqa: BLE001
        print(f'{slug}: DM listesi alınamadı {e}'); return
    from datetime import datetime, timedelta, timezone
    cutoff = datetime.now(timezone.utc) - timedelta(hours=23)
    for c in cs:
        m = ((c.get('messages') or {}).get('data') or [None])[0]
        if not m or m['id'] in done or (m.get('from') or {}).get('username') == acc['username'] or not m.get('message'):
            continue
        if datetime.fromisoformat(m['created_time'].replace('+0000', '+00:00')) < cutoff:
            done[m['id']] = 'eski'; continue
        msg = ai_reply(slug, '', m['message'], rules=DM_RULES[slug], links=True)
        if not msg or msg == 'SKIP':
            done[m['id']] = 'atla'; continue   # cevap üretilemedi → insan bakar
        print(f'{slug}: DM cevaplanıyor')   # repo herkese açık: içerik ve kullanıcı adı loga/state'e yazılmaz
        if dry:
            continue
        try:
            ig._ok(requests.post(f'{G}/{ig.VER}/me/messages', timeout=30, params={'access_token': tok},
                                 json={'recipient': {'id': m['from']['id']}, 'message': {'text': msg}}))
            done[m['id']] = 'dm'
        except Exception as e:  # noqa: BLE001
            print(f'{slug}: DM cevabı gitmedi {e}')


def ai_reply(slug, caption, text, rules=None, links=False):
    """Ücretsiz Cloudflare Workers AI (studio-ai.getfenek.com/llm, STUDIO_AI_KEY). Yorumu anlayıp cevap; olmazsa None → şablon."""
    key = os.environ.get('STUDIO_AI_KEY')
    if not key or not text.strip():
        return None
    p = (rules + ' Write ONLY the final reply between <r> and </r>.\n\nMessage: ' + text[:600]) if rules else (
         'You reply to Instagram comments for a small brand account. ' + AI_RULES.get(slug, 'Reply in the comment language.') +
         ' Read what the person actually says: answer questions honestly, acknowledge complaints/feedback (e.g. "too hard" -> '
         'empathise + give one tiny tip), thank compliments. Max 2 short sentences (plus the app line if asked above), max 1 emoji (🦊 for Fenek). '
         'No links, no hashtags, no prices, never invent facts or promises. If the comment is spam, rude or meaningless, the reply is SKIP. '
         'Write ONLY the final reply between <r> and </r>.\n\n'
         f'Post caption: {caption[:300]}\nComment: {text[:500]}')
    try:
        r = requests.post('https://studio-ai.getfenek.com/llm', timeout=90, headers={'X-Studio-Key': key},
                          json={'prompt': p, 'max_tokens': 200})
        r.raise_for_status()
        found = re.findall(r'<r>(.*?)</r>', r.json().get('text', ''), re.S)
        out = found[-1].strip().strip('"') if found else ''
        if 'SKIP' in (out or r.json().get('text', '')[-40:]):
            return 'SKIP'                                  # spam/anlamsız → cevap yok
        return out if out and (links or 'http' not in out) and '<' not in out and len(out) < 300 else None
    except Exception as e:  # noqa: BLE001
        print(f'ai cevap yok ({e}) → şablon')
        return None


def pick(slug, text, last):
    t = text.lower()
    # fenek hesabı global (12-02): Türkçe yorum → Türkçe, diğerleri İngilizce
    if slug == 'fenek' and not (re.search(r'[çğıöşüÇĞİÖŞÜ]', text) or any(w in t.split() for w in ('almanca', 'teşekkür', 'tesekkur', 'merhaba', 've', 'bir', 'çok', 'cok'))):
        slug = 'fenek_en'
    bank = R.get(slug, R['_'])
    kind = 'any'
    if slug == 'paw' and (re.search(r'\b1\b', t) or any(w in t for w in ('cat', 'kedi', '🐱', '🐈'))):
        kind = 'cat'
    elif slug == 'paw' and (re.search(r'\b2\b', t) or any(w in t for w in ('dog', 'köpek', '🐶', '🐕'))):
        kind = 'dog'
    elif '?' in t:
        kind = 'q'
    opts = [o for o in bank.get(kind, bank['any']) if o != last] or bank['any']
    return random.choice(opts)


def main():
    only = [s for s in os.environ.get('ONLY', '').split(',') if s]
    dry = os.environ.get('DRY') == '1'
    state = json.loads(STATE.read_text(encoding='utf-8')) if STATE.exists() else {}
    done = state.setdefault('replied', {})
    data = vault.load()
    if os.environ.get('GITHUB_ACTIONS'):   # yalnız Actions loglarında maskele; yerelde ekrana basma
        for s in vault.secrets(data):
            print(f'::add-mask::{s}')
    def one(slug, acc):   # 12-23: hesaplar paralel (Actions dakikası)
        if only and slug not in only:
            return
        G, tok, n, last = ig.base(acc), acc['token'], 0, None
        try:   # kullanıcı adı değişebiliyor (deutschlandwegs→getfenek 12-02): canlı al, kendi yorumumuza cevap verme
            acc['username'] = ig._ok(requests.get(f"{G}/{ig.VER}/{acc['user_id']}", timeout=30,
                                                  params={'fields': 'username', 'access_token': tok}))['username']
        except Exception as e:  # noqa: BLE001
            print(f'{slug}: kullanıcı adı alınamadı {e}'); return
        try:
            media = ig._ok(requests.get(f"{G}/{ig.VER}/{acc['user_id']}/media", timeout=30,
                                        params={'fields': 'id,caption', 'limit': 12, 'access_token': tok}))['data']
        except Exception as e:  # noqa: BLE001
            print(f'{slug}: medya alınamadı {e}'); return
        for m in media:
            if n >= PER_ACCOUNT:
                break
            try:
                cs = ig._ok(requests.get(f"{G}/{ig.VER}/{m['id']}/comments", timeout=30, params={
                    'fields': 'id,text,username,replies{id,username,text}', 'limit': 50, 'access_token': tok}))['data']
            except Exception as e:  # noqa: BLE001
                print(f'{slug}: yorumlar alınamadı {e}'); continue
            for c in cs:
                if n >= PER_ACCOUNT:
                    break
                if c.get('username') == acc['username']:
                    continue
                rs = (c.get('replies') or {}).get('data', [])
                target, mention = c, ''
                if c['id'] in done or any(r.get('username') == acc['username'] for r in rs):
                    done.setdefault(c['id'], 'zaten')
                    # konuşma devam ediyor mu? Son cevap bizden değilse ve cevaplanmadıysa ona cevap ver (12-02)
                    lr = rs[-1] if rs else None
                    if not lr or lr.get('username') == acc['username'] or lr['id'] in done:
                        continue
                    target, mention = lr, f"@{lr.get('username')} "
                msg = (None if dry else send_dm(G, tok, slug, target)) or ai_reply(slug, m.get('caption') or '', target.get('text', '')) or pick(slug, target.get('text', ''), last)
                if msg == 'SKIP':
                    done[target['id']] = 'atla'; continue
                print(f"{slug}: @{target.get('username')}: {target.get('text', '')[:60]!r} → {msg}")
                if dry:
                    continue
                try:   # IG'de cevaplar tek seviye: hep ana yoruma yazılır, takip cevabında @kullanıcı eklenir
                    ig._ok(requests.post(f"{G}/{ig.VER}/{c['id']}/replies", timeout=30, data={'message': mention + msg, 'access_token': tok}))
                    done[target['id']] = msg; last = msg; n += 1
                except Exception as e:  # noqa: BLE001
                    print(f'{slug}: cevap yazılamadı {e}')
        dm_replies(slug, acc, done, dry)

    def safe(item):
        try:
            one(*item)
        except Exception as e:  # noqa: BLE001
            print(f'{item[0]}: beklenmeyen hata {type(e).__name__}: {e}')
    with ThreadPoolExecutor(8) as ex:
        list(ex.map(safe, data['ig'].items()))
    if len(done) > 5000:   # dosya şişmesin
        state['replied'] = dict(list(done.items())[-3000:])
    STATE.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding='utf-8')


if __name__ == '__main__':
    main()
