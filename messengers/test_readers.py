"""Проверки без сети и без ваших данных: python3 test_readers.py

Главная: в коде читалок нет вызовов, которые пишут в мессенджер.
"""
import ast
import asyncio
import datetime
import os
import sqlite3
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace as N

os.environ["READERS_HOME"] = tempfile.mkdtemp()
import common, fb_reader, health_check, tg_reader, tg_send, wa_reader   # noqa: E402,E401

WRITES = ("send", "edit", "delete", "forward", "pin", "unpin", "kick", "mark_read", "reply",
          "respond", "click", "conversation", "upload")


def violations(src):
    """Пишущие методы Telethon, сырые запросы кроме Get..., HTTP-запросы с телом."""
    found = []
    for n in ast.walk(ast.parse(src)):
        if not isinstance(n, ast.Call):
            continue
        name = getattr(n.func, "attr", getattr(n.func, "id", ""))
        if name.startswith(WRITES) or (name.endswith("Request") and name != "Request" and not name.startswith("Get")):
            found.append(name)
        if name == "Request" and (len(n.args) > 1 or {"data", "method"} & {k.arg for k in n.keywords}):
            found.append("HTTP с телом")
        if name == "urlopen" and (len(n.args) > 1 or "data" in {k.arg for k in n.keywords}):
            found.append("HTTP с телом")
    return found


def test_no_send():
    for bad in ("c.send_message('me', 'x')", "m.delete()", "c(SendMessageRequest(p, 'x'))", "Request(u, data=b'')", "urlopen(u, b'')"):
        assert violations(bad), bad         # тест обязан ловить нарушение
    for f in ("common.py", "tg_reader.py", "wa_reader.py", "fb_reader.py", "health_check.py"):
        assert not violations((Path(__file__).parent / f).read_text()), f


NOW = datetime.datetime.now(datetime.timezone.utc)


class FakeTelegram:
    def __init__(self):
        self.msgs, self.fail, self.sent = {1: [self.m(1, "а"), self.m(2, "б")], -5: [self.m(1, "г")]}, None, []

    @staticmethod
    def m(i, text):
        return N(id=i, message=text, date=NOW, sender=N(first_name="Анна", last_name=None))

    async def iter_dialogs(self):
        for i, kind in ((1, "user"), (tg_reader.SERVICE, "user"), (3, "bot"), (-5, "group"), (-6, "channel"), (9, "user")):
            e = N(id=i, bot=kind == "bot", is_self=False, deleted=False)
            yield N(id=i, entity=e, name=f"чат {i}", date=NOW, is_user=kind in ("user", "bot"), is_group=kind == "group")

    async def iter_messages(self, e, min_id=0, limit=None):
        for m in sorted((m for m in self.msgs[e.id] if m.id > min_id), key=lambda m: -m.id)[:limit]:
            yield m
            if self.fail == e.id:
                raise RuntimeError

    async def send_message(self, e, text, parse_mode):
        self.sent.append((e.id, text))
        return N(id=77)


def test_config():
    common.SECRETS.mkdir(exist_ok=True)
    (common.SECRETS / "x.env").write_text("# пример\nTG_EXCLUDE = 1, -2\n")
    assert common.ids(common.config("x")["TG_EXCLUDE"]) == {1, -2}


def test_telegram():
    c, db = FakeTelegram(), common.open_db("telegram")
    def go(): asyncio.run(tg_reader.run(c, db, {9}, pause=0))       # 9 исключён; без исключения упал бы
    def one(sql): return db.execute(sql).fetchone()[0]
    go()
    assert one("select count(*) from msg") == 3
    c.msgs[1][0] = c.m(1, "а, исправлено")
    c.msgs[1] += [c.m(3, "в"), c.m(4, "д")]
    c.fail = 1
    try:
        go()
        raise AssertionError("упала половина чатов, а проход удачный")
    except SystemExit:
        pass
    assert one("select last_id from cursor where chat_id=1") == 2, "после сбоя отметка сдвинулась"
    c.fail = None
    go()
    assert one("select count(*) from msg") == 5
    assert one("select text from msg where chat_id=1 and msg_id=1") == "а, исправлено"


def test_send():
    c = FakeTelegram()
    fp = tg_send.fingerprint(1, "Привет")
    assert fp in asyncio.run(tg_send.send(c, 1, "Привет")) and not c.sent
    for args in ((1, "Привет!", fp), (-5, "Привет", fp), (99, "Привет", None)):
        try:
            asyncio.run(tg_send.send(c, *args))
        except SystemExit:
            continue
        raise AssertionError(args)
    asyncio.run(tg_send.send(c, 1, "Привет", fp))
    assert c.sent == [(1, "Привет")]


def test_whatsapp():
    s = sqlite3.connect(":memory:")
    s.executescript("""create table ZWACHATSESSION(Z_PK, ZGROUPINFO, ZPARTNERNAME);
      create table ZWAGROUPMEMBER(Z_PK, ZCONTACTNAME, ZFIRSTNAME);
      create table ZWAMESSAGE(Z_PK, ZCHATSESSION, ZISFROMME, ZMESSAGETYPE, ZMESSAGEDATE, ZTEXT, ZPUSHNAME, ZGROUPMEMBER);
      insert into ZWACHATSESSION values(1,null,'Анна'),(2,9,'Группа'),(3,null,'Врач');
      insert into ZWAGROUPMEMBER values(7,'Иван',null);""")
    t = time.time() - wa_reader.APPLE_EPOCH
    s.executemany("insert into ZWAMESSAGE values(?,?,?,?,?,?,?,?)", [
        (1, 1, 0, 0, t, "привет", None, None), (2, 2, 0, 1, t, None, None, 7),
        (3, 1, 1, 0, t - 4e7, "старое", None, None), (4, 3, 0, 0, t, "тайна", None, None)])
    db = common.open_db("whatsapp")
    for _ in range(2):
        wa_reader.copy_new(s, db, {3})
    rows = db.execute("select folder, chat, sender, text from msg order by msg_id").fetchall()
    assert rows == [("private", "Анна", "Анна", "привет"), ("group", "Группа", "Иван", "[media:1]")], rows
    s.execute("delete from ZWAMESSAGE where Z_PK > 3")
    wa_reader.copy_new(s, db, {3})          # удалили последнее сообщение: это не поломка
    s.execute("delete from ZWAMESSAGE")     # новая база: номера с начала, а время свежее
    s.execute("insert into ZWAMESSAGE values(2,1,0,0,?,'после привязки',null,null)", (t + 60,))
    for call in (lambda: wa_reader.copy_new(s, db), lambda: wa_reader.check_app(1e9, [1e9], False),
                 lambda: wa_reader.check_app(1e9, [1e9 - 7 * 3600], True)):
        try:
            call()
        except SystemExit:
            continue
        raise AssertionError("поломка WhatsApp прошла незамеченной")


def test_messenger():
    def room(name, *msgs):
        st = [{"type": "m.room.member", "state_key": u, "content": {"displayname": n}} for u, n in (("@a", "Анна"), ("@bot", "мост"), ("@me", "я"))[:3 if name != "мост" else 2]]
        if name:
            st.append({"type": "m.room.name", "state_key": "", "content": {"name": name}})
        return {"state": {"events": st}, "timeline": {"events": [
            {"type": "m.room.message", "event_id": i, "sender": "@a", "origin_server_ts": int(time.time()) * 1000,
             "content": {"body": t}} for i, t in msgs]}}
    db = common.open_db("messenger")
    fb_reader.store(db, {"next_batch": "n1", "rooms": {"join": {"!r": room("Чат", ("$1", "х")), "!b": room("мост", ("$2", "cookies"))}}}, "@bot")
    later = {"timeline": {"events": room("", ("$3", "у"))["timeline"]["events"]}}
    fb_reader.store(db, {"next_batch": "n2", "rooms": {"join": {"!r": later}}}, "@bot")
    assert sorted(db.execute("select chat, sender, text from msg")) == [("Чат", "Анна", "у"), ("Чат", "Анна", "х")]
    assert db.execute("select value from meta where key='since'").fetchone()[0] == "n2"
    fix = {"type": "m.room.message", "event_id": "$4", "sender": "@a", "origin_server_ts": int(time.time()) * 1000,
           "content": {"body": "* хх", "m.new_content": {"body": "хх"}, "m.relates_to": {"rel_type": "m.replace", "event_id": "$1"}}}
    fb_reader.store(db, {"next_batch": "n3", "rooms": {"join": {"!r": {"timeline": {"events": [fix]}}}}}, "@bot")
    assert sorted(t for t, in db.execute("select text from msg")) == ["у", "хх"]
    try:
        fb_reader.store(db, {"next_batch": "n4"}, "@другой")
        raise AssertionError("чужое имя бота прошло")
    except SystemExit:
        pass


def test_health():
    db = common.open_db("telegram")
    now = time.time()
    common.put(db, 5, 5, "private", "ч", "я", int(now), "т")
    assert health_check.problems("telegram", now) == ["ни одного удачного прохода"]
    common.finish(db, "telegram")
    assert health_check.problems("telegram", now) == []
    assert len(health_check.problems("telegram", now + 3 * 3600)) == 1      # читалка встала
    assert len(health_check.problems("telegram", now + 19 * 3600)) == 2     # и сообщений нет


if __name__ == "__main__":
    for key, check in list(globals().items()):
        if key.startswith("test_"):
            check()
            print("ok", key)
