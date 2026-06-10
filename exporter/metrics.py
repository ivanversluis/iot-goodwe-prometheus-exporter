from __future__ import annotations

import asyncio
import logging
import os
import time
from typing import Any

from prometheus_client import Counter, Gauge, start_http_server

from .goodwe_client import GoodWeConfig, create_client, fetch_runtime_data

log = logging.getLogger(__name__)

GOODWE_INFO = Gauge(
    "goodwe_info",
    "GoodWe inverter metadata. Value is always 1 for the connected inverter.",
    ["inverter", "model", "serial"],
)
GOODWE_UP = Gauge(
    "goodwe_up",
    "1 when the last GoodWe scrape succeeded, 0 otherwise.",
    ["inverter"],
)
POWER_WATTS = Gauge("goodwe_power_watts", "Instantaneous PV power in watts.", ["inverter"])
TOTAL_GENERATION_KWH = Gauge(
    "goodwe_total_generation_kwh",
    "Total inverter generation in kilowatt-hours.",
    ["inverter"],
)
TOTAL_HOURS = Gauge("goodwe_total_hours", "Total inverter runtime hours.", ["inverter"])
AC_VOLTAGE = Gauge("goodwe_ac_voltage_volts", "AC voltage in volts.", ["inverter"])
AC_CURRENT = Gauge("goodwe_ac_current_amps", "AC current in amps.", ["inverter"])
AC_FREQUENCY = Gauge("goodwe_ac_frequency_hz", "AC frequency in hertz.", ["inverter"])
TEMPERATURE = Gauge(
    "goodwe_temperature_celsius",
    "Inverter internal temperature in degrees Celsius.",
    ["inverter"],
)
DC_VOLTAGE = Gauge(
    "goodwe_dc_voltage_volts",
    "DC input voltage in volts by PV string.",
    ["inverter", "string"],
)
DC_CURRENT = Gauge(
    "goodwe_dc_current_amps",
    "DC input current in amps by PV string.",
    ["inverter", "string"],
)
POWER_FACTOR = Gauge("goodwe_power_factor", "AC power factor.", ["inverter"])
RSSI = Gauge("goodwe_rssi_dbm", "GoodWe Wi-Fi RSSI in dBm.", ["inverter"])
LAST_SCRAPE = Gauge(
    "goodwe_last_scrape_timestamp",
    "Unix timestamp of the last scrape attempt.",
    ["inverter"],
)
LAST_SCRAPE_SUCCESS = Gauge(
    "goodwe_last_scrape_success_timestamp",
    "Unix timestamp of the last successful scrape.",
    ["inverter"],
)
SCRAPE_ERRORS = Counter(
    "goodwe_scrape_errors_total",
    "Total number of failed GoodWe scrape attempts.",
    ["inverter"],
)


def _int_env(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None or raw == "":
        return default
    try:
        return int(raw)
    except ValueError as exc:
        raise RuntimeError(f"{name} must be an integer, got {raw!r}") from exc


def _as_float(value: Any) -> float | None:
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _set(gauge: Gauge, value: Any, *labels: str) -> None:
    numeric = _as_float(value)
    if numeric is None:
        return
    gauge.labels(*labels).set(numeric)


def update_metrics(data: dict[str, Any], inverter_label: str) -> None:
    _set(POWER_WATTS, data.get("ppv"), inverter_label)
    _set(TOTAL_GENERATION_KWH, data.get("e_total"), inverter_label)
    _set(TOTAL_HOURS, data.get("h_total"), inverter_label)
    _set(AC_VOLTAGE, data.get("vac"), inverter_label)
    _set(AC_CURRENT, data.get("iac"), inverter_label)
    _set(AC_FREQUENCY, data.get("fac"), inverter_label)
    _set(TEMPERATURE, data.get("temperature"), inverter_label)
    _set(POWER_FACTOR, data.get("pf"), inverter_label)
    _set(RSSI, data.get("rssi"), inverter_label)

    _set(DC_VOLTAGE, data.get("vpv1"), inverter_label, "1")
    _set(DC_CURRENT, data.get("ipv1"), inverter_label, "1")
    _set(DC_VOLTAGE, data.get("vpv2"), inverter_label, "2")
    _set(DC_CURRENT, data.get("ipv2"), inverter_label, "2")

    now = time.time()
    GOODWE_UP.labels(inverter_label).set(1)
    LAST_SCRAPE.labels(inverter_label).set(now)
    LAST_SCRAPE_SUCCESS.labels(inverter_label).set(now)


async def poll_loop() -> None:
    config = GoodWeConfig.from_env()
    interval = _int_env("POLL_INTERVAL", 10)
    inverter = None
    inverter_label = config.inverter_name

    GOODWE_UP.labels(inverter_label).set(0)

    while True:
        LAST_SCRAPE.labels(inverter_label).set(time.time())
        try:
            if inverter is None:
                inverter = await create_client(config)
                GOODWE_INFO.labels(
                    inverter_label,
                    str(getattr(inverter, "model_name", "unknown")),
                    str(getattr(inverter, "serial_number", "unknown")),
                ).set(1)

            data = await fetch_runtime_data(inverter)
            update_metrics(data, inverter_label)
            log.debug("Updated GoodWe metrics from %d runtime values", len(data))
        except asyncio.CancelledError:
            raise
        except Exception:
            SCRAPE_ERRORS.labels(inverter_label).inc()
            GOODWE_UP.labels(inverter_label).set(0)
            inverter = None
            log.exception("GoodWe scrape failed")

        await asyncio.sleep(interval)


async def main() -> None:
    logging.basicConfig(
        level=os.getenv("LOG_LEVEL", "INFO").upper(),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    metrics_port = _int_env("METRICS_PORT", 9100)
    start_http_server(metrics_port)
    log.info("GoodWe Prometheus exporter listening on metrics port %s", metrics_port)
    await poll_loop()
