import json, psycopg2
from psycopg2.extras import DictCursor

from .config import DATABASE_URL
from .cricket import fresh

def dumps(value): return json.dumps(value, separators=(",", ":"), ensure_ascii=False)
def loads(value): return json.loads(value)

class Database:
    def __init__(self):
        self.conn = psycopg2.connect(DATABASE_URL, cursor_factory=DictCursor)
        self.conn.autocommit=True

    def execute(self,sql,args=None):
        cursor=self.conn.cursor()
        cursor.execute(sql,args)
        return cursor

    def close(self):
        self.conn.close()

def connect():
    db=Database()
    db.execute("BEGIN")
    db.execute("SELECT pg_advisory_xact_lock(937101)")
    db.execute("""
    CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS users (id BIGSERIAL PRIMARY KEY, email TEXT UNIQUE NOT NULL, name TEXT NOT NULL, password TEXT NOT NULL, role TEXT NOT NULL CHECK(role IN ('fan','admin')));
    CREATE TABLE IF NOT EXISTS balls (seq BIGINT PRIMARY KEY, cycle INTEGER NOT NULL, innings INTEGER NOT NULL, over_no INTEGER NOT NULL, payload TEXT NOT NULL, commentary TEXT NOT NULL DEFAULT '', ai_status TEXT NOT NULL DEFAULT 'pending');
    CREATE TABLE IF NOT EXISTS predictions (id BIGSERIAL PRIMARY KEY, user_id BIGINT NOT NULL REFERENCES users(id), cycle INTEGER NOT NULL, innings INTEGER NOT NULL, over_no INTEGER NOT NULL, bucket TEXT NOT NULL, points INTEGER, actual TEXT, UNIQUE(user_id,cycle,innings,over_no));
    CREATE TABLE IF NOT EXISTS chat (id BIGSERIAL PRIMARY KEY, user_id BIGINT NOT NULL REFERENCES users(id), text TEXT NOT NULL, created_at TEXT NOT NULL);
    """)
    db.execute("INSERT INTO settings VALUES ('state',%s) ON CONFLICT DO NOTHING", (dumps(fresh()),))
    db.execute("COMMIT")
    return db

def read_state(db):
    return loads(db.execute("SELECT value FROM settings WHERE key='state'").fetchone()[0])

def balls_after(db, seq):
    # A separate commentary column allows enrichment without mutating seq or scores.
    return [dict(loads(r["payload"]), commentary=r["commentary"], commentaryStatus=r["ai_status"]) for r in db.execute("SELECT * FROM balls WHERE seq>%s ORDER BY seq",(seq,))]
