"""Tests for GoodWe client configuration and connection helpers."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

import exporter.goodwe_client as client_module
from exporter.goodwe_client import GoodWeConfig, create_client, fetch_runtime_data


class TestGoodWeConfigFromEnv:
    def test_requires_goodwe_ip(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.delenv("GOODWE_IP", raising=False)
        monkeypatch.delenv("GOODWE_HOST", raising=False)
        with pytest.raises(RuntimeError, match="GOODWE_IP is required"):
            GoodWeConfig.from_env()

    def test_falls_back_to_goodwe_host(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.delenv("GOODWE_IP", raising=False)
        monkeypatch.setenv("GOODWE_HOST", "192.0.2.20")
        config = GoodWeConfig.from_env()
        assert config.host == "192.0.2.20"

    def test_defaults(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("GOODWE_IP", "192.0.2.10")
        for var in ("GOODWE_PORT", "GOODWE_TIMEOUT", "GOODWE_RETRIES", "GOODWE_FAMILY", "GOODWE_INVERTER_NAME"):
            monkeypatch.delenv(var, raising=False)
        config = GoodWeConfig.from_env()
        assert config.port == 8899
        assert config.timeout == 5
        assert config.retries == 3
        assert config.family is None
        assert config.inverter_name == "goodwe"

    def test_overrides(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("GOODWE_IP", "192.0.2.10")
        monkeypatch.setenv("GOODWE_PORT", "1234")
        monkeypatch.setenv("GOODWE_TIMEOUT", "9")
        monkeypatch.setenv("GOODWE_RETRIES", "1")
        monkeypatch.setenv("GOODWE_FAMILY", "DT")
        monkeypatch.setenv("GOODWE_INVERTER_NAME", "roof-east")
        config = GoodWeConfig.from_env()
        assert config.port == 1234
        assert config.timeout == 9
        assert config.retries == 1
        assert config.family == "DT"
        assert config.inverter_name == "roof-east"

    def test_invalid_int_env_raises(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("GOODWE_IP", "192.0.2.10")
        monkeypatch.setenv("GOODWE_PORT", "not-a-number")
        with pytest.raises(RuntimeError, match="GOODWE_PORT must be an integer"):
            GoodWeConfig.from_env()


class TestCreateClient:
    def test_connects_with_config_values(self, monkeypatch: pytest.MonkeyPatch) -> None:
        fake_inverter = SimpleNamespace(model_name="GW5000-NS", serial_number="ABC123")
        connect_mock = AsyncMock(return_value=fake_inverter)
        monkeypatch.setattr(client_module.goodwe, "connect", connect_mock)

        config = GoodWeConfig(host="192.0.2.10", port=1234, timeout=9, retries=1, family="DT")
        result = asyncio.run(create_client(config))

        assert result is fake_inverter
        connect_mock.assert_awaited_once_with("192.0.2.10", port=1234, family="DT", timeout=9, retries=1)


class TestFetchRuntimeData:
    def test_returns_dict(self) -> None:
        inverter = SimpleNamespace(read_runtime_data=AsyncMock(return_value={"ppv": 100}))
        result = asyncio.run(fetch_runtime_data(inverter))
        assert result == {"ppv": 100}

    def test_raises_on_non_dict(self) -> None:
        inverter = SimpleNamespace(read_runtime_data=AsyncMock(return_value=["not", "a", "dict"]))
        with pytest.raises(RuntimeError, match="Unexpected GoodWe runtime data type"):
            asyncio.run(fetch_runtime_data(inverter))
