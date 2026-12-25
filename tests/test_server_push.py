"""Bildirim gönderimi: sahte bir taşıyıcı mesajı alır ve telefonun anahtarıyla çözer."""

import base64
import json
import threading
from datetime import datetime, time, timedelta
from http.server import BaseHTTPRequestHandler, HTTPServer

import http_ece
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient
from py_vapid import Vapid02
from sqlalchemy import select, update

from parapusula.services.notices import NoticeKind
from parapusula.services.pace import SpendingPace
from parapusula.utils import clock
from server.database import devices, users
from server.jobs import DailyLoop, run_daily_check
from server.main import create_app
from server.schemas import DeviceBody
from server.settings import Settings
from tests.server_support import TODAY, Phone, make_app


def set_hour(monkeypatch, hour, minute=0):
    monkeypatch.setattr(clock, "now", lambda: datetime.combine(TODAY, time(hour, minute)))


@pytest.fixture(autouse=True)
def morning(monkeypatch):
    """Testler gece de çalışsa saat bildirim göndermeye uygundur."""
    set_hour(monkeypatch, 10)


def encode(raw):
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


class Carrier:
    """Apple/Google yerine geçen yerel sunucu."""

    def __init__(self):
        self.received = []
        self.status = 201
        self.key = ec.generate_private_key(ec.SECP256R1())
        self.secret = b"0123456789abcdef"
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                body = self.rfile.read(int(self.headers["Content-Length"]))
                headers = {name.lower(): value for name, value in self.headers.items()}
                outer.received.append((headers, body))
                self.send_response(outer.status)
                self.end_headers()

            def log_message(self, *args):
                pass

        self.server = HTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def subscription(self, name="telefon"):
        raw = self.key.public_key().public_bytes(
            serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint
        )
        return DeviceBody.model_construct(
            endpoint=f"http://127.0.0.1:{self.server.server_port}/{name}",
            keys=type("Keys", (), {"p256dh": encode(raw), "auth": encode(self.secret)}),
            label="iPhone",
        )

    def messages(self):
        return [
            json.loads(http_ece.decrypt(body, private_key=self.key, auth_secret=self.secret))
            for _, body in self.received
        ]


@pytest.fixture
def carrier():
    carrier = Carrier()
    yield carrier
    carrier.server.shutdown()


@pytest.fixture
def app(tmp_path):
    return make_app(tmp_path)


@pytest.fixture
def phone(app, carrier):
    phone = Phone(app)
    phone.sign_up()
    services = app.state.connect()
    user = services.accounts.login("halil", "mavi-defter-42", "test")
    services.push.add_device(user, carrier.subscription(), "https://parapusula.test")
    return phone


def test_limit_alert_reaches_the_phone_encrypted(app, phone, carrier):
    phone.put("/api/plan/limits", json={"limits": {"market": 10000}})
    phone.add(12000)
    assert len(carrier.received) == 1
    headers, body = carrier.received[0]
    assert b"Market" not in body
    message = carrier.messages()[0]
    assert message["web_push"] == 8030
    notification = message["notification"]
    assert notification["title"] == "Market limiti aşıldı"
    assert notification["navigate"] == "https://parapusula.test/#/plan/limitler"
    assert notification["app_badge"] == "1"
    assert headers["content-encoding"] == "aes128gcm"
    assert int(headers["ttl"]) == 86400
    # İmzadaki açık anahtar, telefona verilen anahtarla aynı olmalı.
    token, key = headers["authorization"].removeprefix("vapid ").split(",")
    assert key.strip() == f"k={phone.get('/api/session').json()['push_key']}"
    claims = token.removeprefix("t=").split(".")[1]
    decoded = json.loads(base64.urlsafe_b64decode(claims + "=="))
    assert decoded["sub"] == "https://parapusula.test"
    assert Vapid02.verify(headers["authorization"])


def test_same_alert_is_not_sent_twice(phone, carrier):
    phone.put("/api/plan/limits", json={"limits": {"market": 10000}})
    item = phone.add(12000)["item"]
    phone.delete(f"/api/transactions/{item['id']}")
    phone.add(12000)
    assert len(carrier.received) == 1


def test_phone_that_removed_the_app_is_forgotten(app, phone, carrier):
    carrier.status = 410
    assert phone.post("/api/devices/test").json() == {"sent": 0}
    with app.state.connect().engine.connect() as connection:
        assert connection.execute(select(devices)).all() == []


def test_temporary_carrier_error_keeps_the_phone(app, phone, carrier):
    carrier.status = 500
    assert phone.post("/api/devices/test").json() == {"sent": 0}
    carrier.status = 201
    assert phone.post("/api/devices/test").json() == {"sent": 1}


def test_unreachable_carrier_does_not_break_the_record(phone, carrier):
    carrier.server.shutdown()
    carrier.server.server_close()
    phone.put("/api/plan/limits", json={"limits": {"market": 10000}})
    assert phone.add(12000)["notices"][0]["title"] == "Market limiti aşıldı"


def test_registering_and_removing_a_device(app, phone):
    keys = Carrier().subscription().keys
    body = {
        "endpoint": "https://web.push.apple.com/abc",
        "keys": {"p256dh": keys.p256dh, "auth": keys.auth},
    }
    assert phone.post("/api/devices", json=body).status_code == 201
    assert phone.post("/api/devices", json=body).status_code == 201
    with app.state.connect().engine.connect() as connection:
        assert len(connection.execute(select(devices)).all()) == 2
    phone.post("/api/devices/remove", json={"endpoint": body["endpoint"]})
    with app.state.connect().engine.connect() as connection:
        assert len(connection.execute(select(devices)).all()) == 1
    wrong = {**body, "endpoint": "https://10.0.0.5/ic-ag"}
    assert phone.post("/api/devices", json=wrong).status_code == 400
    broken = {**body, "keys": {"p256dh": "B" * 87, "auth": "A" * 22}}
    assert phone.post("/api/devices", json=broken).status_code == 400


# ----------------------------------------------------------------------
# Günlük denetim
# ----------------------------------------------------------------------
def test_daily_check_runs_once_per_account(app, phone, carrier):
    tomorrow = TODAY + timedelta(days=1)
    phone.post(
        "/api/recurring",
        json={
            "name": "Yurt",
            "kind": "expense",
            "amount": 350000,
            "category_id": "kira_yurt",
            "frequency": "monthly",
            "day": tomorrow.day,
            "start_date": tomorrow.isoformat(),
        },
    )
    assert phone.get("/api/cron").json() == {"checked": 1}
    assert carrier.messages()[0]["notification"]["title"] == "Yarın ödeme var: Yurt"
    assert phone.get("/api/cron").json() == {"checked": 0}
    assert len(carrier.received) == 1


def test_one_broken_ledger_does_not_stop_the_others(app, phone):
    from server.database import ledgers

    Phone(app).sign_up("ayse")
    services = app.state.connect()
    user_id = phone.get("/api/session").json()["id"]
    with services.engine.begin() as connection:
        connection.execute(update(ledgers).where(ledgers.c.user_id == user_id).values(body="{"))
    assert run_daily_check(services) == 2


def test_daily_check_stops_when_time_is_up(app, phone):
    services = app.state.connect()
    assert run_daily_check(services, budget=-1) == 0
    with services.engine.connect() as connection:
        assert connection.scalar(select(users.c.checked_on)) is None
    assert run_daily_check(services) == 1


def test_local_loop_waits_for_the_morning(app, phone, monkeypatch):
    loop = DailyLoop(app.state.connect())
    set_hour(monkeypatch, 8, 59)
    assert loop.tick() == 0
    set_hour(monkeypatch, 9)
    assert loop.tick() == 1
    assert loop.tick() == 0


def test_local_loop_survives_a_database_error(app, phone, monkeypatch):
    loop = DailyLoop(app.state.connect())
    monkeypatch.setattr("server.jobs.run_daily_check", lambda _services: 1 / 0)
    assert loop.tick() == 0


def test_local_loop_starts_and_stops_with_the_app(tmp_path, monkeypatch):
    ran = threading.Event()
    monkeypatch.setattr("server.jobs._FIRST_WAIT_SECONDS", 0)
    monkeypatch.setattr("server.jobs.DailyLoop.tick", lambda _loop: ran.set())
    settings = Settings(database_url=f"sqlite:///{(tmp_path / 'loop.db').as_posix()}")
    with TestClient(create_app(settings)):
        assert ran.wait(3)


def test_a_stranger_cannot_send_the_morning_notices_at_night(phone, monkeypatch):
    set_hour(monkeypatch, 0, 1)
    assert phone.get("/api/cron").json() == {"checked": 0}
    set_hour(monkeypatch, 9)
    assert phone.get("/api/cron").json() == {"checked": 1}


def test_scheduler_secret_is_enforced(tmp_path):
    phone = Phone(make_app(tmp_path, cron_secret="gizli"))
    assert phone.get("/api/cron").status_code == 401
    good = phone.get("/api/cron", headers={"Authorization": "Bearer gizli"})
    assert good.status_code == 200


def test_every_kind_can_be_turned_on(phone):
    every = [kind.value for kind in NoticeKind]
    assert phone.put("/api/notices/kinds", json={"kinds": every}).status_code == 200
    assert phone.get("/api/cron").json() == {"checked": 1}


# ----------------------------------------------------------------------
# Pusula ibresi
# ----------------------------------------------------------------------
@pytest.mark.parametrize(
    ("planned", "expected", "spent", "verdict"),
    [
        (100000, 50000, 52000, "Rotandasın"),
        (100000, 50000, 80000, "Plandan hızlı harcıyorsun"),
        (100000, 50000, 20000, "Plandan yavaş harcıyorsun"),
        (0, 0, 20000, "Bu ay için harcanabilir gelir görünmüyor"),
    ],
)
def test_pace_verdict(planned, expected, spent, verdict):
    assert SpendingPace(planned, expected, spent).verdict == verdict


def test_pace_is_limited():
    assert SpendingPace(100, 50, 900).deviation == 1
