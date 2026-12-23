CREATE TABLE users (
  id INTEGER PRIMARY KEY,
  username TEXT NOT NULL UNIQUE COLLATE NOCASE,
  email TEXT NOT NULL UNIQUE COLLATE NOCASE,
  password_hash TEXT NOT NULL
);

-- starts_at is the local time at the meeting point, 'YYYY-MM-DD HH:MM'.
-- Sample outings have no host account, only a host_name.
CREATE TABLE outings (
  id INTEGER PRIMARY KEY,
  host_id INTEGER REFERENCES users(id),
  host_name TEXT,
  title TEXT NOT NULL,
  kind TEXT NOT NULL,
  place TEXT NOT NULL,
  starts_at TEXT NOT NULL,
  notes TEXT NOT NULL DEFAULT '',
  lat REAL,
  lon REAL,
  cancelled INTEGER NOT NULL DEFAULT 0,
  CHECK ((host_id IS NULL) <> (host_name IS NULL))
);
CREATE INDEX outings_starts_at ON outings(starts_at);

CREATE TABLE joins (
  user_id INTEGER NOT NULL REFERENCES users(id),
  outing_id INTEGER NOT NULL REFERENCES outings(id) ON DELETE CASCADE,
  PRIMARY KEY (user_id, outing_id)
);

CREATE TABLE saves (
  user_id INTEGER NOT NULL REFERENCES users(id),
  outing_id INTEGER NOT NULL REFERENCES outings(id) ON DELETE CASCADE,
  PRIMARY KEY (user_id, outing_id)
);

CREATE TABLE messages (
  id INTEGER PRIMARY KEY,
  outing_id INTEGER NOT NULL REFERENCES outings(id) ON DELETE CASCADE,
  user_id INTEGER NOT NULL REFERENCES users(id),
  body TEXT NOT NULL,
  created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%d %H:%M', 'now'))
);
CREATE INDEX messages_outing ON messages(outing_id);

CREATE TABLE login_failures (
  who TEXT NOT NULL,
  at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX login_failures_who ON login_failures(who, at);
