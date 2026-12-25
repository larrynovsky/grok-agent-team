"""Приходят ли сообщения. Печатает причины; код 0: порядок, 1: поломка.

  python3 health_check.py telegram whatsapp messenger    только то, что вы поставили
"""
import sqlite3
import sys
import time
import urllib.request

import common

QUIET = {"telegram": 18, "messenger": 7 * 24}     # часов тишины, после которых это поломка; измерьте свою
SILENT = 2 * 3600            # читалка не закончила проход дольше этого: сломана
BRIDGE_DB = common.HOME / "bridge/data/mautrix/mautrix-meta.db"


def newest(path, sql):
    db = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        return db.execute(sql).fetchone()[0] or 0
    finally:
        db.close()


def problems(name, now):
    mark = common.OUT / f"{name}.last_ok"
    if not mark.exists():
        return ["ни одного удачного прохода"]
    found = []
    if now - mark.stat().st_mtime > SILENT:
        found.append(f"читалка молчит {(now - mark.stat().st_mtime) / 3600:.0f} ч, смотрите log/{name}.log")
    last = newest(common.OUT / f"{name}.sqlite", "select max(date) from msg")
    if name in QUIET and now - last > QUIET[name] * 3600:
        found.append(f"новых сообщений нет {(now - last) / 3600:.0f} ч")
    if name == "messenger":
        urllib.request.urlopen("http://127.0.0.1:29319/_matrix/mau/live", timeout=5)
        got = newest(BRIDGE_DB, "select max(timestamp) from message") / 1e9
        if got - last > SILENT and now - got > SILENT:
            found.append("мост получил сообщение, а в копии его нет")
        if not newest(BRIDGE_DB, "select count(*) from user_login"):
            found.append("в мост ещё не входили")
    return found


def main(names):
    if not names:
        raise SystemExit("назовите читалки: telegram whatsapp messenger")
    red = False
    for name in names:
        try:
            found = problems(name, time.time())
        except Exception as e:
            found = [f"проверка не удалась: {type(e).__name__}: {e}"]
        print(name, "; ".join(found) or "ok")
        red = red or bool(found)
    return int(red)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
