"""Defter, fiş, plan, analiz ve yedek uç noktaları."""

import io
import json
import threading
import uuid
from datetime import timedelta

import pytest
from openpyxl import Workbook
from sqlalchemy import select

from parapusula.demo.generator import generate_demo_data
from parapusula.storage.serialization import serialize_app_data
from server.database import snapshots
from server.errors import ConflictError
from server.ledger import Ledger
from tests.server_support import TODAY, Phone, make_app


@pytest.fixture
def app(tmp_path):
    return make_app(tmp_path)


@pytest.fixture
def phone(app):
    phone = Phone(app)
    phone.sign_up()
    return phone


@pytest.fixture
def sample(app):
    phone = Phone(app)
    phone.sign_up("ayse", with_sample=True)
    return phone


# ----------------------------------------------------------------------
# İşlemler
# ----------------------------------------------------------------------
def test_new_account_overview_is_empty_but_complete(phone):
    data = phone.get("/api/overview").json()
    assert data["today"] == TODAY.isoformat()
    assert not data["has_transactions"]
    assert data["pace"]["deviation"] is None
    assert data["budgets"] == data["recent"] == data["insights"] == []


def test_add_update_delete_and_restore(phone):
    item = phone.add(11840, description="Migros")["item"]
    assert item["source"] == "manual"
    changed = {key: item[key] for key in ("kind", "date", "category_id", "payment_method")}
    changed |= {"amount": 12000, "description": "Migros Kampüs"}
    updated = phone.put(f"/api/transactions/{item['id']}", json=changed).json()["item"]
    assert (updated["amount"], updated["description"]) == (12000, "Migros Kampüs")
    deleted = phone.delete(f"/api/transactions/{item['id']}").json()["deleted"]
    assert phone.get("/api/transactions").json()["items"] == []
    phone.post("/api/transactions/restore", json=deleted)
    restored = phone.post("/api/transactions/restore", json=deleted).json()["item"]
    assert restored == updated
    assert len(phone.get("/api/transactions").json()["items"]) == 1


def test_the_same_request_sent_twice_adds_one_record(phone):
    same = str(uuid.uuid4())
    phone.add(5000, id=same)
    phone.add(5000, id=same)
    assert len(phone.get("/api/transactions").json()["items"]) == 1


@pytest.mark.parametrize(
    "changes",
    [
        {"amount": 0},
        {"amount": 12.5},
        {"amount": 10**12},
        {"category_id": "yok"},
        {"category_id": "maas"},
        {"date": (TODAY + timedelta(days=3)).isoformat()},
        {"source": "import"},
        {"id": "1"},
        {"fazladan": 1},
    ],
)
def test_invalid_records_are_refused(phone, changes):
    body = {
        "id": str(uuid.uuid4()),
        "kind": "expense",
        "amount": 100,
        "date": TODAY.isoformat(),
        "category_id": "market",
        **changes,
    }
    assert phone.post("/api/transactions", json=body).status_code in {400, 404, 422}
    assert phone.get("/api/transactions").json()["items"] == []


def test_search_covers_all_months_and_category_names(sample):
    by_category = sample.get("/api/transactions/search", params={"q": "MARKET"}).json()
    assert by_category["count"] > 10
    assert by_category["expense"] > 0
    assert len({item["date"][:7] for item in by_category["items"]}) > 1


def test_two_devices_writing_at_once_lose_nothing(app, phone):
    engine = app.state.connect().engine
    user_id = phone.get("/api/session").json()["id"]
    errors = []

    def work():
        try:
            for _ in range(5):
                phone_ledger = Ledger(engine, user_id)
                phone_ledger.run(lambda s: s.transactions.add(**record(s)))
        except ConflictError as exc:
            errors.append(exc)

    def record(services):
        from parapusula.enums import TransactionKind

        return {
            "kind": TransactionKind.EXPENSE,
            "amount": 100,
            "day": services.today(),
            "category_id": "market",
        }

    threads = [threading.Thread(target=work) for _ in range(3)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    saved = len(phone.get("/api/transactions").json()["items"])
    assert saved == 15 - len(errors)


def test_failed_action_saves_nothing(app, phone):
    engine = app.state.connect().engine
    user_id = phone.get("/api/session").json()["id"]

    def half_done(services):
        services.rules.add("yarım", "market")
        raise RuntimeError("elektrik kesildi")

    with pytest.raises(RuntimeError):
        Ledger(engine, user_id).run(half_done)
    keywords = Ledger(engine, user_id).run(lambda s: [r.keyword for r in s.rules.list_rules()])
    assert "yarım" not in keywords


def test_previous_state_is_kept_once_a_day(app, phone):
    phone.add()
    phone.add()
    with app.state.connect().engine.connect() as connection:
        rows = connection.execute(select(snapshots)).all()
    assert len(rows) == 1
    assert json.loads(rows[0].body)["transactions"] == []


# ----------------------------------------------------------------------
# Limit uyarısı ve bildirim listesi
# ----------------------------------------------------------------------
def test_crossing_a_limit_warns_once(phone):
    phone.put("/api/plan/limits", json={"limits": {"market": 10000}})
    assert phone.add(5000)["notices"] == []
    near = phone.add(3500)["notices"]
    assert near[0]["title"] == "Market limitinin %85 kadarı bitti"
    assert phone.add(100)["notices"] == []
    assert phone.add(5000)["notices"][0]["title"] == "Market limiti aşıldı"
    listed = phone.get("/api/notices").json()["items"]
    assert [item["title"] for item in listed] == [
        "Market limiti aşıldı",
        "Market limitinin %85 kadarı bitti",
    ]
    assert phone.get("/api/overview").json()["unread"] == 2
    phone.post("/api/notices/read")
    assert phone.get("/api/session").json()["unread"] == 0


def test_muted_kind_stays_silent(phone):
    phone.put("/api/notices/kinds", json={"kinds": ["payment"]})
    phone.put("/api/plan/limits", json={"limits": {"market": 1000}})
    assert phone.add(5000)["notices"] == []
    enabled = [k["id"] for k in phone.get("/api/session").json()["kinds"] if k["enabled"]]
    assert enabled == ["payment"]


# ----------------------------------------------------------------------
# Fiş
# ----------------------------------------------------------------------
def receipt_lines(total="*118,40"):
    rows = [
        ("GÜNEŞ KASAP LTD. ŞTİ.", ""),
        (f"TARİH: {TODAY.strftime('%d.%m.%Y')}", "SAAT: 12:30"),
        ("KIYMA", total),
        ("TOPLAM", total),
        ("NAKİT", total),
    ]
    lines = []
    for index, cells in enumerate(rows):
        for column, text in enumerate(cells):
            if text:
                width = 16 * len(text)
                cx = 100 + width / 2 if column == 0 else 900 - width / 2
                lines.append(
                    {"text": text, "cx": cx, "cy": 100 + 44 * index, "width": width, "height": 30}
                )
    return lines


def test_receipt_is_read_but_not_saved(phone):
    reading = phone.post("/api/receipts/read", json={"lines": receipt_lines()}).json()
    assert reading["total"] == 11840
    assert reading["is_total_certain"]
    assert reading["merchant"] == "Güneş Kasap"
    assert reading["category_id"] == "market"
    assert reading["payment_method"] == "cash"
    assert reading["similar"] is None
    assert reading["total_boxes"] == [5, 6]
    assert phone.get("/api/transactions").json()["items"] == []


def test_receipt_already_recorded_is_pointed_out(phone):
    item = phone.add(11840)["item"]
    reading = phone.post("/api/receipts/read", json={"lines": receipt_lines()}).json()
    assert reading["similar"]["id"] == item["id"]
    params = {"amount": 11841, "date": TODAY.isoformat()}
    assert phone.get("/api/receipts/similar", params=params).json() == {"similar": None}


def test_corrected_shop_category_is_remembered(phone):
    phone.add(11840, source="receipt", category_id="yemek_kafe", remember_shop="Güneş Kasap")
    reading = phone.post("/api/receipts/read", json={"lines": receipt_lines("*50,00")}).json()
    assert reading["category_id"] == "yemek_kafe"


def test_unreadable_photo(phone):
    reading = phone.post("/api/receipts/read", json={"lines": []}).json()
    assert reading["total"] is None
    assert reading["category_id"] == "diger"


# ----------------------------------------------------------------------
# Plan
# ----------------------------------------------------------------------
def test_limits_and_suggestion(sample):
    suggestion = sample.get("/api/plan/suggestion", params={"cut": 10}).json()["limits"]
    assert suggestion["market"] > 0
    plan = sample.put("/api/plan/limits", json={"limits": suggestion}).json()
    assert plan["limits"] == suggestion
    assert plan["inherited_from"] is None


def test_recurring_rule_life(phone):
    body = {
        "name": "Spotify",
        "kind": "expense",
        "amount": 5999,
        "category_id": "abonelikler",
        "frequency": "monthly",
        "day": TODAY.day,
        "start_date": TODAY.isoformat(),
    }
    rule = phone.post("/api/recurring", json=body).json()["recurring"][0]
    assert rule["next_date"] > TODAY.isoformat()
    assert phone.get("/api/transactions").json()["items"][0]["description"] == "Spotify"
    paused = phone.put(f"/api/recurring/{rule['id']}", json={**body, "active": False}).json()
    assert paused["recurring"][0]["next_date"] is None
    assert phone.delete(f"/api/recurring/{rule['id']}").json()["recurring"] == []


def test_goal_life(phone):
    target = (TODAY + timedelta(days=200)).isoformat()
    body = {"name": "Tatil", "target_amount": 600000, "target_date": target}
    goal = phone.post("/api/goals", json=body).json()["goals"][0]
    paid = {"amount": 100000, "date": TODAY.isoformat()}
    plan = phone.post(f"/api/goals/{goal['id']}/contributions", json=paid).json()
    assert plan["goals"][0]["saved"] == 100000
    plan = phone.delete(f"/api/goals/{goal['id']}/contributions/0").json()
    assert plan["goals"][0]["saved"] == 0
    changed = phone.put(f"/api/goals/{goal['id']}", json={**body, "name": "Kapadokya"}).json()
    assert changed["goals"][0]["name"] == "Kapadokya"
    assert phone.delete(f"/api/goals/{goal['id']}").json()["goals"] == []


def test_category_life(phone):
    created = phone.post("/api/categories", json={"name": "Evcil hayvan", "color": "#3D5CC4"})
    category_id = created.json()["id"]
    change = {"name": "Kedi", "color": "#3D5CC4", "archived": True}
    items = phone.put(f"/api/categories/{category_id}", json=change).json()["items"]
    assert next(item for item in items if item["id"] == category_id)["archived"]
    assert phone.delete(f"/api/categories/{category_id}").status_code == 200


# ----------------------------------------------------------------------
# Analiz ve öneriler
# ----------------------------------------------------------------------
def test_analysis_adds_up(sample):
    data = sample.get("/api/analysis").json()
    assert sum(item["amount"] for item in data["categories"]) == data["summary"]["expense"]
    assert len(data["series"]) == 6
    assert data["series"][-1]["expense"] == data["summary"]["expense"]
    assert len(data["weekdays"]) == 7
    older = sample.get("/api/analysis", params={"month": data["months"][2]}).json()
    assert not older["is_current"]
    assert sample.get("/api/analysis", params={"month": "2026-13"}).status_code == 400
    assert sample.get("/api/analysis", params={"month": "0001-01"}).status_code == 400


def test_empty_account_can_open_every_screen(phone):
    for path in ("overview", "transactions", "plan", "analysis", "insights", "notices", "report"):
        assert phone.get(f"/api/{path}").status_code == 200, path


def test_insights_and_report(sample):
    assert sample.get("/api/insights").json()["items"]
    report = sample.get("/api/report")
    assert report.headers["content-type"] == "application/pdf"
    assert report.content.startswith(b"%PDF")


# ----------------------------------------------------------------------
# Yedek ve ekstre
# ----------------------------------------------------------------------
def test_backup_moves_between_desktop_and_phone(phone, sample):
    backup = sample.get("/api/backup")
    assert "attachment" in backup.headers["content-disposition"]
    loaded = phone.put("/api/backup", content=backup.content).json()
    assert loaded["transactions"] == len(json.loads(backup.content)["transactions"])
    assert phone.get("/api/analysis").json() == sample.get("/api/analysis").json()


def test_desktop_backup_file_is_accepted(phone):
    text = serialize_app_data(generate_demo_data())
    assert phone.put("/api/backup", content=text.encode()).status_code == 200


@pytest.mark.parametrize("content", [b"", b"merhaba", b"[]", b"{}", b'{"schema_version": 99}'])
def test_broken_backup_changes_nothing(phone, content):
    phone.add()
    assert phone.put("/api/backup", content=content).status_code == 400
    assert len(phone.get("/api/transactions").json()["items"]) == 1


def test_csv_download(sample):
    response = sample.get("/api/transactions.csv")
    assert response.headers["content-type"].startswith("text/csv")
    assert response.content.count(b"\n") > 50


def statement(*rows):
    lines = "\n".join(f"{day.strftime('%d.%m.%Y')};{text};{amount}" for day, text, amount in rows)
    return f"Tarih;Açıklama;Tutar\n{lines}\n".encode()


def test_statement_does_not_double_a_receipt(phone):
    day = TODAY - timedelta(days=2)
    phone.add(11840, source="receipt", date=day.isoformat(), description="Güneş Kasap")
    raw = statement((TODAY, "GUNES KASAP", "-118,40"), (TODAY, "IETT", "-17,70"))
    rows = phone.post(
        "/api/statements/preview", content=raw, headers={"X-File-Name": "ekstre.csv"}
    ).json()["rows"]
    assert [(row["matched_name"], row["selected"]) for row in rows] == [
        ("Güneş Kasap", False),
        (None, True),
    ]
    unsent = {"is_duplicate", "error", "matched_name"}
    body = {"rows": [{k: v for k, v in row.items() if k not in unsent} for row in rows]}
    assert phone.post("/api/statements", json=body).json() == {
        "added": 1,
        "duplicates": 0,
        "matched": 1,
    }
    again = phone.post("/api/statements/preview", content=raw).json()["rows"]
    assert all(row["is_duplicate"] for row in again)


def test_unknown_statement_is_explained(phone):
    response = phone.post("/api/statements/preview", content=b"a;b\n1;2\n")
    assert response.status_code == 400
    assert phone.post("/api/statements/preview", content=b"").status_code == 400


def test_oversized_statements_are_refused(phone, monkeypatch):
    many = b"Tarih;Tutar" + b";x" * 300 + b"\n1;2\n"
    assert "çok büyük" in phone.post("/api/statements/preview", content=many).json()["error"]
    monkeypatch.setattr("parapusula.services.statement_reader.MAX_UNPACKED_BYTES", 100)
    book = Workbook()
    book.active.append(["Tarih", "Açıklama", "Tutar"])
    file = io.BytesIO()
    book.save(file)
    response = phone.post(
        "/api/statements/preview", content=file.getvalue(), headers={"X-File-Name": "a.xlsx"}
    )
    assert response.status_code == 400
    assert "çok büyük" in response.json()["error"]


def test_category_is_guessed_from_a_typed_description(phone):
    def guess(text):
        return phone.get("/api/categories/guess", params={"q": text}).json()["category_id"]

    assert guess("kahve") == "yemek_kafe"
    assert guess("Migros") == "market"
    assert guess("asdfgh") is None


def test_suggestion_is_offered_only_with_enough_history(phone, sample):
    assert phone.get("/api/plan").json()["can_suggest"] is False
    assert sample.get("/api/plan").json()["can_suggest"] is True
