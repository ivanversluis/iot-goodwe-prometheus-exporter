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
POWER_WATTS = Gauge("goodwe_power_watts", "Instantaneous total PV power in watts.", ["inverter"])
DC_POWER = Gauge(
    "goodwe_dc_power_watts",
    "DC power in watts by PV string.",
    ["inverter", "string"],
)
DAILY_GENERATION_KWH = Gauge(
    "goodwe_daily_generation_kwh",
    "Today's inverter generation in kilowatt-hours.",
    ["inverter"],
)
TOTAL_GENERATION_KWH = Gauge(
    "goodwe_total_generation_kwh",
    "All-time total inverter generation in kilowatt-hours.",
    ["inverter"],
)
TOTAL_HOURS = Gauge("goodwe_total_hours", "Total inverter runtime hours.", ["inverter"])
AC_VOLTAGE = Gauge("goodwe_ac_voltage_volts", "AC grid voltage in volts.", ["inverter"])
AC_CURRENT = Gauge("goodwe_ac_current_amps", "AC grid current in amps.", ["inverter"])
AC_POWER = Gauge("goodwe_ac_power_watts", "AC output power in watts.", ["inverter"])
AC_FREQUENCY = Gauge("goodwe_ac_frequency_hz", "AC grid frequency in hertz.", ["inverter"])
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
WORK_MODE = Gauge(
    "goodwe_work_mode",
    "Inverter work mode code (0=Wait, 1=Normal, 2=Error, 3=Check).",
    ["inverter", "mode_label"],
)
LAST_SCRAPE = Gauge(
    "goodwe_last_scrape_timestamp",
    "Unix timestamp (seconds) of the last scrape attempt.",
    ["inverter"],
)
LAST_SCRAPE_SUCCESS = Gauge(
    "goodwe_last_scrape_success_timestamp",
    "Unix timestamp (seconds) of the last successful scrape.",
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


def _get(data: dict[str, Any], *keys: str) -> Any:
    """Return the first non-None value from data for any of the given keys."""
    for key in keys:
        val = data.get(key)
        if val is not None:
            return val
    return None


def _set(gauge: Gauge, value: Any, *labels: str) -> None:
    numeric = _as_float(value)
    if numeric is None:
        return
    gauge.labels(*labels).set(numeric)


def update_metrics(data: dict[str, Any], inverter_label: str) -> None:
    # PV power (total and per-string)
    _set(POWER_WATTS, _get(data, "ppv"), inverter_label)
    _set(DC_POWER, _get(data, "ppv1"), inverter_label, "1")
    _set(DC_POWER, _get(data, "ppv2"), inverter_label, "2")

    # Generation counters
    _set(DAILY_GENERATION_KWH, _get(data, "e_day"), inverter_label)
    _set(TOTAL_GENERATION_KWH, _get(data, "e_total"), inverter_label)
    _set(TOTAL_HOURS, _get(data, "h_total"), inverter_label)

    # AC grid — NS/ES family uses vgrid1/igrid1/fgrid1/pgrid1;
    # older families use vac/iac/fac — try both.
    _set(AC_VOLTAGE, _get(data, "vgrid1", "vac", "vac1"), inverter_label)
    _set(AC_CURRENT, _get(data, "igrid1", "iac", "iac1"), inverter_label)
    _set(AC_POWER, _get(data, "pgrid1", "pac", "pac1"), inverter_label)
    _set(AC_FREQUENCY, _get(data, "fgrid1", "fac", "fac1"), inverter_label)

    # Inverter thermal and DC strings
    _set(TEMPERATURE, _get(data, "temperature"), inverter_label)
    _set(DC_VOLTAGE, _get(data, "vpv1"), inverter_label, "1")
    _set(DC_CURRENT, _get(data, "ipv1"), inverter_label, "1")
    _set(DC_VOLTAGE, _get(data, "vpv2"), inverter_label, "2")
    _set(DC_CURRENT, _get(data, "ipv2"), inverter_label, "2")

    # Misc
    _set(POWER_FACTOR, _get(data, "power_factor", "pf"), inverter_label)
    _set(RSSI, _get(data, "rssi"), inverter_label)

    # Work mode
    wm = _get(data, "work_mode")
    wm_label = str(_get(data, "work_mode_label") or "")
    if wm is not None:
        WORK_MODE.labels(inverter_label, wm_label).set(float(wm))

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
