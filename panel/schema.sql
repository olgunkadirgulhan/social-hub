CREATE TABLE IF NOT EXISTS accounts (
  slug TEXT PRIMARY KEY,
  open_id TEXT NOT NULL,
  display_name TEXT,
  avatar TEXT,
  tokens TEXT NOT NULL,          -- AES-GCM şifreli {access, refresh, expires, refresh_expires}
  connected_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS queue (
  id TEXT PRIMARY KEY,
  slug TEXT NOT NULL,
  channel TEXT,
  title TEXT,
  caption TEXT,
  size INTEGER,
  created INTEGER NOT NULL,
  status TEXT NOT NULL DEFAULT 'pending',   -- pending | processing | posted | failed | skipped
  publish_id TEXT,
  privacy TEXT,
  posted_at INTEGER,
  error TEXT
);
CREATE INDEX IF NOT EXISTS queue_status ON queue(status, created);
CREATE TABLE IF NOT EXISTS login_fail (ip TEXT NOT NULL, at INTEGER NOT NULL);
