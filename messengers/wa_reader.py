"""WhatsApp для Mac -> out/whatsapp.sqlite. Читает файл приложения, к сервису не подключается.

Запускать через launchd: из терминала macOS не пустит к файлу (Operation not permitted).
"""
import sqlite3
import subprocess
import time
from pathlib import Path

import common

SRC = Path("~/Library/Group Containers/group.net.whatsapp.WhatsApp.shared/ChatStorage.sqlite").expanduser()
APP = "/Applications/WhatsApp.app/Contents/MacOS/WhatsApp"
STALE = 6 * 3600             # файл не менялся дольше: похоже, приложение отвязалось
APPLE_EPOCH = 978307200      # Apple считает время от 2001 года, а не от 1970

QUERY = """
select m.ZCHATSESSION, m.Z_PK,
       case when s.ZGROUPINFO is not null then 'group' else 'private' end,
       coalesce(s.ZPARTNERNAME, 'chat-' || m.ZCHATSESSION),
       case when m.ZISFROMME = 1 then 'me'
            else coalesce(nullif(m.ZPUSHNAME,''), nullif(g.ZCONTACTNAME,''),
                          nullif(g.ZFIRSTNAME,''), s.ZPARTNERNAME, 'unknown') end,
       cast(m.ZMESSAGEDATE + ? as int),
       coalesce(nullif(m.ZTEXT,''), '[media:' || m.ZMESSAGETYPE || ']')
from ZWAMESSAGE m
join ZWACHATSESSION s on s.Z_PK = m.ZCHATSESSION
left join ZWAGROUPMEMBER g on g.Z_PK = m.ZGROUPMEMBER
where m.ZMESSAGEDATE is not null and m.Z_PK > ?
order by m.Z_PK"""


def copy_new(src, db, exclude=()):
    # Z_PK общий на все чаты, поэтому хватает одной отметки: строка cursor с chat_id = 0
    row = db.execute("select last_id from cursor where chat_id=0").fetchone()
    last = top = row[0] if row else 0
    # Свежее сообщение со старым номером бывает, только если приложение начало нумерацию заново
    row = db.execute("select value from meta where key='newest'").fetchone()
    newest = float(row[0]) if row else 0
    if last and src.execute("select 1 from ZWAMESSAGE where Z_PK <= ? and ZMESSAGEDATE > ?", (last, newest)).fetchone():
        raise SystemExit("WhatsApp начал базу заново: переименуйте out/whatsapp.sqlite и запустите ещё раз")
    for r in src.execute(QUERY, (APPLE_EPOCH, last)):
        top = max(top, r[1])
        if r[0] not in exclude:
            common.put(db, *r)
    db.execute("insert or replace into cursor values(0,?)", (top,))
    db.execute("insert or replace into meta values('newest',?)",
               (repr(src.execute("select max(ZMESSAGEDATE) from ZWAMESSAGE").fetchone()[0] or newest),))


def check_app(now, mtimes, running):
    if not running:
        raise SystemExit("WhatsApp не запущен")
    if now - max(mtimes, default=0) > STALE:
        raise SystemExit("файл WhatsApp давно не менялся: приложение отвязалось?")


def main():
    src = sqlite3.connect(f"file:{SRC}?mode=ro", uri=True)      # чужую базу только читаем
    db = common.open_db("whatsapp")
    copy_new(src, db, common.ids(common.config("whatsapp").get("WA_EXCLUDE")))
    db.commit()
    files = [SRC, Path(f"{SRC}-wal")]       # свежее приложение пишет сначала в -wal
    check_app(time.time(), [f.stat().st_mtime for f in files if f.exists()],
              subprocess.run(["pgrep", "-fx", APP], stdout=subprocess.DEVNULL).returncode == 0)
    common.finish(db, "whatsapp")


if __name__ == "__main__":
    main()
