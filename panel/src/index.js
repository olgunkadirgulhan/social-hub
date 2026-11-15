// Fenek Social: kanal videolarını TikTok'a kullanıcının tek tek onayıyla gönderir (Content Posting API, Direct Post).
// TikTok kuralları: gönderi ekranında creator_info güncel çekilir; gizlilik varsayılansız seçilir; etkileşim kutuları
// varsayılan kapalı; ticari içerik bildirimi; müzik kullanım onayı metni; önizleme; işlem sürüyor uyarısı.
// Secrets: TT_CLIENT_KEY, TT_CLIENT_SECRET, ADMIN_PASSWORD, QUEUE_SECRET, APP_KEY

const TT = 'https://open.tiktokapis.com/v2';
const SCOPES = 'user.info.basic,video.publish,video.upload';
const DAY = 86400;
const enc = new TextEncoder();

// ---------- küçük yardımcılar ----------
const b64u = buf => btoa(String.fromCharCode(...new Uint8Array(buf))).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
const unb64u = s => Uint8Array.from(atob(s.replace(/-/g, '+').replace(/_/g, '/') + '==='.slice((s.length + 3) % 4)), c => c.charCodeAt(0));
const now = () => Math.floor(Date.now() / 1000);
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

async function hmac(env, msg) {
  const k = await crypto.subtle.importKey('raw', enc.encode(env.APP_KEY), { name: 'HMAC', hash: 'SHA-256' }, false, ['sign']);
  return b64u(await crypto.subtle.sign('HMAC', k, enc.encode(msg)));
}
function same(a, b) {
  if (typeof a !== 'string' || typeof b !== 'string' || a.length !== b.length) return false;
  let d = 0; for (let i = 0; i < a.length; i++) d |= a.charCodeAt(i) ^ b.charCodeAt(i); return d === 0;
}
async function aesKey(env) {
  const raw = await crypto.subtle.digest('SHA-256', enc.encode('tok:' + env.APP_KEY));
  return crypto.subtle.importKey('raw', raw, 'AES-GCM', false, ['encrypt', 'decrypt']);
}
async function seal(env, obj) {
  const iv = crypto.getRandomValues(new Uint8Array(12));
  const ct = await crypto.subtle.encrypt({ name: 'AES-GCM', iv }, await aesKey(env), enc.encode(JSON.stringify(obj)));
  return b64u(iv) + '.' + b64u(ct);
}
async function open(env, s) {
  const [iv, ct] = s.split('.');
  return JSON.parse(new TextDecoder().decode(await crypto.subtle.decrypt({ name: 'AES-GCM', iv: unb64u(iv) }, await aesKey(env), unb64u(ct))));
}
function cookies(req) {
  const out = {};
  for (const p of (req.headers.get('cookie') || '').split(';')) { const i = p.indexOf('='); if (i > 0) out[p.slice(0, i).trim()] = p.slice(i + 1).trim(); }
  return out;
}
const cookie = (name, val, maxAge) => `${name}=${val}; Path=/; Max-Age=${maxAge}; HttpOnly; Secure; SameSite=Lax`;

function html(body, nonce, status = 200, headers = {}) {
  return new Response(body, { status, headers: {
    'content-type': 'text/html; charset=utf-8', 'cache-control': 'no-store', 'x-frame-options': 'DENY',
    'referrer-policy': 'same-origin', 'x-content-type-options': 'nosniff',
    'content-security-policy': `default-src 'none'; img-src 'self' https: data:; media-src 'self'; style-src 'unsafe-inline'; script-src 'nonce-${nonce}'; connect-src 'self'; form-action 'self' https://www.tiktok.com; base-uri 'none'; frame-ancestors 'none'`,
    ...headers } });
}
const json = (obj, status = 200) => new Response(JSON.stringify(obj), { status, headers: { 'content-type': 'application/json', 'cache-control': 'no-store' } });
const redirect = (loc, headers = {}) => new Response(null, { status: 302, headers: { location: loc, ...headers } });

// ---------- oturum ----------
async function session(req, env) {
  const v = cookies(req).fs;
  if (!v) return false;
  const [exp, sig] = v.split('.');
  return Number(exp) > now() && same(sig, await hmac(env, 's.' + exp));
}
const linkToken = (env, id) => hmac(env, 'p.' + id);
async function canSee(req, env, id, url) {
  if (await session(req, env)) return true;
  const t = url.searchParams.get('t') || req.headers.get('x-t');
  return !!t && same(t, await linkToken(env, id));
}
function sameOrigin(req, env) {
  // no-referrer altında tarayıcı form POST'unda "Origin: null" gönderir; önce Sec-Fetch-Site'a bak
  const sfs = req.headers.get('sec-fetch-site');
  if (sfs) return sfs === 'same-origin' || sfs === 'none';
  const o = req.headers.get('origin');
  return !o || o === env.ORIGIN || o === new URL(req.url).origin;
}

// ---------- TikTok ----------
async function tt(path, token, body) {
  const r = await fetch(TT + path, { method: 'POST', headers: { authorization: `Bearer ${token}`, 'content-type': 'application/json; charset=UTF-8' }, body: JSON.stringify(body || {}) });
  const j = await r.json().catch(() => ({}));
  const err = j.error || {};
  if (!r.ok || (err.code && err.code !== 'ok')) throw new Error(`${err.code || r.status}: ${err.message || 'TikTok error'}`);
  return j.data || {};
}
async function tokenCall(env, form) {
  const r = await fetch(TT + '/oauth/token/', { method: 'POST', headers: { 'content-type': 'application/x-www-form-urlencoded' },
    body: new URLSearchParams({ client_key: env.TT_CLIENT_KEY, client_secret: env.TT_CLIENT_SECRET, ...form }) });
  const j = await r.json();
  if (!j.access_token) throw new Error(`token: ${j.error || r.status} ${j.error_description || ''}`);
  return { access: j.access_token, refresh: j.refresh_token, open_id: j.open_id,
           expires: now() + Number(j.expires_in), refresh_expires: now() + Number(j.refresh_expires_in || 0) };
}
async function accessFor(env, slug) {
  const row = await env.DB.prepare('SELECT * FROM accounts WHERE slug = ?').bind(slug).first();
  if (!row) throw new Error(`no TikTok account connected for "${slug}"`);
  let t = await open(env, row.tokens);
  if (t.expires - now() < 300) {
    t = { ...t, ...(await tokenCall(env, { grant_type: 'refresh_token', refresh_token: t.refresh })) };
    await env.DB.prepare('UPDATE accounts SET tokens = ? WHERE slug = ?').bind(await seal(env, t), slug).run();
  }
  return { row, access: t.access };
}

// ---------- sayfalar ----------
const CSS = `*{box-sizing:border-box}body{margin:0;font:16px/1.5 system-ui,-apple-system,Segoe UI,Roboto,sans-serif;background:#f6f6f8;color:#111}
main{max-width:560px;margin:0 auto;padding:16px}h1{font-size:22px;margin:8px 0 16px}h2{font-size:17px;margin:20px 0 8px}
.card{background:#fff;border-radius:14px;padding:16px;margin:0 0 14px;box-shadow:0 1px 3px rgba(0,0,0,.08)}
.row{display:flex;align-items:center;gap:10px}.av{width:40px;height:40px;border-radius:50%;object-fit:cover;background:#ddd}
.muted{color:#666;font-size:14px}.btn{display:inline-block;border:0;border-radius:10px;padding:12px 16px;font:600 16px system-ui;background:#fe2c55;color:#fff;text-decoration:none;cursor:pointer}
.btn.sec{background:#eee;color:#111}.btn:disabled{opacity:.45;cursor:not-allowed}.full{width:100%}
select,textarea,input[type=password],input[type=text]{width:100%;font:16px system-ui;padding:10px;border:1px solid #ccc;border-radius:10px;background:#fff}
textarea{min-height:110px}label.chk{display:flex;gap:10px;align-items:flex-start;margin:8px 0}label.chk input{margin-top:4px;width:18px;height:18px}
video{width:100%;max-height:60vh;border-radius:12px;background:#000}.note{font-size:13px;color:#555;margin:6px 0}
.err{color:#b00020}.ok{color:#08754b}a{color:#0a58ca}ul{padding-left:18px}.pill{font-size:12px;background:#eee;border-radius:99px;padding:2px 8px}`;

function page(title, body, nonce, script = '') {
  return `<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex"><title>${esc(title)} · Fenek Social</title><style>${CSS}</style></head>
<body><main>${body}</main>${script ? `<script nonce="${nonce}">${script}</script>` : ''}</body></html>`;
}

function loginPage(nonce, msg = '') {
  return html(page('Sign in', `<h1>Fenek Social</h1><div class="card"><p class="muted">Publishing panel for the Fenek channels' own videos.</p>
<form method="post" action="/login"><input type="password" name="password" placeholder="Password" autocomplete="current-password" required>
<p><label class="chk"><input type="checkbox" name="remember" checked> Keep me signed in on this device</label></p>
${msg ? `<p class="err">${esc(msg)}</p>` : ''}<button class="btn full">Sign in</button></form></div>`, nonce), nonce);
}

async function dashboard(env, nonce, url) {
  const accts = (await env.DB.prepare('SELECT slug, display_name, avatar, connected_at FROM accounts ORDER BY slug').all()).results;
  const items = (await env.DB.prepare("SELECT * FROM queue WHERE status IN ('pending','processing','failed') ORDER BY created DESC LIMIT 50").all()).results;
  const done = (await env.DB.prepare("SELECT * FROM queue WHERE status IN ('posted','skipped') ORDER BY created DESC LIMIT 10").all()).results;
  const conn = url.searchParams.get('connected');
  const li = async it => `<div class="card"><div class="row"><b>${esc(it.channel || it.slug)}</b><span class="pill">${esc(it.status)}</span></div>
<div>${esc(it.title)}</div><p><a class="btn" href="/p/${it.id}">Review &amp; post</a> <a class="btn sec" href="/d/${it.id}" download>⬇ Download</a></p></div>`;
  return html(page('Dashboard', `<h1>Fenek Social</h1>
${conn ? `<p class="ok">✓ TikTok account connected for “${esc(conn)}”.</p>` : ''}
<h2>Videos waiting for review (${items.length})</h2>${items.length ? (await Promise.all(items.map(li))).join('') : '<p class="muted">Nothing waiting. New videos appear here when a channel publishes one.</p>'}
<h2>Connected TikTok accounts</h2><div class="card">${accts.map(a => `<div class="row" style="margin:6px 0">${a.avatar ? `<img class="av" src="${esc(a.avatar)}" alt="">` : '<span class="av"></span>'}
<div><b>${esc(a.display_name)}</b><div class="muted">channel: ${esc(a.slug)}</div></div></div>`).join('') || '<p class="muted">None yet.</p>'}
<form method="get" action="/connect" style="margin-top:12px"><input type="text" name="slug" placeholder="channel id, e.g. paw" pattern="[a-z0-9_-]{2,20}" required>
<p><button class="btn sec full">Connect a TikTok account</button></p></form></div>
${done.length ? `<h2>Recent</h2><div class="card"><ul>${done.map(d => `<li>${esc(d.channel || d.slug)}: ${esc(d.title)} <span class="pill">${esc(d.status)}${d.privacy ? ' · ' + esc(d.privacy) : ''}</span></li>`).join('')}</ul></div>` : ''}
<p><a href="/logout">Sign out</a></p>`, nonce), nonce);
}

function composer(item, t, nonce) {
  const q = t ? `?t=${encodeURIComponent(t)}` : '';
  const body = `<h1>Post to TikTok</h1>
<div class="card" id="who"><span class="muted">Loading account…</span></div>
<div class="card"><video id="vid" src="/v/${item.id}${q}#t=0.1" controls playsinline preload="metadata"></video>
<p class="note" id="dur"></p></div>
<div class="card"><h2 style="margin-top:0">Manual posting (until the app is approved)</h2>
<p class="note">1) Download the video. 2) Copy the caption. 3) In the TikTok app: + → Upload → pick the video, paste the caption, post. 4) Tap “I posted it”.</p>
<p><a class="btn" id="dl" href="/d/${item.id}${q}" download>⬇ Download video</a> <button class="btn sec" id="copycap" type="button">Copy caption</button></p>
<p><button class="btn sec" id="manual" type="button">✓ I posted it manually</button></p></div>
<div class="card">
<h2 style="margin-top:0">Caption</h2><textarea id="title" maxlength="2200">${esc(item.caption || item.title)}</textarea>
<h2>Who can view this video</h2>
<select id="privacy"><option value="" selected disabled>Select…</option></select>
<p class="note" id="privnote"></p>
<h2>Allow users to</h2>
<label class="chk"><input type="checkbox" id="c_comment"> <span>Comment <span class="note" id="n_comment"></span></span></label>
<label class="chk"><input type="checkbox" id="c_duet"> <span>Duet <span class="note" id="n_duet"></span></span></label>
<label class="chk"><input type="checkbox" id="c_stitch"> <span>Stitch <span class="note" id="n_stitch"></span></span></label>
<h2>Content disclosure</h2>
<label class="chk"><input type="checkbox" id="c_aigc" checked> <span>AI-generated content <span class="note">(adds TikTok's AI-generated label)</span></span></label>
<label class="chk"><input type="checkbox" id="c_disclose"> <span>Disclose video content <span class="note">(promotes yourself, a brand, product or service)</span></span></label>
<div id="discl" hidden style="margin-left:28px">
<label class="chk"><input type="checkbox" id="c_own"> <span>Your brand <span class="note">You are promoting yourself or your own business. The video will be labeled “Promotional content”.</span></span></label>
<label class="chk"><input type="checkbox" id="c_branded"> <span>Branded content <span class="note">You are promoting another brand or a third party. The video will be labeled “Paid partnership”.</span></span></label>
<p class="note err" id="disclmsg"></p></div>
<p class="note" id="consent"></p>
<button class="btn full" id="post" disabled>Post</button>
<p id="msg"></p>
<p style="text-align:center"><button class="btn sec" id="skip">Skip this video</button></p>
</div><p><a href="/">← Dashboard</a></p>`;
  const script = `const ID=${JSON.stringify(item.id)},T=${JSON.stringify(t || '')};
const $=s=>document.getElementById(s);const H=T?{'x-t':T}:{};
const LABEL={PUBLIC_TO_EVERYONE:'Everyone',MUTUAL_FOLLOW_FRIENDS:'Friends',FOLLOWER_OF_CREATOR:'Followers',SELF_ONLY:'Only me'};
let C=null,maxDur=0,dur=0,busy=false;
function consent(){const b=$('c_disclose').checked&&$('c_branded').checked;
$('consent').innerHTML='By posting, you agree to TikTok\\'s '+(b?'<a href="https://www.tiktok.com/legal/page/global/bc-policy/en" target="_blank" rel="noopener">Branded Content Policy</a> and ':'')+'<a href="https://www.tiktok.com/legal/page/global/music-usage-confirmation/en" target="_blank" rel="noopener">Music Usage Confirmation</a>.';}
function check(){const p=$('privacy').value,d=$('c_disclose').checked,own=$('c_own').checked,br=$('c_branded').checked;
const so=[...$('privacy').options].find(o=>o.value==='SELF_ONLY');if(so){so.disabled=d&&br;so.textContent=LABEL.SELF_ONLY+(d&&br?' (branded content cannot be private)':'');}
$('c_branded').disabled=p==='SELF_ONLY';$('privnote').textContent=p==='SELF_ONLY'&&d?'Branded content visibility cannot be set to private.':'';
$('disclmsg').textContent=d&&!own&&!br?'You need to indicate if your content promotes yourself, a third party, or both.':'';
const durOk=!maxDur||!dur||dur<=maxDur;
$('post').disabled=busy||!C||!p||(d&&!own&&!br)||!durOk||(p==='SELF_ONLY'&&d&&br);consent();}
['privacy','c_disclose','c_own','c_branded'].forEach(i=>$(i).addEventListener('change',()=>{$('discl').hidden=!$('c_disclose').checked;check();}));
$('vid').addEventListener('loadedmetadata',()=>{dur=$('vid').duration;if(maxDur){$('dur').textContent=dur>maxDur?'This video is longer than your account allows ('+maxDur+' s).':'';}check();});
fetch('/api/creator/'+ID,{headers:H}).then(r=>r.json()).then(j=>{if(j.error){$('who').innerHTML='<span class="err"></span>';$('who').firstChild.textContent=j.error;return;}
C=j.creator;maxDur=C.max_video_post_duration_sec||0;
$('who').innerHTML='<div class="row"><img class="av" alt=""><div><div class="muted">Posting to</div><b></b> <span class="muted"></span></div></div>';
$('who').querySelector('img').src=C.creator_avatar_url||'';$('who').querySelector('b').textContent=C.creator_nickname||'';$('who').querySelector('span.muted:last-child').textContent=C.creator_username?'@'+C.creator_username:'';
for(const v of C.privacy_level_options||[]){const o=document.createElement('option');o.value=v;o.textContent=LABEL[v]||v;$('privacy').appendChild(o);}
for(const k of ['comment','duet','stitch']){if(C[k+'_disabled']){$('c_'+k).disabled=true;$('n_'+k).textContent='(turned off in your TikTok settings)';}}
if(j.item.status==='posted'){busy=true;$('msg').innerHTML='<span class="ok">Already posted.</span>';}
check();}).catch(e=>{$('who').textContent='Could not load your TikTok account: '+e;});
async function poll(){const r=await fetch('/api/status/'+ID,{headers:H});const j=await r.json();
if(j.status==='posted'){$('msg').innerHTML='<span class="ok">✓ Posted. It is now on your TikTok profile.</span>';return;}
if(j.status==='failed'){busy=false;check();$('msg').innerHTML='<span class="err"></span>';$('msg').firstChild.textContent='Failed: '+(j.error||'unknown');return;}
setTimeout(poll,4000);}
$('post').addEventListener('click',async()=>{busy=true;check();$('msg').textContent='Uploading…';
const body={title:$('title').value,privacy:$('privacy').value,comment:$('c_comment').checked,duet:$('c_duet').checked,stitch:$('c_stitch').checked,
aigc:$('c_aigc').checked,own:$('c_disclose').checked&&$('c_own').checked,branded:$('c_disclose').checked&&$('c_branded').checked};
const r=await fetch('/api/post/'+ID,{method:'POST',headers:{...H,'content-type':'application/json'},body:JSON.stringify(body)});const j=await r.json();
if(j.error){busy=false;check();$('msg').innerHTML='<span class="err"></span>';$('msg').firstChild.textContent=j.error;return;}
$('msg').textContent='Your video is being processed. It can take a few minutes to appear on your TikTok profile.';setTimeout(poll,3000);});
$('copycap').addEventListener('click',async()=>{try{await navigator.clipboard.writeText($('title').value);$('copycap').textContent='Copied ✓';}catch(e){$('title').select();}});
$('manual').addEventListener('click',async()=>{if(!confirm('Mark as posted manually?'))return;await fetch('/api/manual/'+ID,{method:'POST',headers:H});location.href='/';});
$('skip').addEventListener('click',async()=>{if(!confirm('Skip this video? It will not be posted to TikTok.'))return;
await fetch('/api/skip/'+ID,{method:'POST',headers:H});location.href='/';});
consent();`;
  return html(page('Post to TikTok', body, nonce, script), nonce);
}

// ---------- API ----------
async function apiQueue(req, env) {
  const auth = req.headers.get('authorization') || '';
  if (!same(auth, `Bearer ${env.QUEUE_SECRET}`)) return json({ error: 'unauthorized' }, 401);
  const f = await req.formData();
  const file = f.get('video');
  const slug = String(f.get('slug') || '');
  if (!file || typeof file === 'string' || !/^[a-z0-9_-]{2,20}$/.test(slug)) return json({ error: 'bad request' }, 400);
  const id = b64u(crypto.getRandomValues(new Uint8Array(9)));
  await env.VIDEOS.put(id, file.stream(), { httpMetadata: { contentType: 'video/mp4' } });
  await env.DB.prepare('INSERT INTO queue (id, slug, channel, title, caption, size, created) VALUES (?,?,?,?,?,?,?)')
    .bind(id, slug, String(f.get('channel') || ''), String(f.get('title') || '').slice(0, 300), String(f.get('caption') || '').slice(0, 2200), file.size, now()).run();
  // eski videoları sil (10 gün)
  const old = (await env.DB.prepare('SELECT id FROM queue WHERE created < ? AND size > 0').bind(now() - 10 * DAY).all()).results;
  for (const o of old) { await env.VIDEOS.delete(o.id); await env.DB.prepare("UPDATE queue SET size = 0, status = CASE WHEN status='pending' THEN 'skipped' ELSE status END WHERE id = ?").bind(o.id).run(); }
  return json({ id, url: `${env.ORIGIN}/p/${id}?t=${await linkToken(env, id)}` });
}

async function apiPost(env, item, body) {
  if (!['pending', 'failed'].includes(item.status)) throw new Error(`this video is already ${item.status}`);
  const { access } = await accessFor(env, item.slug);
  const c = await tt('/post/publish/creator_info/query/', access);
  if (!(c.privacy_level_options || []).includes(body.privacy)) throw new Error('please choose who can view this video');
  if (body.branded && body.privacy === 'SELF_ONLY') throw new Error('branded content cannot be private');
  const obj = await env.VIDEOS.get(item.id);
  if (!obj) throw new Error('video file expired');
  const buf = await obj.arrayBuffer(), size = buf.byteLength;
  const chunk = size <= 64e6 ? size : 10e6, n = Math.max(1, Math.floor(size / chunk));
  const d = await tt('/post/publish/video/init/', access, {
    post_info: { title: String(body.title || '').slice(0, 2200), privacy_level: body.privacy,
      disable_comment: c.comment_disabled || !body.comment, disable_duet: c.duet_disabled || !body.duet, disable_stitch: c.stitch_disabled || !body.stitch,
      brand_organic_toggle: !!body.own, brand_content_toggle: !!body.branded, is_aigc: !!body.aigc },
    source_info: { source: 'FILE_UPLOAD', video_size: size, chunk_size: chunk, total_chunk_count: n } });
  for (let i = 0; i < n; i++) {
    const a = i * chunk, b = i === n - 1 ? size : a + chunk;
    const r = await fetch(d.upload_url, { method: 'PUT', body: buf.slice(a, b), headers: { 'content-type': 'video/mp4', 'content-range': `bytes ${a}-${b - 1}/${size}` } });
    if (![200, 201, 206].includes(r.status)) throw new Error(`upload ${r.status}`);
  }
  await env.DB.prepare("UPDATE queue SET status='processing', publish_id=?, privacy=?, error=NULL WHERE id=?").bind(d.publish_id, body.privacy, item.id).run();
}

async function apiStatus(env, item) {
  if (item.status !== 'processing' || !item.publish_id) return { status: item.status, error: item.error };
  const { access } = await accessFor(env, item.slug);
  const s = await tt('/post/publish/status/fetch/', access, { publish_id: item.publish_id });
  if (s.status === 'PUBLISH_COMPLETE') {
    await env.DB.prepare("UPDATE queue SET status='posted', posted_at=? WHERE id=?").bind(now(), item.id).run();
    return { status: 'posted' };
  }
  if (s.status === 'FAILED') {
    await env.DB.prepare("UPDATE queue SET status='failed', error=? WHERE id=?").bind(s.fail_reason || 'failed', item.id).run();
    return { status: 'failed', error: s.fail_reason };
  }
  return { status: 'processing' };
}

// ---------- yönlendirme ----------
export default {
  async fetch(req, env) {
    const url = new URL(req.url);
    const p = url.pathname;
    const nonce = b64u(crypto.getRandomValues(new Uint8Array(12)));
    try {
      if (p === '/api/queue' && req.method === 'POST') return apiQueue(req, env);

      if (p === '/login' && req.method === 'POST') {
        if (!sameOrigin(req, env)) return loginPage(nonce, 'Please try again.');
        const ip = req.headers.get('cf-connecting-ip') || '';
        const fails = (await env.DB.prepare('SELECT COUNT(*) n FROM login_fail WHERE ip = ? AND at > ?').bind(ip, now() - 3600).first()).n;
        if (fails >= 10) return loginPage(nonce, 'Too many attempts. Try again in an hour.');
        const f = await req.formData();
        if (!same(String(f.get('password') || ''), env.ADMIN_PASSWORD)) {
          await env.DB.prepare('INSERT INTO login_fail (ip, at) VALUES (?, ?)').bind(ip, now()).run();
          return loginPage(nonce, 'Wrong password.');
        }
        const life = f.get('remember') ? 180 * DAY : DAY;
        const exp = now() + life;
        return redirect('/', { 'set-cookie': cookie('fs', `${exp}.${await hmac(env, 's.' + exp)}`, life) });
      }
      if (p === '/logout') return redirect('/', { 'set-cookie': cookie('fs', '', 0) });

      const m = p.match(/^\/(p|v|d|api\/creator|api\/post|api\/status|api\/skip|api\/manual)\/([A-Za-z0-9_-]{8,20})$/);
      if (m) {
        const [, kind, id] = m;
        if (!(await canSee(req, env, id, url))) return kind === 'p' ? loginPage(nonce) : json({ error: 'unauthorized' }, 401);
        if (req.method === 'POST' && !sameOrigin(req, env)) return json({ error: 'bad origin' }, 403);
        const item = await env.DB.prepare('SELECT * FROM queue WHERE id = ?').bind(id).first();
        if (!item) return kind === 'p' ? html(page('Not found', '<h1>Not found</h1><p><a href="/">Dashboard</a></p>', nonce), nonce, 404) : json({ error: 'not found' }, 404);
        if (kind === 'p') return composer(item, url.searchParams.get('t'), nonce);
        if (kind === 'd') {   // manual posting: save the video to the phone, post it from the TikTok app
          const obj = await env.VIDEOS.get(id);
          if (!obj) return new Response('expired', { status: 404 });
          const name = (String(item.channel || item.slug).replace(/[^A-Za-z0-9]+/g, '-') + '-' + id).slice(0, 60) + '.mp4';
          return new Response(obj.body, { headers: { 'content-type': 'video/mp4', 'content-length': String(obj.size), 'content-disposition': `attachment; filename="${name}"`, 'cache-control': 'private, max-age=3600' } });
        }
        if (kind === 'v') {
          const range = req.headers.get('range');
          const mt = range && range.match(/bytes=(\d+)-(\d*)/);
          const opts = mt ? { range: { offset: Number(mt[1]), ...(mt[2] ? { length: Number(mt[2]) - Number(mt[1]) + 1 } : {}) } } : {};
          const obj = await env.VIDEOS.get(id, opts);
          if (!obj) return new Response('expired', { status: 404 });
          const h = { 'content-type': 'video/mp4', 'accept-ranges': 'bytes', 'cache-control': 'private, max-age=3600' };
          if (mt) {
            const start = Number(mt[1]), end = mt[2] ? Number(mt[2]) : obj.size - 1;
            return new Response(obj.body, { status: 206, headers: { ...h, 'content-range': `bytes ${start}-${end}/${obj.size}`, 'content-length': String(end - start + 1) } });
          }
          return new Response(obj.body, { headers: { ...h, 'content-length': String(obj.size) } });
        }
        if (kind === 'api/creator') {
          try {
            const { row, access } = await accessFor(env, item.slug);
            const creator = await tt('/post/publish/creator_info/query/', access);
            return json({ item: { id: item.id, status: item.status, title: item.title }, creator, account: row.display_name });
          } catch (e) { return json({ error: String(e.message || e) }); }
        }
        if (kind === 'api/post' && req.method === 'POST') {
          try { await apiPost(env, item, await req.json()); return json({ ok: true }); }
          catch (e) {
            await env.DB.prepare("UPDATE queue SET status = CASE WHEN status='pending' THEN 'pending' ELSE 'failed' END, error=? WHERE id=?").bind(String(e.message || e), id).run();
            return json({ error: String(e.message || e) });
          }
        }
        if (kind === 'api/status') {
          try { return json(await apiStatus(env, item)); } catch (e) { return json({ status: 'processing', note: String(e.message || e) }); }
        }
        if (kind === 'api/manual' && req.method === 'POST') {
          await env.DB.prepare("UPDATE queue SET status='posted', privacy='manual' WHERE id=? AND status IN ('pending','failed')").bind(id).run();
          return json({ ok: true });
        }
        if (kind === 'api/skip' && req.method === 'POST') {
          await env.DB.prepare("UPDATE queue SET status='skipped' WHERE id=? AND status IN ('pending','failed')").bind(id).run();
          return json({ ok: true });
        }
        return json({ error: 'method' }, 405);
      }

      if (!(await session(req, env))) return loginPage(nonce);

      if (p === '/') return dashboard(env, nonce, url);
      if (p === '/connect') {
        const slug = url.searchParams.get('slug') || '';
        if (!/^[a-z0-9_-]{2,20}$/.test(slug)) return redirect('/');
        const n = b64u(crypto.getRandomValues(new Uint8Array(12)));
        const state = `${slug}.${n}.${await hmac(env, 'st.' + slug + '.' + n)}`;
        const q = new URLSearchParams({ client_key: env.TT_CLIENT_KEY, scope: SCOPES, response_type: 'code',
          redirect_uri: env.ORIGIN + '/callback', state, disable_auto_auth: '1' });
        return redirect('https://www.tiktok.com/v2/auth/authorize/?' + q, { 'set-cookie': cookie('fs_state', n, 900) });
      }
      if (p === '/callback') {
        const [slug, n, sig] = (url.searchParams.get('state') || '').split('.');
        if (!slug || !same(n, cookies(req).fs_state || '') || !same(sig, await hmac(env, 'st.' + slug + '.' + n)))
          return html(page('Error', '<h1>Connection expired</h1><p><a href="/">Try again</a></p>', nonce), nonce, 400);
        const code = url.searchParams.get('code');
        if (!code) return html(page('Cancelled', `<h1>Not connected</h1><p class="muted">${esc(url.searchParams.get('error_description') || url.searchParams.get('error') || '')}</p><p><a href="/">Dashboard</a></p>`, nonce), nonce, 400);
        const t = await tokenCall(env, { code, grant_type: 'authorization_code', redirect_uri: env.ORIGIN + '/callback' });
        const ui = await (await fetch(TT + '/user/info/?fields=open_id,avatar_url,display_name', { headers: { authorization: `Bearer ${t.access}` } })).json();
        const u = (ui.data && ui.data.user) || {};
        await env.DB.prepare(`INSERT INTO accounts (slug, open_id, display_name, avatar, tokens, connected_at) VALUES (?,?,?,?,?,?)
          ON CONFLICT(slug) DO UPDATE SET open_id=excluded.open_id, display_name=excluded.display_name, avatar=excluded.avatar, tokens=excluded.tokens, connected_at=excluded.connected_at`)
          .bind(slug, t.open_id, u.display_name || '', u.avatar_url || '', await seal(env, t), now()).run();
        return redirect('/?connected=' + encodeURIComponent(slug), { 'set-cookie': cookie('fs_state', '', 0) });
      }
      return html(page('Not found', '<h1>Not found</h1>', nonce), nonce, 404);
    } catch (e) {
      console.log('error', e && e.stack || e);
      return html(page('Error', '<h1>Something went wrong</h1><p><a href="/">Dashboard</a></p>', nonce), nonce, 500);
    }
  },
};
