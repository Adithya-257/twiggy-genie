import hashlib
import json
import os
import secrets
import sqlite3
import time
import uuid
from contextlib import contextmanager
from pathlib import Path
from .models import Profile

ROOT = Path(__file__).resolve().parents[1]

def database_path():
    return os.getenv("TWIGGY_DB", str(ROOT / "twiggy.sqlite3"))

@contextmanager
def db(write=False):
    conn = sqlite3.connect(database_path(), timeout=15)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    try:
        if write:
            conn.execute("BEGIN IMMEDIATE")
        yield conn
        conn.commit()
    except BaseException:
        conn.rollback()
        raise
    finally:
        conn.close()

def init_db():
    with db() as c:
        c.execute("PRAGMA journal_mode=WAL")
        c.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            id TEXT PRIMARY KEY, email TEXT UNIQUE, password_hash TEXT,
            profile TEXT NOT NULL, revision INTEGER DEFAULT 0, cart_limit INTEGER
        );
        CREATE TABLE IF NOT EXISTS tokens (
            digest TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id),
            expires_at REAL NOT NULL
        );
        CREATE TABLE IF NOT EXISTS restaurants (
            id TEXT PRIMARY KEY, city TEXT NOT NULL, data TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS dishes (
            id TEXT PRIMARY KEY, restaurant_id TEXT NOT NULL REFERENCES restaurants(id),
            data TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS dish_restaurant ON dishes(restaurant_id);
        CREATE INDEX IF NOT EXISTS restaurant_city ON restaurants(city);
        CREATE TABLE IF NOT EXISTS cart_items (
            user_id TEXT REFERENCES users(id), dish_id TEXT REFERENCES dishes(id),
            quantity INTEGER NOT NULL CHECK(quantity BETWEEN 1 AND 50),
            PRIMARY KEY(user_id, dish_id)
        );
        CREATE TABLE IF NOT EXISTS confirmations (
            digest TEXT PRIMARY KEY, user_id TEXT REFERENCES users(id),
            revision INTEGER NOT NULL, total INTEGER NOT NULL,
            expires_at REAL NOT NULL, consumed INTEGER DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS genie_sessions (
            user_id TEXT PRIMARY KEY REFERENCES users(id),
            history TEXT NOT NULL, pending TEXT, constraints TEXT NOT NULL DEFAULT '{}'
        );
        CREATE TABLE IF NOT EXISTS orders (
            id TEXT PRIMARY KEY, user_id TEXT REFERENCES users(id),
            snapshot TEXT NOT NULL, created_at REAL NOT NULL,
            cancelled INTEGER DEFAULT 0
        );
        """)
        for r in json.loads((ROOT / "data/restaurants.json").read_text()):
            c.execute("INSERT OR IGNORE INTO restaurants VALUES (?,?,?)", (r["id"],r["city"],json.dumps(r)))
        for d in json.loads((ROOT / "data/dishes.json").read_text()):
            c.execute("INSERT OR IGNORE INTO dishes VALUES (?,?,?)", (d["id"],d["restaurant_id"],json.dumps(d)))

def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()

def password_hash(password):
    salt = secrets.token_hex(16)
    val = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=16384, r=8, p=1)
    return salt + ":" + val.hex()

def verify_password(password, stored):
    if not stored:
        return False
    salt, old = stored.split(":")
    val = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=16384, r=8, p=1)
    return secrets.compare_digest(val.hex(), old)

def issue_token(c, user_id):
    token = secrets.token_urlsafe(32)
    c.execute("INSERT INTO tokens VALUES (?,?,?)", (digest(token), user_id, time.time()+86400*7))
    return token

def create_user(profile: Profile, email=None, password=None):
    user_id = str(uuid.uuid4())
    with db(write=True) as c:
        c.execute("INSERT INTO users(id,email,password_hash,profile) VALUES (?,?,?,?)",
                  (user_id,email,password_hash(password) if password else None,profile.model_dump_json()))
        return issue_token(c,user_id)

def authenticate(token):
    if not token:
        return None
    with db() as c:
        row = c.execute("SELECT user_id FROM tokens WHERE digest=? AND expires_at>?",
                        (digest(token),time.time())).fetchone()
        return row["user_id"] if row else None

def get_user(c, user_id):
    row = c.execute("SELECT profile,revision FROM users WHERE id=?", (user_id,)).fetchone()
    if not row:
        raise ValueError("User not found")
    return Profile.model_validate_json(row["profile"]), row["revision"]
