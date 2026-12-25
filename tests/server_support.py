"""Sunucu testlerinin ortak parçaları."""

import os
import uuid
from datetime import date
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text

from server.main import create_app
from server.settings import Settings

TODAY = date.today()
PASSWORD = "mavi-defter-42"


def database_url(tmp_path: Any) -> str:
    """Testin veritabanı: normalde geçici SQLite; değişken verilirse boş bir PostgreSQL şeması."""
    url = os.environ.get("PARAPUSULA_TEST_POSTGRES")
    if not url:
        return f"sqlite:///{(tmp_path / 'test.db').as_posix()}"
    schema = f"t_{uuid.uuid4().hex[:12]}"
    engine = create_engine(url)
    with engine.begin() as connection:
        connection.execute(text(f"CREATE SCHEMA {schema}"))
    engine.dispose()
    return f"{url}?options=-csearch_path%3D{schema}"


class Phone:
    """Uygulamayı kullanan bir telefon: kendi çerezleri olan bir istemci."""

    def __init__(self, app: Any) -> None:
        self.client = TestClient(
            app, base_url="https://parapusula.test", headers={"X-ParaPusula": "1"}
        )

    def __getattr__(self, name: str) -> Any:
        return getattr(self.client, name)

    def sign_up(self, username: str = "halil", **extra: Any) -> dict[str, Any]:
        """Hesap açar ve yanıtı döndürür."""
        body = {"username": username, "password": PASSWORD, **extra}
        response = self.client.post("/api/accounts", json=body)
        assert response.status_code == 201, response.text
        return dict(response.json())

    def add(self, amount: int = 10000, **changes: Any) -> dict[str, Any]:
        """Bir harcama ekler ve yanıtı döndürür."""
        body = {
            "id": str(uuid.uuid4()),
            "kind": "expense",
            "amount": amount,
            "date": TODAY.isoformat(),
            "category_id": "market",
            "description": "Migros",
            "payment_method": "debit_card",
            **changes,
        }
        response = self.client.post("/api/transactions", json=body)
        assert response.status_code == 201, response.text
        return dict(response.json())


def make_app(tmp_path: Any, **settings: Any) -> Any:
    """Geçici veritabanıyla çalışan uygulama."""
    return create_app(Settings(database_url=database_url(tmp_path), **settings), daily_loop=False)
