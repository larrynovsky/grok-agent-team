"""Telegram -> out/telegram.sqlite. Только чтение, это стережёт test_readers.py.

  python tg_reader.py --login   вход, один раз, делает владелец
  python tg_reader.py --list    номера и названия чатов, чтобы выбрать исключения
  python tg_reader.py           обычный проход
"""
import asyncio
import fcntl
import sys
import time

import common

FIRST = 50          # сообщений на чат в первый раз
REREAD = 30         # последние N перечитываем: их могли исправить
SERVICE = 777000    # служебный чат Telegram, туда приходят коды входа


def wanted(d, exclude):
    """Группы и люди; без каналов, ботов, «Избранного» и исключённых чатов."""
    if d.id == SERVICE or d.id in exclude:
        return False
    if d.is_user:
        return not (d.entity.bot or d.entity.is_self or d.entity.deleted)
    return d.is_group


def name(e):
    if e is None:
        return ""
    return getattr(e, "title", None) or " ".join(
        x for x in (getattr(e, "first_name", None), getattr(e, "last_name", None)) if x)


async def read_chat(client, db, d):
    row = db.execute("select last_id from cursor where chat_id=?", (d.id,)).fetchone()
    last = row[0] if row else 0
    top, folder = last, "group" if d.is_group else "private"
    for kw in ([{"min_id": last}, {"limit": REREAD}] if last else [{"limit": FIRST}]):
        async for m in client.iter_messages(d.entity, **kw):
            common.put(db, d.id, m.id, folder, d.name, name(m.sender),
                       int(m.date.timestamp()), m.message or "[media]")
            top = max(top, m.id)
    db.execute("insert or replace into cursor values(?,?)", (d.id, top))
    db.commit()     # сообщения и отметка чата сдвигаются вместе


async def run(client, db, exclude, pause=1):
    fresh, good, bad = time.time() - common.KEEP, 0, 0
    async for d in client.iter_dialogs():
        if not wanted(d, exclude) or (d.date and d.date.timestamp() < fresh):
            continue
        try:
            await read_chat(client, db, d)
            good += 1
        except Exception as e:      # один чат не роняет весь проход
            db.rollback()
            bad += 1
            print("WARN", d.id, type(e).__name__, flush=True)
        await asyncio.sleep(pause)  # не злим ограничитель Telegram
    print("chats", good, "errors", bad, flush=True)
    if bad * 10 > good:
        raise SystemExit("не прочиталось больше десятой части чатов")


def lock():
    """Один файл сеанса нельзя открыть вдвоём: читалка и отправка ждут друг друга."""
    fh = open(common.SECRETS / "telegram.lock", "w")
    try:
        fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        raise SystemExit("сеанс Telegram занят другой программой, повторите позже")
    return fh


def make_client(cfg):
    from telethon import TelegramClient
    return TelegramClient(str(common.SECRETS / "telegram"), int(cfg["TG_API_ID"]),
                          cfg["TG_API_HASH"], receive_updates=False)


async def main(mode):
    cfg = common.config("telegram")
    db = common.open_db("telegram")
    held = lock()
    client = make_client(cfg)
    if mode == "--login":
        await client.start()        # спросит телефон, код и пароль в терминале
        await client.disconnect()
        return
    await client.connect()
    try:
        if not await client.is_user_authorized():
            raise SystemExit("сеанс не авторизован: владелец должен войти заново")
        if mode == "--list":
            async for d in client.iter_dialogs():
                if wanted(d, set()):
                    print(d.id, d.name, sep="\t")
            return
        await run(client, db, common.ids(cfg.get("TG_EXCLUDE")))
        common.finish(db, "telegram")
    finally:
        await client.disconnect()
        held.close()


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else ""))
