#!/bin/bash
# Fenek Social panelini yayınlar (social.getfenek.com). Kullanıcı çalıştırır:  bash ~/Documents/social-hub/panel/deploy.sh
set -euo pipefail
cd "$(dirname "$0")"
export PATH=~/.local/opt/node/bin:$PATH
W=~/Projects/fenek-dil-kursu/tools/node_modules/.bin/wrangler
GIZLI=~/Documents/Fenek-Gizli/social
PANEL=$GIZLI/panel.json

# 1) D1 + R2 (yoksa oluştur)
if grep -q REPLACE_D1_ID wrangler.toml; then
  ID=$($W d1 list --json | python3 -c "import sys,json;print(next((d['uuid'] for d in json.load(sys.stdin) if d['name']=='fenek-social'),''))")
  [ -z "$ID" ] && ID=$($W d1 create fenek-social 2>&1 | grep -oE '[0-9a-f]{8}-[0-9a-f-]{27}' | head -1)
  [ -z "$ID" ] && { echo "✗ D1 oluşturulamadı"; exit 1; }
  sed -i '' "s/REPLACE_D1_ID/$ID/" wrangler.toml
fi
$W r2 bucket list 2>/dev/null | grep -q "fenek-social-videos" || $W r2 bucket create fenek-social-videos
$W d1 execute fenek-social --remote --file schema.sql -y >/dev/null

# 2) gizli değerler (bir kere üretilir, Fenek-Gizli/social/panel.json'da saklanır)
python3 - "$PANEL" "$GIZLI/apps.json" <<'EOF'
import json, os, secrets, sys
p, apps = sys.argv[1], json.load(open(sys.argv[2]))
d = json.load(open(p)) if os.path.exists(p) else {}
d.setdefault('ADMIN_PASSWORD', '-'.join(secrets.token_hex(3) for _ in range(4)))
d.setdefault('QUEUE_SECRET', secrets.token_urlsafe(32))
d.setdefault('APP_KEY', secrets.token_urlsafe(32))
d['TT_CLIENT_KEY'], d['TT_CLIENT_SECRET'] = apps['tt_client_key'], apps['tt_client_secret']
json.dump(d, open(p, 'w'), indent=1); os.chmod(p, 0o600)
EOF

# 3) yayınla + secrets
$W deploy
$W secret bulk "$PANEL"
python3 -c "import json;print(json.load(open('$PANEL'))['QUEUE_SECRET'],end='')" | gh secret set SOCIAL_PANEL_SECRET -R olgunkadirgulhan/social-hub

echo
echo "✓ Panel yayında: https://social.getfenek.com"
echo "  Panel şifresi: $(python3 -c "import json;print(json.load(open('$PANEL'))['ADMIN_PASSWORD'])")"
echo "  (Şifre burada da kayıtlı: $PANEL)"
