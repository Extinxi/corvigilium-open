CREATE TABLE jobs (
  id INTEGER PRIMARY KEY,
  project TEXT NOT NULL,
  agent TEXT NOT NULL,
  model TEXT NOT NULL,
  goal TEXT NOT NULL,
  done_when TEXT NOT NULL,
  dont_touch TEXT NOT NULL DEFAULT '',
  max_steps INTEGER NOT NULL,
  max_minutes INTEGER NOT NULL,
  tries INTEGER NOT NULL DEFAULT 0 CHECK (tries <= 2),
  schedule_key TEXT UNIQUE,
  state TEXT NOT NULL DEFAULT 'waiting'
    CHECK (state IN ('waiting','running','paused','needs_you','done','partly','failed','stopped')),
  next_step TEXT,
  resume_at TEXT,
  answer TEXT,
  created TEXT NOT NULL,
  ended TEXT,
  CHECK (state <> 'paused' OR next_step IS NOT NULL)
);
CREATE UNIQUE INDEX one_writer ON jobs(project)
  WHERE state IN ('running','paused','needs_you') AND agent IN ('corvus','builder','operator','librarian');

CREATE TABLE events (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  at TEXT NOT NULL,
  type TEXT NOT NULL CHECK (type IN
    ('job_started','job_finished','job_failed','handoff',
     'file_changed','needs_you','needs_you_done')),
  project TEXT NOT NULL,
  to_project TEXT,
  agent TEXT,
  job INTEGER REFERENCES jobs(id),
  ask INTEGER REFERENCES asks(id),
  text TEXT NOT NULL,
  link TEXT,
  left_pc INTEGER NOT NULL DEFAULT 0 CHECK (left_pc IN (0,1)),
  CHECK (type <> 'handoff' OR to_project IS NOT NULL)
);
CREATE INDEX events_project ON events(project, id);
CREATE TRIGGER events_no_change BEFORE UPDATE ON events
  BEGIN SELECT RAISE(ABORT, 'the log is append-only'); END;
CREATE TRIGGER events_no_delete BEFORE DELETE ON events
  BEGIN SELECT RAISE(ABORT, 'the log is append-only'); END;

CREATE TABLE asks (
  id INTEGER PRIMARY KEY,
  job INTEGER REFERENCES jobs(id),
  project TEXT NOT NULL,
  question TEXT NOT NULL,
  action TEXT NOT NULL,
  action_hash TEXT NOT NULL,
  voice_ok INTEGER NOT NULL DEFAULT 0 CHECK (voice_ok IN (0,1)),
  answer TEXT CHECK (answer IN ('yes','no')),
  asked TEXT NOT NULL,
  answered TEXT
);

CREATE TABLE checks (
  day TEXT NOT NULL,
  source TEXT NOT NULL,
  result TEXT NOT NULL CHECK (result IN ('ok','empty','failed')),
  detail TEXT NOT NULL DEFAULT '',
  PRIMARY KEY (day, source)
);

CREATE TABLE said (
  id INTEGER PRIMARY KEY, at TEXT NOT NULL,
  who TEXT NOT NULL CHECK (who IN ('you','corvus')),
  text TEXT NOT NULL, model TEXT, rating INTEGER CHECK (rating IN (-1,1)), why TEXT,
  private INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE job_lessons (
  job INTEGER NOT NULL REFERENCES jobs(id), lesson TEXT NOT NULL, PRIMARY KEY (job, lesson)
);

CREATE TABLE calendar (
  uid TEXT PRIMARY KEY,
  title TEXT NOT NULL,
  starts TEXT NOT NULL, ends TEXT,
  all_day INTEGER NOT NULL DEFAULT 0 CHECK (all_day IN (0,1)),
  zone TEXT NOT NULL DEFAULT 'Europe/Oslo',
  repeats TEXT, except_dates TEXT NOT NULL DEFAULT '',
  remind_minutes INTEGER,
  project TEXT, place TEXT, details TEXT,
  source TEXT NOT NULL DEFAULT 'own', source_ref TEXT,
  changed TEXT NOT NULL,
  CHECK (ends IS NULL OR ends >= starts),
  CHECK (source = 'own' OR source_ref IS NOT NULL)
);

CREATE TABLE mail_accounts (
  id INTEGER PRIMARY KEY, address TEXT NOT NULL UNIQUE,
  method TEXT NOT NULL CHECK (method IN ('imap_password','imap_oauth','local_bridge')),
  host TEXT NOT NULL, port INTEGER NOT NULL,
  can_send INTEGER NOT NULL DEFAULT 0 CHECK (can_send IN (0,1)),
  secret_name TEXT NOT NULL
);
CREATE TABLE mail (
  account INTEGER NOT NULL REFERENCES mail_accounts(id) ON DELETE CASCADE,
  folder TEXT NOT NULL, validity INTEGER NOT NULL, uid INTEGER NOT NULL,
  at TEXT NOT NULL, sender TEXT NOT NULL, subject TEXT NOT NULL,
  summary TEXT, needs_answer INTEGER, project TEXT,
  PRIMARY KEY (account, folder, validity, uid)
);

CREATE TABLE links (
  vault TEXT NOT NULL, path TEXT NOT NULL,
  to_vault TEXT NOT NULL, to_path TEXT NOT NULL,
  PRIMARY KEY (vault, path, to_vault, to_path)
);

CREATE VIRTUAL TABLE notes USING fts5(
  vault UNINDEXED, path UNINDEXED, title, body,
  tokenize = 'unicode61 remove_diacritics 2'
);

-- Not in the build guide: what the index and the registry need to remember.
CREATE TABLE note_files (
  id INTEGER PRIMARY KEY,             -- the same number as notes.rowid
  vault TEXT NOT NULL, path TEXT NOT NULL,
  mtime INTEGER NOT NULL, size INTEGER NOT NULL,
  UNIQUE (vault, path)
);
CREATE TABLE raw_links (              -- links as written, before we know where they lead
  vault TEXT NOT NULL, path TEXT NOT NULL,
  want_vault TEXT NOT NULL DEFAULT '', target TEXT NOT NULL
);
CREATE INDEX raw_links_note ON raw_links(vault, path);
CREATE TABLE folder_ids (             -- lets a renamed folder keep its project and home
  project TEXT PRIMARY KEY, file_id TEXT NOT NULL
);
CREATE TABLE settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE asks_used (              -- a yes counts for one action, once
  ask INTEGER PRIMARY KEY REFERENCES asks(id), at TEXT NOT NULL
);
CREATE TABLE calendar_changes (       -- for undo: the whole row before and after
  id INTEGER PRIMARY KEY, at TEXT NOT NULL, uid TEXT NOT NULL,
  before TEXT, after TEXT, undone INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE reminded (uid TEXT NOT NULL, starts TEXT NOT NULL, PRIMARY KEY (uid, starts));
CREATE TABLE job_runs (               -- what the queue must know after a restart
  job INTEGER PRIMARY KEY REFERENCES jobs(id),
  approved_by TEXT NOT NULL CHECK (approved_by IN ('owner','schedule')),
  steps INTEGER NOT NULL DEFAULT 0, seconds REAL NOT NULL DEFAULT 0,
  begun TEXT, check_first INTEGER NOT NULL DEFAULT 0, empty_checks INTEGER NOT NULL DEFAULT 0,
  beat TEXT,                          -- the last sign of life from the worker, every five seconds
  proof TEXT                          -- what was looked at before it was called done
);

CREATE TABLE skills (id INTEGER PRIMARY KEY, name TEXT NOT NULL, request TEXT NOT NULL, steps TEXT NOT NULL, checked TEXT NOT NULL DEFAULT '', model TEXT NOT NULL,
  state TEXT NOT NULL DEFAULT 'new' CHECK (state IN ('new','proven','off')), wins INTEGER NOT NULL DEFAULT 0, uses INTEGER NOT NULL DEFAULT 0, fails INTEGER NOT NULL DEFAULT 0, made TEXT NOT NULL, used TEXT NOT NULL);

-- Version 4. db.py reads this part when it makes an older database new.
CREATE VIRTUAL TABLE talk USING fts5(  -- the search over what was said
  text, content = 'said', content_rowid = 'id', tokenize = 'unicode61 remove_diacritics 2'
);
CREATE TRIGGER said_new AFTER INSERT ON said BEGIN INSERT INTO talk(rowid, text) VALUES (new.id, new.text); END;
CREATE TRIGGER said_gone AFTER DELETE ON said BEGIN INSERT INTO talk(talk, rowid, text) VALUES ('delete', old.id, old.text); END;
CREATE TRIGGER said_changed AFTER UPDATE OF text ON said
  BEGIN INSERT INTO talk(talk, rowid, text) VALUES ('delete', old.id, old.text); INSERT INTO talk(rowid, text) VALUES (new.id, new.text); END;
INSERT INTO talk(talk, rank) VALUES ('secure-delete', 1);
INSERT INTO talk(talk) VALUES ('rebuild');
CREATE TABLE facts (                   -- what Corvus knows about the owner
  id INTEGER PRIMARY KEY, text TEXT NOT NULL,
  kind TEXT NOT NULL CHECK (kind IN ('fact','person','project','preference','plan','promise')),
  source TEXT NOT NULL DEFAULT '',     -- told:12 or heard:12 is message 12, note is the note in the vault
  private INTEGER NOT NULL DEFAULT 0,
  since TEXT NOT NULL, until TEXT,     -- no end: it still holds
  replaced_by INTEGER REFERENCES facts(id) ON DELETE SET NULL
);

-- Version 5. Documents in the folders the owner has chosen.
CREATE TABLE doc_files (
  id INTEGER PRIMARY KEY,              -- the same number as docs.rowid
  path TEXT NOT NULL UNIQUE, mtime INTEGER NOT NULL, size INTEGER NOT NULL
);
CREATE VIRTUAL TABLE docs USING fts5(title, body, tokenize = 'unicode61 remove_diacritics 2');
INSERT INTO docs(docs, rank) VALUES ('secure-delete', 1);

-- Version 6. The text of the windows the owner had in front, for one day.
CREATE TABLE seen (
  id INTEGER PRIMARY KEY, first TEXT NOT NULL, last TEXT NOT NULL, program TEXT NOT NULL, title TEXT NOT NULL, text TEXT NOT NULL
);
CREATE VIRTUAL TABLE seen_words USING fts5(title, text, content = 'seen', content_rowid = 'id', tokenize = 'unicode61 remove_diacritics 2');
CREATE TRIGGER seen_new AFTER INSERT ON seen BEGIN INSERT INTO seen_words(rowid, title, text) VALUES (new.id, new.title, new.text); END;
CREATE TRIGGER seen_gone AFTER DELETE ON seen BEGIN INSERT INTO seen_words(seen_words, rowid, title, text) VALUES ('delete', old.id, old.title, old.text); END;
CREATE TRIGGER seen_changed AFTER UPDATE OF text ON seen
  BEGIN INSERT INTO seen_words(seen_words, rowid, title, text) VALUES ('delete', old.id, old.title, old.text); INSERT INTO seen_words(rowid, title, text) VALUES (new.id, new.title, new.text); END;
INSERT INTO seen_words(seen_words, rank) VALUES ('secure-delete', 1);

-- Version 7. What Corvus does later by itself, and goals it works on in rounds.
CREATE TABLE tasks (
  id INTEGER PRIMARY KEY, text TEXT NOT NULL,
  until TEXT NOT NULL DEFAULT '',      -- a goal: how to see that it is reached
  due TEXT NOT NULL, repeats TEXT,     -- the clock on the wall, and an RRULE
  state TEXT NOT NULL DEFAULT 'waiting' CHECK (state IN ('waiting','running','done','failed','stopped')),
  round INTEGER NOT NULL DEFAULT 0, runs INTEGER NOT NULL DEFAULT 0,
  result TEXT NOT NULL DEFAULT '', last TEXT, made TEXT NOT NULL
);

-- Version 8. What Corvus noticed and waits with, and what it watches for the owner.
CREATE TABLE offers (
  id INTEGER PRIMARY KEY, kind TEXT NOT NULL, key TEXT NOT NULL UNIQUE, text TEXT NOT NULL,
  due TEXT,                            -- the clock on the wall. After this it is no use
  made TEXT NOT NULL, shown TEXT, interrupted INTEGER NOT NULL DEFAULT 0,
  answer TEXT CHECK (answer IN ('good','not now','never')), again TEXT
);
CREATE TABLE watches (
  id INTEGER PRIMARY KEY, what TEXT NOT NULL,
  kind TEXT NOT NULL CHECK (kind IN ('page','price','release','file','folder','download','job')),
  target TEXT NOT NULL, until TEXT NOT NULL DEFAULT '', seen TEXT NOT NULL,
  state TEXT NOT NULL CHECK (state IN ('on','done','stopped')), next TEXT NOT NULL, fails INTEGER NOT NULL DEFAULT 0, made TEXT NOT NULL, told TEXT
);

-- Version 9. Flashcards from the owner's own notes. A removed one stays, so that undo can bring it back.
CREATE TABLE flash (
  id INTEGER PRIMARY KEY, question TEXT NOT NULL, answer TEXT NOT NULL,
  subject TEXT NOT NULL, source TEXT NOT NULL, quote TEXT NOT NULL,
  made TEXT NOT NULL, due TEXT NOT NULL, step INTEGER NOT NULL DEFAULT 0,
  wrong INTEGER NOT NULL DEFAULT 0, seen TEXT, removed INTEGER NOT NULL DEFAULT 0
);

-- Version 10. What Corvus did in the talk, for "What did you do today?". Unlike the log, a line can be forgotten.
CREATE TABLE deeds (
  id INTEGER PRIMARY KEY, at TEXT NOT NULL, what TEXT NOT NULL, why TEXT NOT NULL DEFAULT '', model TEXT NOT NULL DEFAULT '',
  files INTEGER, day INTEGER, undone INTEGER NOT NULL DEFAULT 0
);

-- Version 11. How each request went. Only the number of the message, so forgetting it takes this too.
CREATE TABLE went (
  id INTEGER PRIMARY KEY, said INTEGER NOT NULL UNIQUE REFERENCES said(id) ON DELETE CASCADE,
  how TEXT NOT NULL CHECK (how IN ('ok','failed','unsure','slow','wrong')), why TEXT NOT NULL DEFAULT '', model TEXT NOT NULL, seconds REAL NOT NULL
);

-- Version 12. One task shared by several agents, and what the owner says to an agent while it works.
CREATE TABLE teams (id INTEGER PRIMARY KEY, goal TEXT NOT NULL, made TEXT NOT NULL, closed INTEGER NOT NULL DEFAULT 0);
CREATE TABLE team_jobs (job INTEGER PRIMARY KEY REFERENCES jobs(id), team INTEGER NOT NULL REFERENCES teams(id), last INTEGER NOT NULL DEFAULT 0);
CREATE TABLE job_words (id INTEGER PRIMARY KEY, job INTEGER NOT NULL REFERENCES jobs(id), at TEXT NOT NULL, text TEXT NOT NULL, seen INTEGER NOT NULL DEFAULT 0);

-- Version 13. What Corvus made, with every version of it.
CREATE TABLE works (id INTEGER PRIMARY KEY, kind TEXT NOT NULL CHECK (kind IN ('word','powerpoint','excel','page')), name TEXT NOT NULL, place TEXT NOT NULL DEFAULT '', made TEXT NOT NULL);
CREATE TABLE work_versions (work INTEGER NOT NULL REFERENCES works(id) ON DELETE CASCADE, n INTEGER NOT NULL, content TEXT NOT NULL, made TEXT NOT NULL, by TEXT NOT NULL DEFAULT '', PRIMARY KEY (work, n));
