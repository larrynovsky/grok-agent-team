"""Общее для читалок: база, настройки, отметка об удачном проходе."""
import os
import sqlite3
import time
from pathlib import Path

HOME = Path(os.environ.get("READERS_HOME", "~/messengers")).expanduser()
OUT = HOME / "out"            # базы; их читают агенты
SECRETS = HOME / "secrets"    # ключи и сеансы; в git не класть
KEEP = 365 * 86400            # сколько хранить копию

SCHEMA = """
create table if not exists msg(
  chat_id int, msg_id int, folder text, chat text, sender text,
  date int,                 -- когда написано, unix time
  text text,
  added int,                -- когда попало в копию или изменилось
  primary key(chat_id, msg_id));
create table if not exists cursor(chat_id int primary key, last_id int);
create table if not exists meta(key text primary key, value text);
"""
UPSERT = """insert into msg values(?,?,?,?,?,?,?,?)
  on conflict(chat_id,msg_id) do update set text=excluded.text, added=excluded.added
  where msg.text is not excluded.text"""


def config(name):
    """Файл secrets/<name>.env со строками КЛЮЧ=значение."""
    path = SECRETS / f"{name}.env"
    lines = path.read_text().splitlines() if path.exists() else []
    pairs = (x.split("=", 1) for x in lines if "=" in x and not x.lstrip().startswith("#"))
    return {k.strip(): v.strip() for k, v in pairs}


def ids(value):
    return {int(x) for x in (value or "").split(",") if x.strip()}


def open_db(name):
    os.umask(0o077)
    OUT.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(OUT / f"{name}.sqlite")
    db.executescript(SCHEMA)
    return db


def put(db, chat_id, msg_id, folder, chat, sender, date, text):
    """Новое записать, исправленное обновить, старше срока пропустить."""
    if date >= time.time() - KEEP:
        db.execute(UPSERT, (chat_id, msg_id, folder, chat, sender, date, text, int(time.time())))


def finish(db, name):
    """Удачный конец прохода: убрать старое и оставить отметку для проверки."""
    db.execute("delete from msg where date < ?", (int(time.time() - KEEP),))
    db.commit()
    (OUT / f"{name}.last_ok").touch()
    print(time.strftime("%F %T"), name, "ok", flush=True)
