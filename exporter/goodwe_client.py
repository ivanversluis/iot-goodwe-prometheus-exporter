from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from typing import Any

import goodwe

log = logging.getLogger(__name__)


def _int_env(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None or raw == "":
        return default
    try:
        return int(raw)
    except ValueError as exc:
        raise RuntimeError(f"{name} must be an integer, got {raw!r}") from exc


@dataclass(frozen=True)
class GoodWeConfig:
    host: str
    port: int = 8899
    timeout: int = 5
    retries: int = 3
    family: str | None = None
    inverter_name: str = "goodwe"

    @classmethod
    def from_env(cls) -> "GoodWeConfig":
        host = os.getenv("GOODWE_IP") or os.getenv("GOODWE_HOST")
        if not host:
            raise RuntimeError("GOODWE_IP is required")

        family = os.getenv("GOODWE_FAMILY") or None
        return cls(
            host=host,
            port=_int_env("GOODWE_PORT", 8899),
            timeout=_int_env("GOODWE_TIMEOUT", 5),
            retries=_int_env("GOODWE_RETRIES", 3),
            family=family,
            inverter_name=os.getenv("GOODWE_INVERTER_NAME", "goodwe"),
        )


async def create_client(config: GoodWeConfig) -> Any:
    """Create and return a connected GoodWe inverter client.

    The inverter host is intentionally not logged, so the internal IP is not
    exposed through pod logs.
    """
    log.info(
        "Connecting to configured GoodWe inverter on port=%s family=%s",
        config.port,
        config.family or "auto",
    )
    inverter = await goodwe.connect(
        config.host,
        port=config.port,
        family=config.family,
        timeout=config.timeout,
        retries=config.retries,
    )
    log.info(
        "Connected to GoodWe inverter model=%s serial=%s",
        getattr(inverter, "model_name", "unknown"),
        getattr(inverter, "serial_number", "unknown"),
    )
    return inverter


async def fetch_runtime_data(inverter: Any) -> dict[str, Any]:
    data = await inverter.read_runtime_data()
    if not isinstance(data, dict):
        raise RuntimeError(f"Unexpected GoodWe runtime data type: {type(data)!r}")
    return data
