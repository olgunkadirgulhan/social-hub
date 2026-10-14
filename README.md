# social-hub (özel)
10 kanalın günlük videolarını (kanal repolarındaki `social-*` artifact'ları) Instagram Reels + TikTok'a koyar.
- `publish.py` — saatlik (Actions `publish`), yuva saatleri `channels.json`'da (UTC). İlk 7 gün hesap başına günde 1.
- `connect.py` — yerelde hesap bağlama: `python3 connect.py ig bloop`, `python3 connect.py tt bloop`, `python3 connect.py status`.
- Token'lar `tokens.enc` (Fernet). Anahtar: secret `SOCIAL_KEY` = `~/Documents/Fenek-Gizli/social/key.txt`.
- TikTok: `vars.TT_MODE` boş/`inbox` = taslak bildirime düşer (Telegram'a açıklama gelir); denetimden sonra `direct`.
Sadece resmi API'ler (Instagram API with Instagram Login, TikTok Content Posting API).
