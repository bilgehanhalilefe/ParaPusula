"""Yapılandırma: herkese açık deneme modu bayrağı."""

import pytest

from parapusula.config import PUBLIC_DEMO_ENV, is_public_demo


@pytest.mark.parametrize("value", ["1", "true", "TRUE", " evet ", "yes", "on"])
def test_public_demo_enabled_values(monkeypatch: pytest.MonkeyPatch, value: str) -> None:
    monkeypatch.setenv(PUBLIC_DEMO_ENV, value)
    assert is_public_demo()


@pytest.mark.parametrize("value", ["", "0", "false", "hayır", "kapalı"])
def test_public_demo_disabled_values(monkeypatch: pytest.MonkeyPatch, value: str) -> None:
    monkeypatch.setenv(PUBLIC_DEMO_ENV, value)
    assert not is_public_demo()


def test_public_demo_off_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(PUBLIC_DEMO_ENV, raising=False)
    assert not is_public_demo()
