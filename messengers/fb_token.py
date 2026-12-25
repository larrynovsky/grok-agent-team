"""Один раз: получить у локального Synapse ключ для fb_reader.py. Запускает владелец."""
import getpass
import json
import os
import urllib.request

import common

user = input("Имя пользователя Matrix: ")
body = {"type": "m.login.password", "identifier": {"type": "m.id.user", "user": user},
        "password": getpass.getpass("Пароль: ")}
req = urllib.request.Request("http://127.0.0.1:8008/_matrix/client/v3/login",
                             data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
token = json.load(urllib.request.urlopen(req))["access_token"]
os.umask(0o077)
(common.SECRETS / "messenger.env").write_text(
    f"MATRIX_TOKEN={token}\nMATRIX_BOT=@facebookbot:bridge.local\n")
print("записано в secrets/messenger.env")
