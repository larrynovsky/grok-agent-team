#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Сверка снимков реестра задач любого агента (префикс XXXX-T определяется по строкам).

Использование:
  registry_check.py ВЧЕРА.md СЕГОДНЯ.md [--today ГГГГ-ММ-ДД] [--no-record] [--registry-dir DIR]
  registry_check.py СЕГОДНЯ.md                (один файл: только проверки самого снимка)
  registry_check.py --freeze-all [--today ГГГГ-ММ-ДД] [--registry-dir DIR]
Код выхода: 0 — расхождений нет, 1 — есть, 2 — ошибка запуска.
--today по умолчанию — сегодняшняя дата в местном поясе системы (не UTC).

Расхождения (категория печатается до двоеточия):
  ПРОПАЛ НОМЕР; ДУБЛЬ НОМЕРА; ПРОПУСКИ В НУМЕРАЦИИ; НЕТ строки «Следующий свободный номер»;
  «Следующий свободный номер»…; НЕВЕРНЫЙ СТАТУС; ПУСТОЙ СТАТУС; НЕТ КВИТАНЦИИ;
  СЛАБАЯ КВИТАНЦИЯ; СТАТУС БЕЗ НОВОЙ КВИТАНЦИИ; ВОЗОБНОВЛЕНА БЕЗ КВИТАНЦИИ;
  СРОК ПРОШЁЛ, СТАТУС НЕ «просрочена»; «просрочена», НО СРОК ЕЩЁ НЕ ПРОШЁЛ;
  «просрочена» БЕЗ ДАТЫ СРОКА; ВТОРАЯ ТАБЛИЦА В СНИМКЕ; СТРОКА НЕ ПО ФОРМАТУ;
  СМЕШАННЫЕ ПРЕФИКСЫ; СНИМОК С ДАТОЙ В БУДУЩЕМ; СНИМОК ИЗМЕНЁН ПОСЛЕ СДАЧИ;
  НЕТ NEXT; ПРОСРОЧЕН NEXT; ПРОСРОЧЕНА >3 ДНЕЙ (механизм продвижения, SYSTEM.md раздел 7);
  СРОЧНО БЕЗ ПОМЕТКИ (красная строка вчерашнего снимка без пометки владельца, SYSTEM.md раздел 8).

МЕХАНИЗМ ПРОДВИЖЕНИЯ (SYSTEM.md раздел 7). Три проверки по открытым строкам (открыта, ждёт, просрочена), дата отсчёта — дата снимка
  (если имя не tasks-ГГГГ-ММ-ДД.md — --today). Как и НЕТ КВИТАНЦИИ, это расхождения в задачах агентов (разбирает Chief of Staff),
  а не сбой сторожа: код выхода 1, watchdog.py их только считает. Действуют для снимков с датой >= PROGRESS_FROM (2026-12-12);
  снимки до этой даты сданы до правила и заморожены, их не правят. Ключ --progress-from ГГГГ-ММ-ДД меняет границу.
  НЕТ NEXT — у строки «ждёт» или «просрочена», а также у «открыта» без срока (в ячейке срока нет даты в начале) с датой обновления
    старше 7 дней (или без разбираемой даты) нигде в строке нет «Next: ГГГГ-ММ-ДД» или «Next: ДД.ММ.ГГГГ».
  ПРОСРОЧЕН NEXT — в строке есть Next, и самая поздняя названная в строке дата Next раньше даты снимка.
  ПРОСРОЧЕНА >3 ДНЕЙ — статус «просрочена», а срок (при его отсутствии дата обновления) старше даты снимка больше чем на 3 дня.

КРАСНАЯ СТРОКА БЕЗ ПОМЕТКИ (SYSTEM.md раздел 8). Красные строки вчерашнего снимка (НЕТ NEXT,
  ПРОСРОЧЕН NEXT, ПРОСРОЧЕНА >3 ДНЕЙ, дата отсчёта — дата вчерашнего снимка) должны к сегодняшней сверке получить пометку владельца.
  Нет пометки — расхождение «СРОЧНО БЕЗ ПОМЕТКИ: …» (код выхода 1; watchdog.py превращает его в сбой и алерт «СРОЧНО» владельцу и
  Chief of Staff; для строк самого Chief of Staff — Sysadmin → владельцу). Пометка найдена, если выполнено одно из:
    а) в registry/discrepancies.md есть строка с датой >= даты вчерашнего снимка, в которой назван номер строки (в списке «STAF-T010, T043»
       и диапазонах «T116…T129» разворачивается) и стоит одна из трёх пометок: «сделано в мире: <проверяемое свидетельство>» (свидетельство
       проходит те же правила, что квитанция); «живо → Next <дата> и шаг» (дата >= даты вчерашнего снимка, шаг — слова); «вынести владельцу»;
    б) в сегодняшнем снимке эта строка закрыта/отменена с проверяемой квитанцией, или несёт такую же пометку в тексте, или больше не красная
       и несёт «Next: <дата>, <шаг>» с датой не раньше даты снимка.
  Отписки «поправить завтра», «исправлю в снимке…», «агенту сообщить» пометкой не считаются. Без вчерашнего снимка (один файл) проверка
  не работает: «следующей сверки» нет. Для снимков до PROGRESS_FROM не действует.

КВИТАНЦИЯ. Проверяется у КАЖДОЙ строки, у любого из пяти статусов (SYSTEM.md §3).
  НЕТ КВИТАНЦИИ — ячейка пуста или начинается с «НЕТ КВИТАНЦИИ».
  СЛАБАЯ КВИТАНЦИЯ — ячейка не пуста, но проверить по ней нечего. Эвристика (проверяет форму, не истину):
    слабая, если (а) после нормализации это слово-пустышка («ок», «готово», «сделано», «да», «выполнено»,
    «решил агент», прочерк и т. п.), или (б) короче 15 знаков, или (в) нет ни одной проверяемой ссылки.
    Проверяемая ссылка — любое из:
      • id сообщения/сессии владельца: t298u, t622s, t298s1545;
      • строка/идентификатор handoffs.log: «handoffs.log», XXXX-261127-1, L245;
      • id рутины: XXXX-R18, automation-1000…;
      • путь или имя файла: /home/…, staff/…, tasks.md, ticket.pdf;
      • URL: http(s)://…;
      • id письма/чата/сообщения: число из 6+ цифр или hex из 12+ знаков (Gmail 9c0ffee1…, msg 40400017);
      • номер заказа/брони: токен из 6+ ЗАГЛАВНЫХ латинских букв/цифр с буквой и цифрой (QW7KZ2);
      • дата («2026-11-27», «27.11», «27.11 08:25») вместе с названным источником (кавычки «…» с цитатой
        либо слово: чат, письмо, звонок, сообщение, рутина, ответ, лог, файл, источник, книга, план, Gmail, TG, WhatsApp, пост).
  Для `просрочена` формула SYSTEM.md раздел 8 с названным местом проверки: «срок прошёл; проверено <дата> в <где>; не нашёл».
  Скрипт проверяет только форму (SYSTEM.md §3); назвал ли агент место проверки (SYSTEM.md §12 п.4, §7 п.11), он не проверяет: это ручная выборка Chief of Staff.

ЗАМОРОЗКА СНИМКОВ. Снимок окончателен с момента сдачи. После проверки скрипт дописывает снимок
  (дата в имени ≤ сегодня) в registry/manifest.jsonl (agent, file, sha256, size, recorded) и кладёт неизменяемую
  копию в registry/<агент>/frozen/<файл>. Если снимок из манифеста изменился — «СНИМОК ИЗМЕНЁН ПОСЛЕ СДАЧИ»
  и разбор отличий от замороженной копии (строки изменены/добавлены/удалены, лишние таблицы). Вчерашний снимок
  сравнивается в замороженном виде, если копия есть. Исправления — только в снимке следующего дня.
  --no-record: ничего не записывать. --freeze-all: заморозить все ещё не замороженные снимки с датой ≤ сегодня.
  Манифест только дописывается, замороженная копия не перезаписывается."""
import re, sys, os, json, hashlib, shutil, datetime as dt
from zoneinfo import ZoneInfo

def system_tz_name():
    """IANA-имя системного местного пояса: TZ, /etc/timezone, цель ссылки /etc/localtime."""
    cands = [os.environ.get("TZ", "").strip().lstrip(":")]
    try:
        with open("/etc/timezone", encoding="utf-8") as f:
            cands.append(f.read().strip())
    except OSError:
        pass
    try:
        link = os.readlink("/etc/localtime")
        if "zoneinfo/" in link:
            cands.append(link.split("zoneinfo/", 1)[1])
    except OSError:
        pass
    for c in cands:
        if not c or c.startswith("/"):
            continue
        try:
            ZoneInfo(c)
            return c
        except Exception:
            continue
    return None


def local_tz():
    """Текущий местный пояс системы, без хардкода пояса."""
    name = system_tz_name()
    return ZoneInfo(name) if name else dt.datetime.now().astimezone().tzinfo


def local_now():
    return dt.datetime.now().astimezone().astimezone(TZ)


def tz_label(when=None):
    """Метка фактического местного пояса: IANA-имя или UTC±HH:MM."""
    name = system_tz_name()
    if name:
        return name
    d = (when or dt.datetime.now()).astimezone()
    mins = int((d.utcoffset() or dt.timedelta(0)).total_seconds() // 60)
    sign = "+" if mins >= 0 else "-"
    mins = abs(mins)
    return "UTC%s%02d:%02d" % (sign, mins // 60, mins % 60)


def parse_now_arg(raw):
    """--now: со смещением — как есть; без смещения — настенное время местного пояса."""
    d = dt.datetime.fromisoformat(raw)
    return d if d.tzinfo is not None else d.replace(tzinfo=TZ)


TZ = local_tz()
STAT = {"открыта", "ждёт", "просрочена", "закрыта", "отменена"}
OPEN = {"открыта", "ждёт", "просрочена"}
ID_RE = re.compile(r"[A-Z]{4}-T\d+")
HERE = os.path.dirname(os.path.abspath(__file__))
SNAP_RE = re.compile(r"^tasks-(\d{4}-\d{2}-\d{2})\.md$")
MIN_RECEIPT_LEN = 15
DRAFT_MARK = "ЗАГОТОВКА, НЕ ОБНОВЛЕНА"  # маркер заготовки снимка: не полноценный снимок
DRAFT_RE = re.compile(r"^\s*>?\s*" + re.escape(DRAFT_MARK))
DRAFT_HEAD_LINES = 10  # маркер ищется только в первых строках файла (первой строкой его ставит seed_snapshot.py)
# механизм продвижения (SYSTEM.md раздел 7)
PROGRESS_FROM = dt.date(2026, 12, 12)  # проверки НЕТ NEXT / ПРОСРОЧЕН NEXT / ПРОСРОЧЕНА >3 ДНЕЙ действуют для снимков с этой даты
OPEN_STALE_DAYS = 7      # «открыта» без срока старше стольких дней обязана иметь Next
OVERDUE_MAX_DAYS = 3     # «просрочена» не дольше стольких дней без нового плана
NEXT_RE = re.compile(r"\bNext:\s*(\d{4}-\d{2}-\d{2}|\d{1,2}\.\d{1,2}\.\d{4})", re.I)
ISO_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
WEAK_WORDS = {"ок", "окей", "ok", "okay", "готово", "сделано", "да", "выполнено", "закрыто", "принято",
              "решил агент", "так решил агент", "решено", "есть", "нет", "done", "ready", "n/a", "na", "нд",
              "см выше", "как обычно", "по плану", "подтверждено", "проверено", "ясно"}

# --- проверяемые ссылки в квитанции ---
REFS = [
    ("id сообщения владельца", re.compile(r"\bt\d{2,}[usUS]\d*\b|\bs\d{3,}\b")),
    ("handoffs.log", re.compile(r"handoffs\.log|\b[A-Z]{4}-\d{6}-[\w-]+\b|\bL\d{1,4}\b")),
    ("id рутины", re.compile(r"\b[A-Z]{4}-R\d+\b|\bautomation-\d+\b")),
    ("файл/путь", re.compile(r"(?:/[\w.\-]+){2,}|\b[\w\-]+\.(?:md|py|log|pdf|json|jsonl|yml|yaml|sh|txt|csv|db|png|jpg|m4a|mp3|wav|ogg|docx|xlsx)\b|\b(?:staff|backups|plans|household)/[\w.\-/]+")),
    ("URL", re.compile(r"https?://\S+")),
    ("id письма/чата", re.compile(r"\b\d{6,}\b|\b[0-9a-f]{12,}\b")),
    ("номер заказа/брони", re.compile(r"\b(?=[A-Z0-9]*\d)(?=[A-Z0-9]*[A-Z])[A-Z0-9]{6,}\b")),
]
DATE_RE = re.compile(r"\b\d{4}-\d{2}-\d{2}\b|\b\d{1,2}\.\d{1,2}(?:\.\d{2,4})?\b")
SRC_RE = re.compile(r"«[^»]{3,}»|\b(?:чат\w*|письм\w*|звон\w*|сообщени\w*|рутин\w*|ответ\w*|лог\w*|файл\w*|источник\w*|"
                    r"gmail|tg|telegram|whatsapp|пост\w*|книг\w*|план\w*)\b", re.I)


# --- красная строка без пометки (SYSTEM.md раздел 8, t538s2836) ---
RED_RE = re.compile(r"^(НЕТ NEXT|ПРОСРОЧЕН NEXT|ПРОСРОЧЕНА >3 ДНЕЙ): ([A-Z]{4}-T\d+)")
DATE_ANY = r"(\d{4}-\d{2}-\d{2}|\d{1,2}\.\d{1,2}\.\d{4})"
MARK_DONE_RE = re.compile(r"сделано в мире\s*:\s*(?P<ev>\S.*)", re.I)
MARK_LIVE_RE = re.compile(r"живо\s*(?:→|->|=>)\s*Next\s*:?\s*" + DATE_ANY + r"(?P<step>.*)", re.I)
MARK_SASHA_RE = re.compile(r"(?<!не )(?<!не\s«)вынести\s+владельцу", re.I)
NEXT_STEP_RE = re.compile(r"\bNext:\s*" + DATE_ANY + r"\s*[,;:–—-]?\s*(?P<step>[^|;\n]{3,})", re.I)
# отписки, которые пометкой не считаются
BANNED_RE = re.compile(r"поправить\s+завтра|исправл\w+\s+(?:\S+\s+){0,3}в\s+снимке|в\s+снимке\s+следующего\s+дня|исправлю\s+завтра|"
                       r"разберу\s+(?:потом|позже)|агенту\s+сообщить", re.I)
ID_TOKEN_RE = re.compile(r"(?<![A-Za-z0-9])(?:(?P<p>[A-Z]{4})-)?T(?P<a>\d+)(?:\s*(?:…|\.\.\.|–|—|-)\s*T?(?P<b>\d+))?")
DISC_LINE_RE = re.compile(r"^(\d{4}-\d{2}-\d{2})\s*\|(.*)$")


def parse_date_any(v):
    try:
        if "-" in v:
            return dt.date.fromisoformat(v)
        d, mo, y = v.split(".")
        return dt.date(int(y), int(mo), int(d))
    except ValueError:
        return None


def expand_ids(field):
    """«STAF-T010, T043» / «PERS-T116…T129» / «WORK-T188» -> множество номеров строк (префикс переходит на голые «T043»)."""
    res, pfx = set(), None
    for m in ID_TOKEN_RE.finditer(field or ""):
        pfx = m.group("p") or pfx
        if not pfx:
            continue
        a = int(m.group("a"))
        b = int(m.group("b")) if m.group("b") else a
        if a <= b <= a + 200:
            for k in range(a, b + 1):
                res.add("%s-T%03d" % (pfx, k))
    return res


def load_marks(reg):
    """registry/discrepancies.md -> {номер строки: [(дата строки, текст после поля с номерами)]}. Нет файла — пусто."""
    marks = {}
    p = os.path.join(reg, "discrepancies.md")
    if not os.path.isfile(p):
        return marks
    with open(p, encoding="utf-8") as f:
        for line in f.read().splitlines():
            m = DISC_LINE_RE.match(line)
            if not m:
                continue
            cells = [x.strip() for x in m.group(2).split(" | ")]
            # поля: агент | номера | вид | статус (пометка стоит в «вид»/«статус», не в списке номеров)
            if len(cells) < 3:
                continue
            ids = expand_ids(cells[1])
            tail = " | ".join(cells[2:])
            for n in ids:
                marks.setdefault(n, []).append((dt.date.fromisoformat(m.group(1)), tail))
    return marks


def valid_mark(text, min_date):
    """True, если в тексте есть настоящая пометка владельца красной строки (SYSTEM.md раздел 8); отписки не считаются."""
    for cell in re.split(r"\s\|\s", text or ""):
        m = MARK_DONE_RE.search(cell)
        if m:
            ev = m.group("ev")
            if not BANNED_RE.search(ev) and receipt_problem(ev) is None:
                return True
        m = MARK_LIVE_RE.search(cell)
        if m:
            d = parse_date_any(m.group(1))
            step = re.sub(r"^[\s,;:–—-]*(?:и\s+)?", "", m.group("step") or "")
            if d and d >= min_date and re.search(r"[^\W\d_]{3,}", step) and not BANNED_RE.search(step):
                return True
        if MARK_SASHA_RE.search(cell):
            return True
    return False


def resolved_in_snapshot(n, newrows, ref):
    """Строка n (красная вчера) исправлена или помечена в сегодняшнем снимке (SYSTEM.md раздел 8: «в квитанции следующего снимка»)."""
    r = newrows.get(n)
    if r is None:
        return False
    if r["status"] in ("закрыта", "отменена") and receipt_problem(r["receipt"]) is None and not BANNED_RE.search(r["receipt"]):
        return True
    text = " | ".join(r[k] for k in ("what", "due", "receipt", "source", "upd"))
    if valid_mark(text, ref):
        return True
    if r["status"] in OPEN and not check_progress({n: r}, ref):
        for m in NEXT_STEP_RE.finditer(text):
            d = parse_date_any(m.group(1))
            if d and d >= ref and re.search(r"[^\W\d_]{3,}", m.group("step")) and not BANNED_RE.search(m.group("step")):
                return True
    return False


def parse_owners(reg):
    """rollout.md -> {префикс: агент}."""
    res = {}
    p = os.path.join(reg, "rollout.md")
    if os.path.isfile(p):
        with open(p, encoding="utf-8") as f:
            for line in f:
                c = [x.strip() for x in line.strip().strip("|").split("|")]
                if len(c) >= 3 and re.fullmatch(r"[A-Z]{4}", c[1]):
                    res[c[1]] = c[0]
    return res


def check_unmarked_red(old_rows, new_rows, old_date, ref, marks, owners=None):
    """Красные строки вчерашнего снимка без пометки к сегодняшней сверке -> список «СРОЧНО БЕЗ ПОМЕТКИ: …»."""
    owners = owners or {}
    red = {}
    for x in check_progress(old_rows, old_date):
        m = RED_RE.match(x)
        if m:
            red.setdefault(m.group(2), []).append(m.group(1))
    out = []
    for n in sorted(red, key=num):
        if any(d >= old_date and valid_mark(t, old_date) for d, t in marks.get(n, [])):
            continue
        if resolved_in_snapshot(n, new_rows, ref):
            continue
        owner = owners.get(prefix(n), prefix(n))
        to = ("владелец — сам Chief of Staff: Sysadmin проверяет по discrepancies.md и пишет владельцу 2–3 строки"
              if prefix(n) == "STAF" else "владельцу (%s) и Chief of Staff" % owner)
        out.append("СРОЧНО БЕЗ ПОМЕТКИ: %s — красная строка снимка %s (%s) не получила пометку к сверке %s: нет ни «сделано в мире: <свидетельство>», "
                   "ни «живо → Next <дата> и шаг», ни «вынести владельцу» (в discrepancies.md с датой не раньше %s и в сегодняшнем снимке); "
                   "тревога: %s" % (n, old_date, ", ".join(red[n]), ref, old_date, to))
    return out


def today_nicosia(now=None):
    """Сегодняшняя дата в местном поясе системы. now — aware-datetime (для тестов)."""
    now = now or dt.datetime.now(dt.timezone.utc)
    return now.astimezone(TZ).date()


def now_local():
    return dt.datetime.now(dt.timezone.utc).astimezone(TZ)


def num(n):
    return int(n.split("-T")[1])


def prefix(n):
    return n.split("-T")[0]


def split_cells(line):
    return [x.strip() for x in re.split(r"\s\|\s", line.strip().strip("|").strip())]


def is_sep(line):
    c = split_cells(line) if line.lstrip().startswith("|") else None
    return bool(c) and set("".join(c)) <= set("-: ") and "-" in "".join(c)


def load_text(text):
    """-> dict(rows, nxt, dup, tables, bad_rows, short_rows, broken).
    Блок строк, начинающийся с заголовка (за ним строка |---|), — таблица. Блок без заголовка, идущий после
    пустой строки среди строк с номерами, считается продолжением предыдущей таблицы (broken += 1)."""
    rows, dup, bad, short, tables = {}, [], [], [], []
    nxt, broken = None, 0
    lines = text.splitlines()
    in_table, cur = False, None  # cur: индекс таблицы, в которую идут строки
    for i, line in enumerate(lines):
        m = re.match(r"Следующий свободный номер:\s*[A-Z]{4}-T(\d+)", line)
        if m:
            nxt = int(m.group(1))
        if not line.lstrip().startswith("|"):
            in_table = False
            continue
        c = split_cells(line)
        if not in_table:
            in_table = True
            nxt_line = lines[i + 1] if i + 1 < len(lines) else ""
            if is_sep(nxt_line):
                tables.append(c[0] if c else "")
                cur = len(tables) - 1
                continue
            if cur is not None and ID_RE.fullmatch(c[0] if c else ""):
                broken += 1  # строки без заголовка после разрыва: продолжение прежней таблицы
            else:
                tables.append(c[0] if c else "")
                cur = len(tables) - 1
                continue
        if is_sep(line):
            continue
        if not ID_RE.fullmatch(c[0] if c else ""):
            continue
        n = c[0]
        first_main = next((k for k, t in enumerate(tables) if t.startswith("№")), -1)
        if cur is None or cur != first_main:
            bad.append((n, len(c)))
            continue
        if len(c) < 8:
            short.append((n, len(c)))
            c += [""] * (8 - len(c))
        if n in rows:
            dup.append(n)
        rows[n] = dict(who=c[1], what=c[2], due=c[3], status=c[4], receipt=c[5], source=c[6], upd=c[7])
    return dict(rows=rows, nxt=nxt, dup=dup, tables=tables, bad_rows=bad, short_rows=short, broken=broken)


def is_draft_text(text):
    """True, если в первых строках файла есть строка-маркер «ЗАГОТОВКА, НЕ ОБНОВЛЕНА» (заготовка, а не полноценный снимок)."""
    return any(DRAFT_RE.match(l) for l in text.splitlines()[:DRAFT_HEAD_LINES])


def is_draft(path):
    try:
        with open(path, encoding="utf-8") as f:
            return is_draft_text("".join(f.readline() for _ in range(DRAFT_HEAD_LINES)))
    except OSError:
        return False


def load(path):
    with open(path, encoding="utf-8") as f:
        return load_text(f.read())


def receipt_problem(receipt):
    """None, если квитанция проверяема; иначе причина слабости."""
    r = receipt.strip()
    norm = re.sub(r"[^\w\s/]", "", r.lower(), flags=re.U).strip()
    if norm in WEAK_WORDS or not norm:
        return "слово-пустышка"
    if len(r) < MIN_RECEIPT_LEN:
        return "короче %d знаков" % MIN_RECEIPT_LEN
    for _, rx in REFS:
        if rx.search(r):
            return None
    if DATE_RE.search(r) and SRC_RE.search(r):
        return None
    return "нет проверяемой ссылки (id, файл, handoffs.log, URL, номер, дата с источником)"


def _iso(text, anchored):
    m = (ISO_RE.match if anchored else ISO_RE.search)((text or "").strip())
    if not m:
        return None
    try:
        return dt.date.fromisoformat(m.group(0))
    except ValueError:
        return None


def next_dates(text):
    """Все корректные даты из пометок «Next: ГГГГ-ММ-ДД» / «Next: ДД.ММ.ГГГГ» в тексте."""
    res = []
    for m in NEXT_RE.finditer(text or ""):
        v = m.group(1)
        try:
            if "-" in v:
                res.append(dt.date.fromisoformat(v))
            else:
                d, mo, y = v.split(".")
                res.append(dt.date(int(y), int(mo), int(d)))
        except ValueError:
            continue
    return res


def check_progress(rows, ref):
    """Механизм продвижения (SYSTEM.md раздел 7). rows — load()["rows"], ref — дата снимка. -> список строк «КАТЕГОРИЯ: детали»."""
    out = []
    for n in sorted(rows, key=num):
        r = rows[n]
        st = r["status"]
        if st not in OPEN:
            continue
        due = _iso(r["due"], True)
        upd = _iso(r["upd"], False)
        nexts = next_dates(" | ".join(r[k] for k in ("what", "due", "receipt", "source", "upd")))
        label = "%s (%s) %s" % (n, st, r["what"][:60])
        if not nexts:
            need = st in ("ждёт", "просрочена")
            if st == "открыта" and not due and (upd is None or (ref - upd).days > OPEN_STALE_DAYS):
                need = True
            if need:
                why = "срока нет" if not due else "срок %s" % due
                if st == "открыта":
                    why += ", обновлено %s" % (upd or "дата не разобрана")
                out.append("НЕТ NEXT: %s — нет «Next: <дата>, <действие>» (%s)" % (label, why))
        elif max(nexts) < ref:
            out.append("ПРОСРОЧЕН NEXT: %s — Next %s раньше даты снимка %s" % (label, max(nexts), ref))
        if st == "просрочена":
            base, what = (due, "срок") if due else (upd, "обновлено")
            if base and (ref - base).days > OVERDUE_MAX_DAYS:
                out.append("ПРОСРОЧЕНА >3 ДНЕЙ: %s — %s %s, %d дн. на %s" % (label, what, base, (ref - base).days, ref))
    return out


def check(old, new, today, snap_date=None, progress_from=None, old_date=None, marks=None, owners=None):
    """old, new — результаты load(); old может быть None/пустым. -> список строк «КАТЕГОРИЯ: детали»."""
    out = []
    orows, rows = (old or {}).get("rows", {}), new["rows"]
    pfxs = {}
    for n in rows:
        pfxs[prefix(n)] = pfxs.get(prefix(n), 0) + 1
    PFX = max(pfxs, key=pfxs.get) if pfxs else "XXXX"
    if len(pfxs) > 1:
        out.append("СМЕШАННЫЕ ПРЕФИКСЫ: " + ", ".join("%s×%d" % kv for kv in sorted(pfxs.items())))
    if snap_date and snap_date > today:
        out.append("СНИМОК С ДАТОЙ В БУДУЩЕМ: дата в имени файла %s, сегодня %s" % (snap_date, today))
    if len([t for t in new["tables"] if t.startswith("№")]) > 1 or any(not t.startswith("№") for t in new["tables"]):
        out.append("ВТОРАЯ ТАБЛИЦА В СНИМКЕ: таблиц %d, заголовки первых ячеек: %s; строк с номерами в лишних таблицах: %d (%s)" % (
            len(new["tables"]), ", ".join("«%s»" % t for t in new["tables"]), len(new["bad_rows"]),
            ", ".join(sorted({n for n, _ in new["bad_rows"]}))[:120]))
    if new.get("broken"):
        out.append("ТАБЛИЦА РАЗОРВАНА: пустая строка внутри таблицы, %d раз; строки после разрыва учтены" % new["broken"])
    for n, k in new["short_rows"]:
        out.append("СТРОКА НЕ ПО ФОРМАТУ: %s — %d столбцов вместо 8" % (n, k))
    for n in new["dup"]:
        out.append("ДУБЛЬ НОМЕРА: %s встречается в сегодняшнем снимке больше одного раза" % n)
    for n in sorted(orows, key=num):
        if n not in rows:
            out.append("ПРОПАЛ НОМЕР: %s («%s») есть во вчерашнем снимке, нет в сегодняшнем" % (n, orows[n]["what"][:60]))
    for n in sorted(rows, key=num):
        r = rows[n]
        if not r["status"].strip():
            out.append("ПУСТОЙ СТАТУС: %s %s" % (n, r["what"][:60]))
        elif r["status"] not in STAT:
            out.append("НЕВЕРНЫЙ СТАТУС: %s — «%s»" % (n, r["status"]))
        if r["receipt"].startswith("НЕТ КВИТАНЦИИ") or not r["receipt"].strip():
            out.append("НЕТ КВИТАНЦИИ: %s (%s) %s" % (n, r["status"], r["what"][:60]))
        else:
            why = receipt_problem(r["receipt"])
            if why:
                out.append("СЛАБАЯ КВИТАНЦИЯ: %s (%s) «%s» — %s" % (n, r["status"], r["receipt"][:70], why))
        if n in orows and orows[n]["status"] != r["status"] and orows[n]["receipt"] == r["receipt"]:
            out.append("СТАТУС БЕЗ НОВОЙ КВИТАНЦИИ: %s %s → %s, квитанция не изменилась" % (n, orows[n]["status"], r["status"]))
        if n in orows and orows[n]["status"] in ("закрыта", "отменена") and r["status"] in OPEN and orows[n]["receipt"] == r["receipt"]:
            out.append("ВОЗОБНОВЛЕНА БЕЗ КВИТАНЦИИ: %s" % n)
        m = re.match(r"(\d{4}-\d{2}-\d{2})", r["due"])
        if m:
            try:
                d = dt.date.fromisoformat(m.group(1))
            except ValueError:
                d = None
        else:
            d = None
        if d and r["status"] in ("открыта", "ждёт") and d < today:
            out.append("СРОК ПРОШЁЛ, СТАТУС НЕ «просрочена»: %s срок %s, статус %s" % (n, d, r["status"]))
        if d and r["status"] == "просрочена" and d >= today:
            out.append("«просрочена», НО СРОК ЕЩЁ НЕ ПРОШЁЛ: %s срок %s" % (n, d))
        if r["status"] == "просрочена" and not d:
            out.append("«просрочена» БЕЗ ДАТЫ СРОКА: %s" % n)
    ref = snap_date or today
    if ref >= (progress_from or PROGRESS_FROM):
        out += check_progress(rows, ref)
    # красные строки вчерашнего снимка без пометки (SYSTEM.md раздел 8); без вчерашнего снимка и его даты «следующей сверки» нет
    if marks is not None and orows and old_date and old_date >= (progress_from or PROGRESS_FROM):
        out += check_unmarked_red(orows, rows, old_date, ref, marks, owners)
    nums = sorted(num(n) for n in rows if prefix(n) == PFX)
    if nums:
        miss = [i for i in range(1, nums[-1] + 1) if i not in nums]
        if miss:
            out.append("ПРОПУСКИ В НУМЕРАЦИИ: " + ", ".join("%s-T%03d" % (PFX, i) for i in miss))
        if new["nxt"] is None:
            out.append("НЕТ строки «Следующий свободный номер»")
        elif new["nxt"] != nums[-1] + 1:
            out.append("«Следующий свободный номер» %s-T%03d не равен максимум+1 (%s-T%03d)" % (PFX, new["nxt"], PFX, nums[-1] + 1))
    return out


# ---------- заморозка ----------
def sha256_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(65536), b""):
            h.update(b)
    return h.hexdigest()


def read_manifest(reg):
    p = os.path.join(reg, "manifest.jsonl")
    res = {}
    if os.path.exists(p):
        with open(p, encoding="utf-8") as f:
            lines = f.read().splitlines()
        for line in lines:
            line = line.strip()
            if line:
                try:
                    d = json.loads(line)
                except ValueError:
                    continue
                res.setdefault((d["agent"], d["file"]), d)  # первая запись — сдача
    return res


def snap_id(path):
    p = os.path.abspath(path)
    return os.path.basename(os.path.dirname(p)), os.path.basename(p)


def frozen_path(reg, agent, fname):
    return os.path.join(reg, agent, "frozen", fname)


def record(path, reg, now=None):
    """Заморозить снимок, если его нет в манифесте. -> запись или None. Заготовку с маркером не замораживаем:
    её заменит полноценный снимок, а замороженная копия с маркером сделала бы замену «изменением после сдачи»."""
    if is_draft(path):
        return None
    agent, fname = snap_id(path)
    if agent == "frozen":
        # замороженную копию повторно не замораживаем (иначе registry/frozen/frozen/ и agent "frozen" в манифесте)
        return None
    man = read_manifest(reg)
    if (agent, fname) in man:
        return None
    now = now or now_local()
    fp = frozen_path(reg, agent, fname)
    os.makedirs(os.path.dirname(fp), exist_ok=True)
    if not os.path.exists(fp):
        shutil.copyfile(path, fp)
        os.chmod(fp, 0o444)
    rec = dict(agent=agent, file=fname, sha256=sha256_file(path), size=os.path.getsize(path),
               recorded=now.isoformat(timespec="seconds"))
    with open(os.path.join(reg, "manifest.jsonl"), "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return rec


def frozen_state(path, reg):
    """-> (status, record, frozen_file): status in 'нет', 'цел', 'изменён'."""
    agent, fname = snap_id(path)
    rec = read_manifest(reg).get((agent, fname))
    if not rec:
        return "нет", None, None
    fp = frozen_path(reg, agent, fname)
    cur = sha256_file(path)
    return ("цел" if cur == rec["sha256"] else "изменён"), rec, (fp if os.path.exists(fp) else None)


def diff_frozen(frozen_file, cur_path):
    a, b = load(frozen_file), load(cur_path)
    ar, br = a["rows"], b["rows"]
    chg = [n for n in ar if n in br and ar[n] != br[n]]
    add = [n for n in br if n not in ar]
    rem = [n for n in ar if n not in br]
    extra_tab = len(b["tables"]) - len(a["tables"])
    parts = ["строк реестра было %d, стало %d" % (len(ar), len(br))]
    if chg:
        parts.append("изменены: " + ", ".join(sorted(chg, key=num)[:20]))
    if add:
        parts.append("добавлены: " + ", ".join(sorted(add, key=num)[:20]))
    if rem:
        parts.append("удалены: " + ", ".join(sorted(rem, key=num)[:20]))
    if extra_tab > 0:
        parts.append("добавлено таблиц: %d (строк с номерами в них: %d)" % (extra_tab, len(b["bad_rows"]) - len(a["bad_rows"])))
    if len(parts) == 1 and not chg:
        parts.append("строки реестра те же, изменён текст вне таблицы или форматирование")
    return "; ".join(parts)


def freeze_report(path, reg, label):
    st, rec, ff = frozen_state(path, reg)
    if st != "изменён":
        return None
    msg = "СНИМОК ИЗМЕНЁН ПОСЛЕ СДАЧИ: %s (%s): сдан %s, sha256 %s…, размер %d → теперь %s…, %d" % (
        os.path.join(*snap_id(path)), label, rec["recorded"], rec["sha256"][:10], rec["size"],
        sha256_file(path)[:10], os.path.getsize(path))
    if ff:
        msg += "; против замороженной копии: " + diff_frozen(ff, path)
    else:
        msg += "; замороженной копии нет, сравнить нельзя"
    return msg


def freeze_all(reg, today, now=None):
    done = []
    if not os.path.isdir(reg):
        return done
    for agent in sorted(os.listdir(reg)):
        d = os.path.join(reg, agent)
        if not os.path.isdir(d):
            continue
        for fn in sorted(os.listdir(d)):
            m = SNAP_RE.match(fn)
            if m and dt.date.fromisoformat(m.group(1)) <= today:
                rec = record(os.path.join(d, fn), reg, now)
                if rec:
                    done.append(rec)
    return done


def parse_args(argv):
    opts = dict(today=None, progress_from=None, no_record=False, reg=HERE, freeze_all=False, files=[])
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == "--today":
            i += 1
            opts["today"] = dt.date.fromisoformat(argv[i])
        elif a == "--progress-from":
            i += 1
            opts["progress_from"] = dt.date.fromisoformat(argv[i])
        elif a == "--registry-dir":
            i += 1
            opts["reg"] = argv[i]
        elif a == "--no-record":
            opts["no_record"] = True
        elif a == "--freeze-all":
            opts["freeze_all"] = True
        elif a.startswith("--"):
            raise ValueError("неизвестный ключ " + a)
        else:
            opts["files"].append(a)
        i += 1
    return opts


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    try:
        o = parse_args(argv)
    except (ValueError, IndexError) as e:
        print("Ошибка запуска: %s\n%s" % (e, __doc__))
        return 2
    today = o["today"] or today_nicosia()
    reg = o["reg"]
    if o["freeze_all"]:
        done = freeze_all(reg, today)
        print("Заморожено снимков: %d (сегодня %s)" % (len(done), today))
        for r in done:
            print(" - %s/%s sha256 %s… %d байт" % (r["agent"], r["file"], r["sha256"][:10], r["size"]))
        return 0
    files = o["files"]
    if len(files) not in (1, 2):
        print(__doc__)
        return 2
    for p in files:
        if not os.path.isfile(p):
            print("Ошибка запуска: нет файла " + p)
            return 2
    newp = files[-1]
    oldp = files[0] if len(files) == 2 else None
    out = []
    old = None
    if oldp:
        st, rec, ff = frozen_state(oldp, reg)
        old = load(ff) if (st != "нет" and ff) else load(oldp)
        rep = freeze_report(oldp, reg, "вчерашний; сверка идёт по замороженной копии" if ff else "вчерашний")
        if rep:
            out.append(rep)
    new = load(newp)
    m = SNAP_RE.match(os.path.basename(newp))
    snap_date = dt.date.fromisoformat(m.group(1)) if m else None
    rep = freeze_report(newp, reg, "сегодняшний")
    if rep:
        out.append(rep)
    mo = SNAP_RE.match(os.path.basename(oldp)) if oldp else None
    old_date = dt.date.fromisoformat(mo.group(1)) if mo else None
    out += check(old, new, today, snap_date, o["progress_from"], old_date=old_date, marks=load_marks(reg), owners=parse_owners(reg))
    cnt = {}
    for r in new["rows"].values():
        cnt[r["status"]] = cnt.get(r["status"], 0) + 1
    print("Снимок: %s → %s; сегодня %s; строк: %s вчера, %d сегодня" % (
        oldp or "—", newp, today, len(old["rows"]) if old else "—", len(new["rows"])))
    for label, pth in (("вчерашний", oldp), ("сегодняшний", newp)):
        if pth and is_draft(pth):
            print("ЗАГОТОВКА: %s снимок %s с маркером «%s», это не полноценный снимок (не заморожен, в «снимков N/8» не засчитывается)" % (
                label, pth, DRAFT_MARK))
    pf = o["progress_from"] or PROGRESS_FROM
    if (snap_date or today) < pf:
        print("Проверки §15 (НЕТ NEXT, ПРОСРОЧЕН NEXT, ПРОСРОЧЕНА >3 ДНЕЙ) не применяются к снимкам до %s (--progress-from)" % pf)
    print("Статусы сегодня: " + ", ".join("%s %d" % (k, cnt[k]) for k in sorted(cnt)))
    cats = {}
    for x in out:
        k = x.split(":")[0]
        cats[k] = cats.get(k, 0) + 1
    print("Расхождений: %d" % len(out))
    if cats:
        print("По категориям: " + "; ".join("%s %d" % kv for kv in sorted(cats.items())))
    for x in out:
        print(" - " + x)
    if not o["no_record"] and (snap_date is None or snap_date <= today):
        for p in ([oldp] if oldp else []) + [newp]:
            mm = SNAP_RE.match(os.path.basename(p))
            if mm and dt.date.fromisoformat(mm.group(1)) > today:
                continue
            if mm:
                rec = record(p, reg)
                if rec:
                    print("Заморожен: %s/%s sha256 %s…" % (rec["agent"], rec["file"], rec["sha256"][:10]))
    return 1 if out else 0


if __name__ == "__main__":
    sys.exit(main())
