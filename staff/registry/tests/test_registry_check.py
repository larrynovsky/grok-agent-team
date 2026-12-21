# -*- coding: utf-8 -*-
"""Тесты registry_check.py. Запуск: python3 -m unittest -v /home/box/agent-data/staff/registry/tests/test_registry_check.py
(pytest тоже подойдёт, но не нужен). Тесты работают во временных каталогах и ничего не пишут в реальный реестр."""
import contextlib, datetime as dt, importlib.util, io, json, os, shutil, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(os.path.dirname(HERE), "registry_check.py")
spec = importlib.util.spec_from_file_location("registry_check", SCRIPT)
rc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rc)

HEAD = ("| № | Кто → кому | Что | Срок | Статус | Квитанция статуса | Источник (откуда задача) | Обновлено |\n"
        "|---|---|---|---|---|---|---|---|\n")
GOOD = "t298u «Подготовь вопрос» и handoffs.log L57"


def row(pfx, n, status="открыта", receipt=GOOD, due="без срока", what="Задача"):
    return "| %s-T%03d | владелец → X | %s | %s | %s | %s | src | 2026-11-27 |\n" % (pfx, n, what, due, status, receipt)


def snap(pfx, rows, nxt=None, extra=""):
    nums = [int(r.split("-T")[1][:3]) for r in rows]
    nxt = nxt if nxt is not None else (max(nums) + 1 if nums else 1)
    return "# Реестр\n\n" + HEAD + "".join(rows) + "\nСледующий свободный номер: %s-T%03d\n" % (pfx, nxt) + extra


def slurp(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def cats(lines):
    return [x.split(":")[0] for x in lines]


def run(argv):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = rc.main(argv)
    return code, buf.getvalue()


class Base(unittest.TestCase):
    TODAY = dt.date(2026, 11, 27)

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="regtest-")
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def write(self, agent, fname, text):
        d = os.path.join(self.tmp, agent)
        os.makedirs(d, exist_ok=True)
        p = os.path.join(d, fname)
        with open(p, "w", encoding="utf-8") as f:
            f.write(text)
        return p

    def chk(self, old_text, new_text, snap_date=None):
        old = rc.load_text(old_text) if old_text is not None else None
        return rc.check(old, rc.load_text(new_text), self.TODAY, snap_date)


class Prefixes(Base):
    def test_generic_prefixes_clean(self):
        for pfx in ("WORK", "META", "STAF", "PERS", "SYSA"):
            t = snap(pfx, [row(pfx, 1), row(pfx, 2, "закрыта")])
            self.assertEqual(self.chk(t, t), [], pfx)

    def test_num_splits_on_dash_T(self):
        self.assertEqual(rc.num("META-T005"), 5)  # раньше ломалось на «T» в META
        self.assertEqual(rc.num("STAF-T044"), 44)
        self.assertEqual(rc.num("WORK-T105"), 105)
        self.assertEqual(rc.prefix("META-T005"), "META")

    def test_meta_numbering_gap_message_uses_prefix(self):
        t = snap("META", [row("META", 1), row("META", 3)], nxt=4)
        out = self.chk(t, t)
        self.assertTrue(any(x.startswith("ПРОПУСКИ В НУМЕРАЦИИ") and "META-T002" in x for x in out), out)

    def test_mixed_prefixes(self):
        t = snap("STAF", [row("STAF", 1), row("WORK", 2)])
        self.assertIn("СМЕШАННЫЕ ПРЕФИКСЫ", cats(self.chk(t, t)))


class Receipts(Base):
    def one(self, status, receipt):
        t = snap("WORK", [row("WORK", 1, status, receipt)])
        return cats(self.chk(t, t))

    def test_missing_receipt(self):
        self.assertEqual(self.one("закрыта", ""), ["НЕТ КВИТАНЦИИ"])
        self.assertEqual(self.one("закрыта", "НЕТ КВИТАНЦИИ: решил агент"), ["НЕТ КВИТАНЦИИ"])

    def test_weak_receipts(self):
        for w in ("ок", "ОК.", "готово", "сделано", "да", "—", "-", "выполнено", "решил агент",
                  "все хорошо, вроде", "владелец согласился устно, потом"):
            self.assertEqual(self.one("закрыта", w), ["СЛАБАЯ КВИТАНЦИЯ"], w)

    def test_weak_for_every_status(self):
        for st in ("открыта", "ждёт", "закрыта", "отменена"):
            self.assertEqual(self.one(st, "ок"), ["СЛАБАЯ КВИТАНЦИЯ"], st)

    def test_strong_receipts(self):
        strong = ["handoffs.log L245: WAITING ON подрядчик", "владелец t298u «Да, это я»", "TRAV-R19 26.11 11:54: оба рейса по плану",
                  "Файл /home/box/agent-data/staff/plans/2026-11-27/virgil.md", "см. https://example.com/order/1",
                  "Gmail 9c0ffee1234abcd5, счёт магазина", "Поезд QW7KZ2, 1.12 и 3.12", "STAF-271127-REGHARDEN OPEN",
                  "Чат Travel Concierge 26.11 08:07 UTC, сообщение владельцу", "TG 17.11 18:19: владелец прислал адрес",
                  "письмо msg 40400017 без ответа"]
        for s in strong:
            self.assertEqual(self.one("закрыта", s), [], s)

    def test_overdue_formula_is_strong(self):
        t = snap("WORK", [row("WORK", 1, "просрочена", "срок прошёл, ответа в источниках нет, проверено 2026-11-27", due="2026-11-01")])
        self.assertEqual(self.chk(t, t), [])

    def test_overdue_new_template_with_place_is_strong(self):
        # SYSTEM.md §4 (редакция 04.12.2026, §12): статус по сроку, квитанция называет место проверки и другой путь исполнения
        receipts = [
            "срок прошёл; проверено 2026-12-04 в канале t.me/s/scaling_ai (пост 31 открыт, правка на месте, перевыложения нет); не нашёл; другой путь исполнения: ответ мог быть в личном чате, проверить нельзя",
            "срок прошёл; проверено 04.12 в письмах Gmail и чате владельца; не нашёл; другой путь исполнения: звонок, проверить нельзя",
        ]
        for r in receipts:
            t = snap("WORK", [row("WORK", 1, "просрочена", r, due="2026-11-01")])
            self.assertEqual(self.chk(t, t), [], r)

    def test_overdue_template_still_needs_due_date(self):
        t = snap("WORK", [row("WORK", 1, "просрочена", "срок прошёл; проверено 2026-12-04 в канале t.me/s/scaling_ai; не нашёл", due="без срока")])
        self.assertIn("«просрочена» БЕЗ ДАТЫ СРОКА", cats(self.chk(t, t)))

    def test_status_change_without_receipt(self):
        old = snap("WORK", [row("WORK", 1, "открыта")])
        new = snap("WORK", [row("WORK", 1, "закрыта")])
        self.assertIn("СТАТУС БЕЗ НОВОЙ КВИТАНЦИИ", cats(self.chk(old, new)))
        new2 = snap("WORK", [row("WORK", 1, "закрыта", "handoffs.log L300 CLOSED")])
        self.assertEqual(self.chk(old, new2), [])

    def test_reopened_without_receipt(self):
        old = snap("WORK", [row("WORK", 1, "закрыта")])
        new = snap("WORK", [row("WORK", 1, "открыта")])
        self.assertIn("ВОЗОБНОВЛЕНА БЕЗ КВИТАНЦИИ", cats(self.chk(old, new)))


class Structure(Base):
    def test_duplicate_numbers(self):
        t = snap("WORK", [row("WORK", 1), row("WORK", 2), row("WORK", 2)], nxt=3)
        self.assertIn("ДУБЛЬ НОМЕРА", cats(self.chk(t, t)))

    def test_empty_status(self):
        t = snap("WORK", [row("WORK", 1, "")])
        self.assertIn("ПУСТОЙ СТАТУС", cats(self.chk(t, t)))
        t = snap("WORK", [row("WORK", 1, "сделана")])
        self.assertIn("НЕВЕРНЫЙ СТАТУС", cats(self.chk(t, t)))

    def test_vanished_number(self):
        old = snap("WORK", [row("WORK", 1), row("WORK", 2)])
        new = snap("WORK", [row("WORK", 1)])
        self.assertIn("ПРОПАЛ НОМЕР", cats(self.chk(old, new)))

    def test_next_free_number(self):
        t = snap("WORK", [row("WORK", 1), row("WORK", 2)], nxt=5)
        self.assertTrue(any(x.startswith("«Следующий свободный номер»") for x in self.chk(t, t)))

    def test_overdue_rules(self):
        t = snap("WORK", [row("WORK", 1, "открыта", due="2026-11-01"), row("WORK", 2, "просрочена", due="2026-12-01")])
        c = cats(self.chk(t, t))
        self.assertIn("СРОК ПРОШЁЛ, СТАТУС НЕ «просрочена»", c)
        self.assertIn("«просрочена», НО СРОК ЕЩЁ НЕ ПРОШЁЛ", c)

    def test_appended_second_table(self):
        extra = ("\n## Смена статусов\n| ID | Было | Стало | Квитанция |\n|---|---|---|---|\n"
                 "| WORK-T001 | открыта | закрыта | t298u |\n| WORK-T002 | ждёт | закрыта | t298u |\n")
        t = snap("WORK", [row("WORK", 1), row("WORK", 2)], extra=extra)
        out = self.chk(t, t)
        self.assertIn("ВТОРАЯ ТАБЛИЦА В СНИМКЕ", cats(out))
        # лишние строки не должны давать ложные «ДУБЛЬ НОМЕРА» и «НЕВЕРНЫЙ СТАТУС»
        self.assertNotIn("ДУБЛЬ НОМЕРА", cats(out))
        self.assertNotIn("НЕВЕРНЫЙ СТАТУС", cats(out))
        self.assertEqual(len(rc.load_text(t)["rows"]), 2)

    def test_blank_line_inside_table_is_flagged_but_counted(self):
        body = HEAD + row("STAF", 1) + "\n" + row("STAF", 2) + "\nСледующий свободный номер: STAF-T003\n"
        out = self.chk(body, body)
        self.assertEqual(cats(out), ["ТАБЛИЦА РАЗОРВАНА"])
        self.assertEqual(len(rc.load_text(body)["rows"]), 2)

    def test_future_dated_snapshot(self):
        t = snap("WORK", [row("WORK", 1)])
        self.assertIn("СНИМОК С ДАТОЙ В БУДУЩЕМ", cats(self.chk(t, t, dt.date(2026, 11, 28))))
        self.assertEqual(self.chk(t, t, dt.date(2026, 11, 27)), [])


class Freeze(Base):
    def test_record_and_unchanged(self):
        reg = self.tmp
        p = self.write("work-assistant", "tasks-2026-11-27.md", snap("WORK", [row("WORK", 1)]))
        rec = rc.record(p, reg)
        self.assertEqual(rec["agent"], "work-assistant")
        self.assertEqual(len(rec["sha256"]), 64)
        self.assertTrue(os.path.exists(os.path.join(reg, "work-assistant", "frozen", "tasks-2026-11-27.md")))
        self.assertIsNone(rc.record(p, reg))  # повторно не записывается
        self.assertEqual(len(slurp(os.path.join(reg, "manifest.jsonl")).splitlines()), 1)
        self.assertEqual(rc.frozen_state(p, reg)[0], "цел")

    def test_changed_after_freeze_is_reported_with_diff(self):
        reg = self.tmp
        text = snap("WORK", [row("WORK", 1), row("WORK", 2)])
        p = self.write("work-assistant", "tasks-2026-11-27.md", text)
        rc.record(p, reg)
        changed = text.replace("| WORK-T001 | владелец → X | Задача | без срока | открыта", "| WORK-T001 | владелец → X | Задача | без срока | закрыта")
        changed = changed.replace("\nСледующий", row("WORK", 3) + "\nСледующий").replace("T003\n", "T004\n")
        changed += "\n| ID | Было |\n|---|---|\n| WORK-T002 | ждёт |\n"
        self.write("work-assistant", "tasks-2026-11-27.md", changed)
        self.assertEqual(rc.frozen_state(p, reg)[0], "изменён")
        msg = rc.freeze_report(p, reg, "сегодняшний")
        self.assertTrue(msg.startswith("СНИМОК ИЗМЕНЁН ПОСЛЕ СДАЧИ"), msg)
        self.assertIn("изменены: WORK-T001", msg)
        self.assertIn("добавлены: WORK-T003", msg)
        self.assertIn("добавлено таблиц: 1", msg)
        # frozen-копия осталась прежней
        fp = os.path.join(reg, "work-assistant", "frozen", "tasks-2026-11-27.md")
        self.assertEqual(slurp(fp), text)

    def test_main_reports_changed_and_exit_code(self):
        reg = self.tmp
        old = self.write("work-assistant", "tasks-2026-11-26.md", snap("WORK", [row("WORK", 1)]))
        new = self.write("work-assistant", "tasks-2026-11-27.md", snap("WORK", [row("WORK", 1)]))
        code, out = run([old, new, "--today", "2026-11-27", "--registry-dir", reg])
        self.assertEqual(code, 0, out)
        self.assertIn("Заморожен: work-assistant/tasks-2026-11-27.md", out)
        self.write("work-assistant", "tasks-2026-11-27.md", snap("WORK", [row("WORK", 1), row("WORK", 2)]))
        code, out = run([old, new, "--today", "2026-11-27", "--registry-dir", reg])
        self.assertEqual(code, 1, out)
        self.assertIn("СНИМОК ИЗМЕНЁН ПОСЛЕ СДАЧИ", out)

    def test_old_snapshot_compared_in_frozen_form(self):
        reg = self.tmp
        old_text = snap("WORK", [row("WORK", 1), row("WORK", 2)])
        old = self.write("work-assistant", "tasks-2026-11-26.md", old_text)
        rc.record(old, reg)
        self.write("work-assistant", "tasks-2026-11-26.md", snap("WORK", [row("WORK", 1)]))  # задним числом «потёрли» строку
        new = self.write("work-assistant", "tasks-2026-11-27.md", snap("WORK", [row("WORK", 1)]))
        code, out = run([old, new, "--today", "2026-11-27", "--registry-dir", reg, "--no-record"])
        self.assertEqual(code, 1)
        self.assertIn("ПРОПАЛ НОМЕР: WORK-T002", out)  # видно только благодаря замороженной копии
        self.assertIn("СНИМОК ИЗМЕНЁН ПОСЛЕ СДАЧИ", out)

    def test_no_record_flag_and_future_snapshot_not_frozen(self):
        reg = self.tmp
        p = self.write("work-assistant", "tasks-2026-11-27.md", snap("WORK", [row("WORK", 1)]))
        run([p, "--today", "2026-11-27", "--registry-dir", reg, "--no-record"])
        self.assertFalse(os.path.exists(os.path.join(reg, "manifest.jsonl")))
        fut = self.write("work-assistant", "tasks-2026-11-28.md", snap("WORK", [row("WORK", 1)]))
        run([fut, "--today", "2026-11-27", "--registry-dir", reg])
        self.assertFalse(os.path.exists(os.path.join(reg, "manifest.jsonl")))

    def test_freeze_all(self):
        reg = self.tmp
        self.write("work-assistant", "tasks-2026-11-27.md", snap("WORK", [row("WORK", 1)]))
        self.write("sysadmin", "tasks-2026-11-27.md", snap("SYSA", [row("SYSA", 1)]))
        self.write("sysadmin", "tasks-2026-11-29.md", snap("SYSA", [row("SYSA", 1)]))
        self.write("sysadmin", "tasks.md", "живой реестр")
        code, out = run(["--freeze-all", "--today", "2026-11-27", "--registry-dir", reg])
        self.assertEqual(code, 0)
        lines = [json.loads(x) for x in slurp(os.path.join(reg, "manifest.jsonl")).splitlines()]
        self.assertEqual(sorted((l["agent"], l["file"]) for l in lines),
                         [("sysadmin", "tasks-2026-11-27.md"), ("work-assistant", "tasks-2026-11-27.md")])
        run(["--freeze-all", "--today", "2026-11-27", "--registry-dir", reg])
        self.assertEqual(len(slurp(os.path.join(reg, "manifest.jsonl")).splitlines()), 2)


class Today(Base):
    def test_default_today_uses_local_tz_not_utc(self):
        # пояс берётся из системы бокса; в тесте подставлен явно, чтобы не зависеть от машины
        from unittest import mock
        now = dt.datetime(2026, 11, 27, 23, 30, tzinfo=dt.timezone.utc)
        self.assertEqual(now.date(), dt.date(2026, 11, 27))
        with mock.patch.object(rc, "TZ", dt.timezone(dt.timedelta(hours=2))):
            self.assertEqual(rc.today_nicosia(now), dt.date(2026, 11, 28))
        with mock.patch.object(rc, "TZ", dt.timezone(dt.timedelta(hours=-5))):
            self.assertEqual(rc.today_nicosia(dt.datetime(2026, 7, 2, 3, 30, tzinfo=dt.timezone.utc)), dt.date(2026, 7, 1))

    def test_main_uses_nicosia_default_and_today_override(self):
        p = self.write("work-assistant", "tasks-2026-11-27.md", snap("WORK", [row("WORK", 1, "открыта", due="2026-11-28")]))
        orig = rc.today_nicosia
        try:
            rc.today_nicosia = lambda now=None: dt.date(2026, 11, 29)
            code, out = run([p, "--registry-dir", self.tmp, "--no-record"])
            self.assertIn("сегодня 2026-11-29", out)
            self.assertIn("СРОК ПРОШЁЛ", out)
            code, out = run([p, "--registry-dir", self.tmp, "--no-record", "--today", "2026-11-27"])
            self.assertIn("сегодня 2026-11-27", out)
            self.assertEqual(code, 0, out)
        finally:
            rc.today_nicosia = orig


class FrozenGuard(Base):
    def test_frozen_copy_not_refrozen(self):
        p = self.write("personal-assistant", "tasks-2026-11-27.md", "x\n")
        rec = rc.record(p, self.tmp)
        self.assertIsNotNone(rec)
        fp = rc.frozen_path(self.tmp, "personal-assistant", "tasks-2026-11-27.md")
        self.assertIsNone(rc.record(fp, self.tmp))
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "frozen")))
        with open(os.path.join(self.tmp, "manifest.jsonl"), encoding="utf-8") as f:
            self.assertNotIn('"agent": "frozen"', f.read())


class Cli(Base):
    def test_bad_usage_exit_2(self):
        self.assertEqual(run([])[0], 2)
        self.assertEqual(run(["--bogus"])[0], 2)
        self.assertEqual(run([os.path.join(self.tmp, "net.md")])[0], 2)


class Progress(Base):
    """Механизм продвижения (SYSTEM.md §15): НЕТ NEXT, ПРОСРОЧЕН NEXT, ПРОСРОЧЕНА >3 ДНЕЙ."""
    D = dt.date(2026, 12, 12)  # дата снимка: проверки действуют с PROGRESS_FROM

    def prow(self, n, status, due="без срока", receipt=GOOD, upd="2026-12-12", what="Задача"):
        return "| STAF-T%03d | владелец → X | %s | %s | %s | %s | src | %s |\n" % (n, what, due, status, receipt, upd)

    def prog(self, rows, snap_date=None, **kw):
        t = snap("STAF", rows)
        return rc.check(None, rc.load_text(t), self.D, snap_date or self.D, **kw)

    def only(self, out, cat):
        return [x for x in out if x.startswith(cat)]

    def test_waiting_without_next_flagged(self):
        out = self.prog([self.prow(1, "ждёт", due="2026-12-20")])
        self.assertEqual(cats(out), ["НЕТ NEXT"], out)
        self.assertIn("STAF-T001", out[0])

    def test_waiting_with_next_iso_or_dotted_ok(self):
        self.assertEqual(self.prog([self.prow(1, "ждёт", receipt=GOOD + "; Next: 2026-12-14, пинг клинике; попытка 1/2")]), [])
        self.assertEqual(self.prog([self.prow(1, "ждёт", receipt=GOOD + "; Next: 14.12.2026, пинг; попытка 2/2")]), [])
        self.assertEqual(self.prog([self.prow(1, "ждёт", receipt=GOOD + "; next: 12.12.2026, сегодня")]), [])  # сегодня — ещё не прошло

    def test_next_without_date_or_bad_date_is_missing(self):
        for bad in ("Next: позже", "Next: 14.12", "Next: 2026-13-45", "Next 2026-12-14"):
            out = self.prog([self.prow(1, "ждёт", receipt=GOOD + "; " + bad)])
            self.assertEqual(cats(out), ["НЕТ NEXT"], (bad, out))

    def test_next_found_in_any_cell(self):
        r = "| STAF-T001 | владелец → X | Задача Next: 2026-12-15, шаг | 2026-12-20 | ждёт | %s | src | 2026-12-12 |\n" % GOOD
        self.assertEqual(self.prog([r]), [])

    def test_overdue_status_without_next_flagged_always(self):
        out = self.prog([self.prow(1, "просрочена", due="2026-12-11")])
        self.assertEqual(cats(out), ["НЕТ NEXT"], out)

    def test_open_without_due_needs_next_only_after_7_days(self):
        self.assertEqual(self.prog([self.prow(1, "открыта", upd="2026-12-05")]), [])  # ровно 7 дней: ещё можно
        out = self.prog([self.prow(1, "открыта", upd="2026-12-04")])  # 8 дней
        self.assertEqual(cats(out), ["НЕТ NEXT"], out)
        out = self.prog([self.prow(1, "открыта", due="—", upd="2026-11-01")])
        self.assertEqual(cats(out), ["НЕТ NEXT"], out)
        out = self.prog([self.prow(1, "открыта", due="", upd="2026-11-01")])
        self.assertEqual(cats(out), ["НЕТ NEXT"], out)

    def test_open_with_due_date_or_next_not_flagged(self):
        self.assertEqual(self.prog([self.prow(1, "открыта", due="2026-12-30", upd="2026-11-01")]), [])
        self.assertEqual(self.prog([self.prow(1, "открыта", upd="2026-11-01", receipt=GOOD + " Next: 2026-12-13, шаг")]), [])

    def test_open_without_due_unparsable_update_flagged(self):
        out = self.prog([self.prow(1, "открыта", upd="трекинг T-15")])
        self.assertEqual(cats(out), ["НЕТ NEXT"], out)

    def test_closed_and_cancelled_ignored(self):
        rows = [self.prow(1, "закрыта", upd="2026-10-01", receipt=GOOD + " Next: 2026-11-01, старое"),
                self.prow(2, "отменена", upd="2026-10-01")]
        self.assertEqual(self.prog(rows), [])

    def test_next_in_past_flagged_and_latest_next_wins(self):
        out = self.prog([self.prow(1, "ждёт", receipt=GOOD + " Next: 2026-12-11, пинг")])
        self.assertEqual(cats(out), ["ПРОСРОЧЕН NEXT"], out)
        out = self.prog([self.prow(1, "ждёт", receipt=GOOD + " Next: 2026-12-01, пинг; Next: 2026-12-15, другой канал")])
        self.assertEqual(out, [])
        out = self.prog([self.prow(1, "открыта", due="2026-12-30", receipt=GOOD + " Next: 2026-12-10, шаг")])
        self.assertEqual(cats(out), ["ПРОСРОЧЕН NEXT"], out)

    def test_overdue_more_than_3_days_flagged(self):
        nx = GOOD + " Next: 2026-12-20, новый способ; попытка 2/2"
        self.assertEqual(self.prog([self.prow(1, "просрочена", due="2026-12-09", receipt=nx)]), [])  # ровно 3 дня
        out = self.prog([self.prow(1, "просрочена", due="2026-12-08", receipt=nx)])  # 4-й день
        self.assertEqual(cats(out), ["ПРОСРОЧЕНА >3 ДНЕЙ"], out)
        self.assertIn("4 дн.", out[0])

    def test_overdue_without_due_uses_update_date(self):
        nx = GOOD + " Next: 2026-12-20, шаг"
        out = self.prog([self.prow(1, "просрочена", due="без срока", upd="2026-12-01", receipt=nx)])
        self.assertIn("ПРОСРОЧЕНА >3 ДНЕЙ", cats(out))
        out = self.prog([self.prow(1, "просрочена", due="без срока", upd="2026-12-10", receipt=nx)])
        self.assertNotIn("ПРОСРОЧЕНА >3 ДНЕЙ", cats(out))

    def test_overdue_old_date_reported_along_with_missing_next(self):
        out = self.prog([self.prow(1, "просрочена", due="2026-11-28")])
        self.assertEqual(sorted(cats(out)), ["НЕТ NEXT", "ПРОСРОЧЕНА >3 ДНЕЙ"], out)

    def test_reference_is_snapshot_date_not_today(self):
        # снимок за 12.12 проверяется «в тот же день»: срок 08.12, сегодня уже 20.12 — отсчёт всё равно от даты снимка
        rows = [self.prow(1, "просрочена", due="2026-12-09", receipt=GOOD + " Next: 2026-12-12, шаг")]
        t = snap("STAF", rows)
        out = rc.check(None, rc.load_text(t), dt.date(2026, 12, 20), self.D)
        self.assertEqual(out, [])

    def test_not_applied_before_progress_from(self):
        rows = [self.prow(1, "ждёт"), self.prow(2, "просрочена", due="2026-11-01")]
        t = snap("STAF", rows)
        old_day = dt.date(2026, 12, 11)
        self.assertEqual(rc.check(None, rc.load_text(t), old_day, old_day), [])
        out = rc.check(None, rc.load_text(t), old_day, old_day, progress_from=dt.date(2026, 12, 11))  # явная граница
        self.assertIn("НЕТ NEXT", cats(out))
        self.assertIn("ПРОСРОЧЕНА >3 ДНЕЙ", cats(out))
        self.assertEqual(rc.PROGRESS_FROM, dt.date(2026, 12, 12))

    def test_old_checks_unchanged(self):
        # прежние проверки по-прежнему на месте и независимы от новых
        t = snap("STAF", [self.prow(1, "ждёт", receipt="ок", due="2026-12-20")])
        out = rc.check(None, rc.load_text(t), self.D, self.D)
        self.assertIn("СЛАБАЯ КВИТАНЦИЯ", cats(out))
        self.assertIn("НЕТ NEXT", cats(out))

    def test_cli_progress_findings_exit_1_and_frozen_snapshot_untouched(self):
        reg = os.path.join(self.tmp, "reg")
        os.makedirs(reg)
        p = self.write("chief-of-staff", "tasks-2026-12-12.md", snap("STAF", [self.prow(1, "просрочена", due="2026-11-28")]))
        before = slurp(p)
        code, out = run([p, "--registry-dir", self.tmp, "--no-record", "--today", "2026-12-12"])
        self.assertEqual(code, 1, out)
        self.assertIn("НЕТ NEXT 1", out)
        self.assertIn("ПРОСРОЧЕНА >3 ДНЕЙ 1", out)
        self.assertEqual(slurp(p), before)  # проверка ничего не правит
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "manifest.jsonl")))
        # до границы: проверки молчат и об этом сказано
        p2 = self.write("chief-of-staff", "tasks-2026-12-11.md", snap("STAF", [self.prow(1, "просрочена", due="2026-11-28", upd="2026-12-11")]))
        code, out = run([p2, "--registry-dir", self.tmp, "--no-record", "--today", "2026-12-12"])
        self.assertNotIn("НЕТ NEXT", out.split("Расхождений:")[1])
        self.assertIn("не применяются к снимкам до 2026-12-12", out)
        code, out = run([p2, "--registry-dir", self.tmp, "--no-record", "--today", "2026-12-12", "--progress-from", "2026-12-11"])
        self.assertIn("НЕТ NEXT 1", out)

    def test_frozen_integrity_still_detected_with_new_checks(self):
        p = self.write("chief-of-staff", "tasks-2026-12-12.md", snap("STAF", [self.prow(1, "ждёт", receipt=GOOD + " Next: 2026-12-14, шаг")]))
        run([p, "--registry-dir", self.tmp, "--today", "2026-12-12"])
        self.assertTrue(os.path.exists(rc.frozen_path(self.tmp, "chief-of-staff", "tasks-2026-12-12.md")))
        with open(p, "a", encoding="utf-8") as f:
            f.write("\nправка после сдачи\n")
        code, out = run([p, "--registry-dir", self.tmp, "--no-record", "--today", "2026-12-12"])
        self.assertIn("СНИМОК ИЗМЕНЁН ПОСЛЕ СДАЧИ", out)


# ---------- красная строка без пометки (SYSTEM.md §4, t538s2836; поручение t539u) ----------
D12, D13 = dt.date(2026, 12, 12), dt.date(2026, 12, 13)
RED_OLD = snap("STAF", [row("STAF", 1, "просрочена", due="2026-11-28")])  # НЕТ NEXT + ПРОСРОЧЕНА >3 ДНЕЙ на 12.12
FIGA_OLD = snap("WORK", [row("WORK", 1, "ждёт", due="2026-12-18")])        # НЕТ NEXT на 12.12
EVID = "сделано в мире: письмо 9c0ffee1a2b3c4d5 от владельца, handoffs.log L245"


class RedWithoutMark(Base):
    TODAY = D13

    def urgent(self, old_text, new_text, marks_text=None, id_="STAF-T001"):
        d = os.path.join(self.tmp, "reg")
        os.makedirs(d, exist_ok=True)
        if marks_text is not None:
            with open(os.path.join(d, "discrepancies.md"), "w", encoding="utf-8") as f:
                f.write(marks_text)
        marks = rc.load_marks(d)
        out = rc.check(rc.load_text(old_text), rc.load_text(new_text), D13, D13, old_date=D12, marks=marks,
                       owners={"STAF": "Chief of Staff", "WORK": "Work Assistant"})
        return [x for x in out if x.startswith("СРОЧНО БЕЗ ПОМЕТКИ")]

    def test_no_mark_is_urgent(self):
        u = self.urgent(RED_OLD, RED_OLD, "# д\n")
        self.assertEqual(len(u), 1, u)
        self.assertIn("STAF-T001", u[0])
        self.assertIn("НЕТ NEXT", u[0])
        self.assertIn("ПРОСРОЧЕНА >3 ДНЕЙ", u[0])
        self.assertIn("Sysadmin", u[0])  # собственная строка Chief of Staff — проверяет Sysadmin и пишет владельцу

    def test_owner_and_berrimor_for_other_agents(self):
        u = self.urgent(FIGA_OLD, FIGA_OLD, "", )
        self.assertEqual(len(u), 1, u)
        self.assertIn("владельцу (Work Assistant) и Chief of Staff", u[0])

    def test_valid_marks_silence_the_alarm(self):
        good = {
            "сделано в мире": "2026-12-12 | Chief of Staff | STAF-T001 | НЕТ NEXT | " + EVID,
            "живо": "2026-12-12 | Chief of Staff | STAF-T001 | НЕТ NEXT | живо → Next 2026-12-15 и шаг: спросить Метатрона письмом",
            "живо через ->": "2026-12-13 | Chief of Staff | STAF-T001 | НЕТ NEXT | живо -> Next 15.12.2026, пинг владельцу",
            "вынести владельцу": "2026-12-12 | Chief of Staff | STAF-T001 | НЕТ NEXT | вынести владельцу: закрыть или дожимать (цена — 5 мин)",
            "список номеров": "2026-12-12 | Chief of Staff | STAF-T010, T001, T043 | НЕТ NEXT | вынести владельцу",
            "диапазон": "2026-12-12 | Chief of Staff | STAF-T001…T005 | НЕТ NEXT | вынести владельцу",
        }
        for name, line in good.items():
            with self.subTest(name):
                self.assertEqual(self.urgent(RED_OLD, RED_OLD, line + "\n"), [])

    def test_removing_the_mark_turns_alarm_back_on(self):
        mark = "2026-12-12 | Chief of Staff | STAF-T001 | НЕТ NEXT | вынести владельцу\n"
        self.assertEqual(self.urgent(RED_OLD, RED_OLD, mark), [])
        self.assertEqual(len(self.urgent(RED_OLD, RED_OLD, "")), 1)  # пометку убрали — краснеет

    def test_brush_offs_are_not_marks(self):
        bad = {
            "поправить завтра": "2026-12-12 | Chief of Staff | STAF-T001 | НЕТ NEXT | свои; поправить завтра",
            "исправлю в снимке": "2026-12-12 | Chief of Staff | STAF-T001 | НЕТ NEXT | своё; исправлю в снимке 13.12",
            "агенту сообщить": "2026-12-12 | Chief of Staff | STAF-T001 | НЕТ NEXT | новое; агенту сообщить 12.12 (через родителя)",
            "Next или закрыть": "2026-12-12 | Chief of Staff | STAF-T001 | НЕТ NEXT | в снимке 13.12 — Next или закрыть/отменить с квитанцией",
            "живо без даты": "2026-12-12 | Chief of Staff | STAF-T001 | НЕТ NEXT | живо → Next скоро и шаг",
            "живо без шага": "2026-12-12 | Chief of Staff | STAF-T001 | НЕТ NEXT | живо → Next 2026-12-15",
            "живо, Next в прошлом": "2026-12-12 | Chief of Staff | STAF-T001 | НЕТ NEXT | живо → Next 2026-12-01, пинг владельцу",
            "живо, шаг — отписка": "2026-12-12 | Chief of Staff | STAF-T001 | НЕТ NEXT | живо → Next 2026-12-15, поправить завтра",
            "сделано без свидетельства": "2026-12-12 | Chief of Staff | STAF-T001 | НЕТ NEXT | сделано в мире: ок",
            "не вынести": "2026-12-12 | Chief of Staff | STAF-T001 | НЕТ NEXT | не вынести владельцу",
            "чужой номер": "2026-12-12 | Chief of Staff | STAF-T002 | НЕТ NEXT | вынести владельцу",
            "чужой префикс": "2026-12-12 | Work Assistant | WORK-T001 | НЕТ NEXT | вынести владельцу",
            "без номера строки": "2026-12-12 | Chief of Staff | — | НЕТ NEXT | вынести владельцу",
            "пометка старше красного дня": "2026-12-11 | Chief of Staff | STAF-T001 | НЕТ NEXT | вынести владельцу",
        }
        for name, line in bad.items():
            with self.subTest(name):
                self.assertEqual(len(self.urgent(RED_OLD, RED_OLD, line + "\n")), 1, name)

    def test_row_fixed_in_next_snapshot_counts_as_mark(self):
        closed = snap("STAF", [row("STAF", 1, "закрыта", receipt="закрыто письмом 9c0ffee1a2b3c4d5 и handoffs.log L245", due="2026-11-28")])
        self.assertEqual(self.urgent(RED_OLD, closed, ""), [])
        weak = snap("STAF", [row("STAF", 1, "закрыта", receipt="ок", due="2026-11-28")])
        self.assertEqual(len(self.urgent(RED_OLD, weak, "")), 1)  # закрыто «ок» — это не свидетельство
        nxt = snap("WORK", [row("WORK", 1, "ждёт", due="2026-12-18", receipt=GOOD + "; Next: 2026-12-15, напомнить подрядчику; попытка 1/2")])
        self.assertEqual(self.urgent(FIGA_OLD, nxt, ""), [])
        stale = snap("WORK", [row("WORK", 1, "ждёт", due="2026-12-18", receipt=GOOD + "; Next: 2026-12-10, напомнить подрядчику")])
        self.assertEqual(len(self.urgent(FIGA_OLD, stale, "")), 1)  # Next в прошлом: строка всё ещё красная
        marked = snap("STAF", [row("STAF", 1, "просрочена", due="2026-11-28", receipt=GOOD + "; вынести владельцу")])
        self.assertEqual(self.urgent(RED_OLD, marked, ""), [])

    def test_row_missing_next_day_is_not_a_mark(self):
        gone = snap("STAF", [row("STAF", 2)], nxt=3)
        self.assertEqual(len(self.urgent(RED_OLD, gone, "")), 1)

    def test_not_red_yesterday_no_alarm_and_same_day_red_is_not_urgent(self):
        ok = snap("WORK", [row("WORK", 1, "закрыта")])
        self.assertEqual(self.urgent(ok, FIGA_OLD, ""), [])  # красной она стала только сегодня: срок пометки — до следующей сверки

    def test_needs_yesterday_snapshot_and_progress_date(self):
        new = rc.load_text(RED_OLD)
        self.assertEqual([x for x in rc.check(None, new, D13, D13, old_date=None, marks={}) if x.startswith("СРОЧНО")], [])
        self.assertEqual([x for x in rc.check(new, new, D13, D13, old_date=D12, marks={}, progress_from=dt.date(2026, 12, 20))
                          if x.startswith("СРОЧНО")], [])
        self.assertEqual([x for x in rc.check(new, new, D13, D13, old_date=dt.date(2026, 12, 11), marks={})
                          if x.startswith("СРОЧНО")], [])  # вчерашний снимок до PROGRESS_FROM

    def test_expand_ids(self):
        self.assertEqual(rc.expand_ids("STAF-T010, T043, T044"), {"STAF-T010", "STAF-T043", "STAF-T044"})
        self.assertEqual(rc.expand_ids("PERS-T116…T118"), {"PERS-T116", "PERS-T117", "PERS-T118"})
        self.assertEqual(rc.expand_ids("WORK-T010, META-T001"), {"WORK-T010", "META-T001"})
        self.assertEqual(rc.expand_ids("снимок"), set())

    def test_end_to_end_main_goes_red_without_mark_and_green_with_it(self):
        reg = os.path.join(self.tmp, "reg")
        self.write("reg/chief-of-staff", "tasks-2026-12-12.md", RED_OLD)
        self.write("reg/chief-of-staff", "tasks-2026-12-13.md", RED_OLD)
        args = [os.path.join(reg, "chief-of-staff", "tasks-2026-12-12.md"), os.path.join(reg, "chief-of-staff", "tasks-2026-12-13.md"),
                "--today", "2026-12-13", "--no-record", "--registry-dir", reg]
        disc = os.path.join(reg, "discrepancies.md")
        with open(disc, "w", encoding="utf-8") as f:
            f.write("2026-12-12 | Chief of Staff | STAF-T001 | НЕТ NEXT | вынести владельцу\n")
        code, out = run(args)
        self.assertNotIn("СРОЧНО БЕЗ ПОМЕТКИ", out)
        with open(disc, "w", encoding="utf-8") as f:  # пометку убрали
            f.write("2026-12-12 | Chief of Staff | STAF-T001 | НЕТ NEXT | поправить завтра\n")
        code, out = run(args)
        self.assertEqual(code, 1)
        self.assertIn("СРОЧНО БЕЗ ПОМЕТКИ: STAF-T001", out)
        self.assertIn("СРОЧНО БЕЗ ПОМЕТКИ 1", out)  # категория в сводке
        os.remove(disc)  # файла пометок нет совсем — тоже тревога, не тихий OK
        code, out = run(args)
        self.assertEqual(code, 1)
        self.assertIn("СРОЧНО БЕЗ ПОМЕТКИ: STAF-T001", out)


class Draft(Base):
    """Заготовка снимка (seed_snapshot.py): маркер «ЗАГОТОВКА, НЕ ОБНОВЛЕНА» в первых строках."""
    MARK = "> ЗАГОТОВКА, НЕ ОБНОВЛЕНА: скопировано из tasks-2026-11-26.md seed_snapshot.py 2026-11-27 07:55 EET\n\n"

    def test_detect_only_marker_line_near_top(self):
        self.assertTrue(rc.is_draft_text(self.MARK + snap("WORK", [row("WORK", 1)])))
        self.assertFalse(rc.is_draft_text(snap("WORK", [row("WORK", 1)])))
        deep = snap("WORK", [row("WORK", 1)]) + "\n" * 20 + "ЗАГОТОВКА, НЕ ОБНОВЛЕНА\n"
        self.assertFalse(rc.is_draft_text(deep))
        self.assertFalse(rc.is_draft_text("# Реестр\nсм. маркер «ЗАГОТОВКА, НЕ ОБНОВЛЕНА» в правилах\n"))

    def test_draft_is_not_frozen_but_real_snapshot_is(self):
        text = snap("WORK", [row("WORK", 1)])
        p = self.write("work-assistant", "tasks-2026-11-27.md", self.MARK + text)
        self.assertIsNone(rc.record(p, self.tmp))
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "manifest.jsonl")))
        self.write("work-assistant", "tasks-2026-11-27.md", text)  # агент заменил заготовку
        self.assertIsNotNone(rc.record(p, self.tmp))
        self.assertEqual(rc.frozen_state(p, self.tmp)[0], "цел")  # замена не «изменение после сдачи»

    def test_freeze_all_skips_drafts(self):
        self.write("work-assistant", "tasks-2026-11-27.md", self.MARK + snap("WORK", [row("WORK", 1)]))
        code, out = run(["--freeze-all", "--today", "2026-11-27", "--registry-dir", self.tmp])
        self.assertIn("Заморожено снимков: 0", out)

    def test_output_marks_draft_and_checks_still_run(self):
        bad = snap("WORK", [row("WORK", 1, receipt="")])  # пустая квитанция: проверка по-прежнему срабатывает
        p = self.write("work-assistant", "tasks-2026-11-27.md", self.MARK + bad)
        code, out = run([p, "--today", "2026-11-27", "--registry-dir", self.tmp])
        self.assertIn("ЗАГОТОВКА: сегодняшний снимок", out)
        self.assertIn("не полноценный снимок", out)
        self.assertEqual(code, 1, out)
        self.assertIn("НЕТ КВИТАНЦИИ", out)
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "manifest.jsonl")))

    def test_real_snapshot_has_no_draft_line(self):
        p = self.write("work-assistant", "tasks-2026-11-27.md", snap("WORK", [row("WORK", 1)]))
        code, out = run([p, "--today", "2026-11-27", "--registry-dir", self.tmp, "--no-record"])
        self.assertNotIn("ЗАГОТОВКА", out)


if __name__ == "__main__":
    unittest.main(verbosity=2)


class InstallProbeTest(unittest.TestCase):
    """Проба из INSTALL_FOR_BOT.md, шаг 4, ровно как написана. Краснеет, если инструкция и сторож разошлись
    (так было в v1.0-rc1: даты пробы раньше PROGRESS_FROM, сторож молчал)."""

    INSTALL = os.path.join(os.path.dirname(__file__), "..", "..", "..", "INSTALL_FOR_BOT.md")

    def test_probe_as_written_catches_no_next(self):
        import re, shlex
        if not os.path.exists(self.INSTALL):
            self.skipTest("INSTALL_FOR_BOT.md рядом нет: тест живёт только в пакете")
        s = open(self.INSTALL, encoding="utf-8").read()
        step = s[s.index("## Шаг 4."):s.index("## Шаг 5.")]
        names = re.findall(r"`(tasks-\d{4}-\d{2}-\d{2}\.md)`", step)
        blk = re.search(r"```\n(.*?)\s*```", step, re.S).group(1)
        blk = "\n".join(l[3:] if l.startswith("   ") else l for l in blk.splitlines()) + "\n"
        upd = re.search(r"«Обновлено» стоит `(\d{4}-\d{2}-\d{2})`", step).group(1)
        with tempfile.TemporaryDirectory() as d:
            first = os.path.join(d, names[0])
            open(first, "w", encoding="utf-8").write(blk)
            old_upd = re.findall(r"\| (\d{4}-\d{2}-\d{2}) \|\n", blk)[-1]
            open(os.path.join(d, names[1]), "w", encoding="utf-8").write(blk.replace("| %s |\n" % old_upd, "| %s |\n" % upd))
            cmd = re.search(r"Запусти: `python3 \S+ (.+?)`", step).group(1)
            argv = shlex.split(cmd.replace("<ДОМ>/.team-package/probe/", d + "/"))
            code, out = run(argv + ["--registry-dir", d])
        self.assertTrue(any(l.lstrip(" -").startswith("НЕТ NEXT: STAF-T001") for l in out.splitlines()), out)
