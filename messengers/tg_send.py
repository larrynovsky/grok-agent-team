"""Отправить ОДНО сообщение в существующий чат Telegram, после «да» владельца.

  python tg_send.py <номер чата> "текст"                       холостой прогон, печатает отпечаток
  python tg_send.py <номер чата> "текст" --approved <отпечаток>  отправка

Программа сверяет, что чат и текст те же, что были показаны. Было ли «да», она не знает.
Повторный запуск с тем же отпечатком отправит сообщение ещё раз.
"""
import asyncio
import hashlib
import json
import sys

import common
import tg_reader


def fingerprint(peer_id, text):
    s = json.dumps({"peer_id": peer_id, "text": text}, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(s.encode()).hexdigest()[:16]


async def send(client, peer_id, text, approved=None):
    found = [d async for d in client.iter_dialogs() if d.id == peer_id]
    if len(found) != 1 or not text.strip():
        raise SystemExit("нет такого чата среди существующих, или текст пустой")
    fp = fingerprint(peer_id, text)
    if approved is None:
        return f"Чат: {found[0].name}\nТекст: {text}\nОтпечаток: {fp}\nНичего не отправлено."
    if approved != fp:
        raise SystemExit("чат или текст изменились после показа, не отправляю")
    m = await client.send_message(found[0].entity, text, parse_mode=None)
    return f"Отправлено, номер сообщения {m.id}"


async def main(argv):
    if len(argv) not in (2, 4) or (len(argv) == 4 and argv[2] != "--approved"):
        raise SystemExit(__doc__)
    held = tg_reader.lock()
    client = tg_reader.make_client(common.config("telegram"))
    await client.connect()
    try:
        print(await send(client, int(argv[0]), argv[1], argv[3] if len(argv) == 4 else None))
    finally:
        await client.disconnect()
        held.close()


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1:]))
