"""Messenger -> out/messenger.sqlite, через локальный мост mautrix-meta и сервер Synapse.

Просит у сервера всё новое с прошлого раза (GET /sync) и больше ничего не вызывает.
"""
import hashlib
import json
import urllib.parse
import urllib.request

import common

HS = "http://127.0.0.1:8008"
FILTER = {"presence": {"not_types": ["*"]},
          "room": {"ephemeral": {"not_types": ["*"]},
                   "account_data": {"not_types": ["*"]},
                   "timeline": {"limit": 100}}}


def sync(token, since):
    q = {"timeout": 0, "filter": json.dumps(FILTER)}
    if since:
        q["since"] = since
    req = urllib.request.Request(HS + "/_matrix/client/v3/sync?" + urllib.parse.urlencode(q),
                                 headers={"Authorization": "Bearer " + token})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def num(s):
    """У Matrix номера строковые, а в нашей таблице числа."""
    return int.from_bytes(hashlib.sha256(s.encode()).digest()[:8], "big", signed=True)


def store(db, body, bot):
    row = db.execute("select value from meta where key='rooms'").fetchone()
    rooms = json.loads(row[0]) if row else {}   # имена приходят только при изменении, поэтому храним
    for room, data in body.get("rooms", {}).get("join", {}).items():
        info = rooms.setdefault(room, {"name": "", "people": {}})
        timeline = data.get("timeline", {})
        for ev in data.get("state", {}).get("events", []) + timeline.get("events", []):
            c = ev.get("content", {})
            if ev["type"] == "m.room.name":
                info["name"] = c.get("name", "")
            elif ev["type"] == "m.room.member":
                info["people"][ev["state_key"]] = c.get("displayname") or ev["state_key"]
        if bot in info["people"] and len(info["people"]) <= 2:
            continue                            # разговор с самим мостом: там следы входа
        if timeline.get("limited"):
            print("WARN в чате больше 100 новых сообщений, взяты последние 100", flush=True)
        for ev in timeline.get("events", []):
            if ev["type"] == "m.room.message" and ev["sender"] != bot:
                c, event = ev["content"], ev["event_id"]
                link = c.get("m.relates_to", {})
                if link.get("rel_type") == "m.replace":     # исправление: обновляем исходное
                    c, event = c.get("m.new_content", c), link["event_id"]
                common.put(db, num(room), num(event), "messenger", info["name"] or room,
                           info["people"].get(ev["sender"], ev["sender"]),
                           ev["origin_server_ts"] // 1000, c.get("body") or "[media]")
    if rooms and not any(bot in r["people"] for r in rooms.values()):
        db.rollback()
        raise SystemExit("бота моста нет ни в одном чате: проверьте MATRIX_BOT, иначе в копию попадут следы входа")
    db.execute("insert or replace into meta values('rooms',?)", (json.dumps(rooms),))
    db.execute("insert or replace into meta values('since',?)", (body["next_batch"],))


def main():
    cfg = common.config("messenger")
    db = common.open_db("messenger")
    row = db.execute("select value from meta where key='since'").fetchone()
    store(db, sync(cfg["MATRIX_TOKEN"], row and row[0]), cfg["MATRIX_BOT"])
    common.finish(db, "messenger")


if __name__ == "__main__":
    main()
