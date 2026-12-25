"""Hesap, oturum ve güvenlik testleri."""

import pytest

from parapusula.exceptions import ValidationError
from server.errors import AuthError, TooManyAttemptsError
from server.passwords import check_strength, hash_password, verify_password
from server.push import is_known_carrier
from server.settings import Settings, _database_url, load_settings
from tests.server_support import PASSWORD, Phone, make_app


@pytest.fixture
def app(tmp_path):
    return make_app(tmp_path)


@pytest.fixture
def phone(app):
    return Phone(app)


def login(phone, username="halil", password=PASSWORD):
    return phone.post("/api/session", json={"username": username, "password": password})


# ----------------------------------------------------------------------
# Parola
# ----------------------------------------------------------------------
def test_password_is_stored_as_a_salted_digest():
    first, second = hash_password(PASSWORD), hash_password(PASSWORD)
    assert first != second
    assert PASSWORD not in first
    assert verify_password(PASSWORD, first)
    assert not verify_password(PASSWORD + "x", first)
    assert not verify_password(PASSWORD, None)


@pytest.mark.parametrize(
    "password", ["kisa1", "12345678", "ŞİFRE123", "aaaaaaaaaa", "halil.ibrahim", "x" * 201]
)
def test_weak_passwords_are_refused(password):
    with pytest.raises(ValidationError):
        check_strength(password, "halil.ibrahim")


# ----------------------------------------------------------------------
# Hesap ve oturum
# ----------------------------------------------------------------------
def test_sign_up_opens_a_session_and_shows_the_code_once(phone):
    created = phone.sign_up("Halil İbrahim")
    assert created["username"] == "halilibrahim"
    assert len(created["recovery_code"]) == 19
    session = phone.get("/api/session").json()
    assert session["username"] == "halilibrahim"
    assert "recovery_code" not in session


def test_session_cookie_is_protected(phone):
    response = phone.post("/api/accounts", json={"username": "ayse", "password": PASSWORD})
    cookie = response.headers["set-cookie"].lower()
    assert "httponly" in cookie
    assert "secure" in cookie
    assert "samesite=lax" in cookie


def test_same_name_cannot_be_taken_twice(app, phone):
    phone.sign_up("halil")
    other = Phone(app).post("/api/accounts", json={"username": "HALİL", "password": PASSWORD})
    assert other.status_code == 400
    assert "alınmış" in other.json()["error"]


def test_login_and_logout(app, phone):
    phone.sign_up()
    second = Phone(app)
    assert second.get("/api/session").status_code == 401
    assert login(second, "Halil").status_code == 200
    assert second.get("/api/overview").status_code == 200
    second.delete("/api/session")
    assert second.get("/api/session").status_code == 401
    assert phone.get("/api/session").status_code == 200


def test_wrong_login_does_not_reveal_which_part_is_wrong(app, phone):
    phone.sign_up()
    stranger = Phone(app)
    wrong_password = login(stranger, "halil", "yanlis-parola")
    wrong_name = login(stranger, "olmayan", "yanlis-parola")
    assert wrong_password.status_code == wrong_name.status_code == 401
    assert wrong_password.json() == wrong_name.json()


def test_repeated_wrong_logins_are_blocked(app, phone):
    phone.sign_up()
    stranger = Phone(app)
    codes = [login(stranger, password=f"deneme-{n}").status_code for n in range(9)]
    assert codes == [401] * 8 + [429]
    assert login(stranger).status_code == 429  # doğru parola da beklemek zorunda


def test_a_stranger_cannot_lock_the_owner_out(app, phone):
    phone.sign_up()
    accounts = app.state.connect().accounts
    for n in range(8):
        with pytest.raises(AuthError):
            accounts.login("halil", f"deneme-{n}", "203.0.113.9")
    with pytest.raises(TooManyAttemptsError):
        accounts.login("halil", PASSWORD, "203.0.113.9")
    assert accounts.login("halil", PASSWORD, "198.51.100.7").username == "halil"


def test_accounts_never_see_each_other(app, phone):
    phone.sign_up("halil")
    phone.add(12345)
    other = Phone(app)
    other.sign_up("ayse")
    assert other.get("/api/transactions").json()["items"] == []
    item = phone.get("/api/transactions").json()["items"][0]
    assert other.delete(f"/api/transactions/{item['id']}").status_code == 404
    assert len(phone.get("/api/transactions").json()["items"]) == 1


def test_changing_the_password_closes_other_devices(app, phone):
    phone.sign_up()
    second = Phone(app)
    login(second)
    body = {"current": PASSWORD, "password": "yeni-defter-77"}
    assert phone.put("/api/account/password", json=body).status_code == 200
    assert phone.get("/api/session").status_code == 200
    assert second.get("/api/session").status_code == 401
    assert login(second).status_code == 401
    assert login(second, password="yeni-defter-77").status_code == 200


def test_recovery_code_works_once(app, phone):
    code = phone.sign_up()["recovery_code"]
    lost = Phone(app)
    body = {"username": "halil", "code": code.lower().replace("-", " "), "password": "yepyeni-55"}
    first = lost.post("/api/accounts/recovery", json=body)
    assert first.status_code == 200
    assert first.json()["recovery_code"] != code
    assert phone.get("/api/session").status_code == 401
    again = lost.post("/api/accounts/recovery", json={**body, "password": "baska-parola-1"})
    assert again.status_code == 400


def test_deleting_the_account_removes_everything(app, phone):
    phone.sign_up()
    phone.add()
    assert phone.post("/api/account/delete", json={"password": "yanlis"}).status_code == 400
    assert phone.post("/api/account/delete", json={"password": PASSWORD}).status_code == 200
    assert phone.get("/api/session").status_code == 401
    assert login(Phone(app)).status_code == 401
    Phone(app).sign_up("halil")


def test_demo_account_has_sample_data_and_expires(app, phone, monkeypatch):
    profile = phone.post("/api/accounts/demo", json={}).json()
    assert profile["is_demo"]
    assert phone.get("/api/overview").json()["has_transactions"]
    monkeypatch.setattr("server.accounts.DEMO_HOURS", -1)
    app.state.connect().accounts.remove_old_demos()
    assert phone.get("/api/session").status_code == 401


# ----------------------------------------------------------------------
# İstek denetimi
# ----------------------------------------------------------------------
def test_requests_from_other_sites_are_refused(phone):
    phone.sign_up()
    phone.client.headers.pop("X-ParaPusula")
    response = phone.post("/api/account/delete", json={"password": PASSWORD})
    assert response.status_code == 403


def test_large_bodies_are_refused(phone):
    phone.sign_up()
    assert phone.put("/api/backup", content=b" " * 4_000_001).status_code == 413


def test_security_headers_and_no_cache_for_private_data(phone):
    phone.sign_up()
    response = phone.get("/api/overview")
    assert response.headers["cache-control"] == "no-store"
    assert "default-src 'none'" in response.headers["content-security-policy"]
    assert response.headers["x-content-type-options"] == "nosniff"


def test_errors_are_plain_turkish_without_details(phone):
    assert phone.get("/api/yok").json() == {"error": "Aranan sayfa bulunamadı."}
    phone.sign_up()
    broken = phone.post("/api/transactions", json={"amount": "çok"})
    assert broken.status_code == 422
    assert broken.json()["error"] == "Girilen bilgi eksik ya da hatalı."


@pytest.mark.parametrize(
    ("endpoint", "known"),
    [
        ("https://web.push.apple.com/QGx", True),
        ("https://fcm.googleapis.com/fcm/send/x", True),
        ("https://updates.push.services.mozilla.com/wpush/v2/x", True),
        ("http://web.push.apple.com/x", False),
        ("https://web.push.apple.com.kotu.site/x", False),
        ("https://192.168.1.1/x", False),
        ("https://fcm.googleapis.com:8443/x", False),
    ],
)
def test_only_known_push_carriers(endpoint, known):
    assert is_known_carrier(endpoint) is known


# ----------------------------------------------------------------------
# Ayarlar
# ----------------------------------------------------------------------
def test_database_address_is_adapted():
    assert _database_url("postgres://a:b@c/d") == "postgresql+psycopg://a:b@c/d"
    assert _database_url("postgresql://a:b@c/d?x=1") == "postgresql+psycopg://a:b@c/d?x=1"
    assert _database_url("sqlite:///x.db") == "sqlite:///x.db"


def test_hosted_app_without_database_says_so(monkeypatch):
    from server.main import create_app

    for name in ("DATABASE_URL", "POSTGRES_URL"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("VERCEL", "1")
    settings = load_settings()
    assert settings == Settings(database_url=None, is_hosted=True, cron_secret=None)
    phone = Phone(create_app(settings))
    assert phone.get("/api/health").json() == {"ok": True, "database": False}
    # Sayfa dosyaları internette sunucunun içinde değildir; adresine yönlendirilir.
    start = phone.get("/", follow_redirects=False)
    assert (start.status_code, start.headers["location"]) == (307, "/index.html")
    response = phone.get("/api/session")
    assert response.status_code == 503
    assert "veritabanı" in response.json()["error"]
