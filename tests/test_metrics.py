"""Tests for GoodWe runtime-data to Prometheus metric mapping."""

from __future__ import annotations

from exporter.metrics import (
    AC_CURRENT,
    AC_FREQUENCY,
    AC_POWER,
    AC_VOLTAGE,
    DAILY_GENERATION_KWH,
    DC_CURRENT,
    DC_POWER,
    DC_VOLTAGE,
    GOODWE_UP,
    LAST_SCRAPE,
    LAST_SCRAPE_SUCCESS,
    POWER_FACTOR,
    POWER_WATTS,
    RSSI,
    TEMPERATURE,
    TOTAL_GENERATION_KWH,
    TOTAL_HOURS,
    WORK_MODE,
    update_metrics,
)


def _value(gauge, *labels) -> float | None:
    return gauge.labels(*labels)._value.get()


class TestUpdateMetricsNSFamily:
    """NS/ES family field names (vgrid1/igrid1/pgrid1/fgrid1)."""

    INVERTER = "test-ns"

    RUNTIME_DATA = {
        "ppv": 1234.0,
        "ppv1": 600.0,
        "ppv2": 634.0,
        "e_day": 12.3,
        "e_total": 4567.8,
        "h_total": 9999,
        "vgrid1": 231.5,
        "igrid1": 4.2,
        "pgrid1": 1200.0,
        "fgrid1": 50.01,
        "temperature": 42.5,
        "vpv1": 320.0,
        "ipv1": 1.9,
        "vpv2": 310.0,
        "ipv2": 2.0,
        "power_factor": 0.98,
        "rssi": -55,
        "work_mode": 1,
        "work_mode_label": "Normal",
    }

    def test_power_watts(self) -> None:
        update_metrics(self.RUNTIME_DATA, self.INVERTER)
        assert _value(POWER_WATTS, self.INVERTER) == 1234.0

    def test_dc_power_per_string(self) -> None:
        update_metrics(self.RUNTIME_DATA, self.INVERTER)
        assert _value(DC_POWER, self.INVERTER, "1") == 600.0
        assert _value(DC_POWER, self.INVERTER, "2") == 634.0

    def test_generation_counters(self) -> None:
        update_metrics(self.RUNTIME_DATA, self.INVERTER)
        assert _value(DAILY_GENERATION_KWH, self.INVERTER) == 12.3
        assert _value(TOTAL_GENERATION_KWH, self.INVERTER) == 4567.8
        assert _value(TOTAL_HOURS, self.INVERTER) == 9999.0

    def test_ac_values_from_vgrid_fields(self) -> None:
        update_metrics(self.RUNTIME_DATA, self.INVERTER)
        assert _value(AC_VOLTAGE, self.INVERTER) == 231.5
        assert _value(AC_CURRENT, self.INVERTER) == 4.2
        assert _value(AC_POWER, self.INVERTER) == 1200.0
        assert _value(AC_FREQUENCY, self.INVERTER) == 50.01

    def test_temperature(self) -> None:
        update_metrics(self.RUNTIME_DATA, self.INVERTER)
        assert _value(TEMPERATURE, self.INVERTER) == 42.5

    def test_dc_voltage_and_current_per_string(self) -> None:
        update_metrics(self.RUNTIME_DATA, self.INVERTER)
        assert _value(DC_VOLTAGE, self.INVERTER, "1") == 320.0
        assert _value(DC_CURRENT, self.INVERTER, "1") == 1.9
        assert _value(DC_VOLTAGE, self.INVERTER, "2") == 310.0
        assert _value(DC_CURRENT, self.INVERTER, "2") == 2.0

    def test_power_factor_and_rssi(self) -> None:
        update_metrics(self.RUNTIME_DATA, self.INVERTER)
        assert _value(POWER_FACTOR, self.INVERTER) == 0.98
        assert _value(RSSI, self.INVERTER) == -55.0

    def test_work_mode(self) -> None:
        update_metrics(self.RUNTIME_DATA, self.INVERTER)
        assert _value(WORK_MODE, self.INVERTER, "Normal") == 1.0

    def test_marks_up_and_scrape_timestamps(self) -> None:
        update_metrics(self.RUNTIME_DATA, self.INVERTER)
        assert _value(GOODWE_UP, self.INVERTER) == 1.0
        assert _value(LAST_SCRAPE, self.INVERTER) is not None
        assert _value(LAST_SCRAPE_SUCCESS, self.INVERTER) is not None


class TestUpdateMetricsLegacyFamily:
    """Older families report vac/iac/fac/pac instead of vgrid1/igrid1/pgrid1/fgrid1."""

    INVERTER = "test-legacy"

    def test_ac_values_fall_back_to_vac_fields(self) -> None:
        data = {"vac": 229.0, "iac": 3.1, "pac": 700.0, "fac": 49.98}
        update_metrics(data, self.INVERTER)
        assert _value(AC_VOLTAGE, self.INVERTER) == 229.0
        assert _value(AC_CURRENT, self.INVERTER) == 3.1
        assert _value(AC_POWER, self.INVERTER) == 700.0
        assert _value(AC_FREQUENCY, self.INVERTER) == 49.98


class TestUpdateMetricsMissingFields:
    """Fields absent from runtime data must not raise and must be skipped."""

    INVERTER = "test-empty"

    def test_empty_payload_still_marks_up(self) -> None:
        update_metrics({}, self.INVERTER)
        assert _value(GOODWE_UP, self.INVERTER) == 1.0

    def test_empty_payload_does_not_create_power_sample(self) -> None:
        update_metrics({}, self.INVERTER)
        labels_seen = {sample.labels.get("inverter") for sample in POWER_WATTS.collect()[0].samples}
        assert self.INVERTER not in labels_seen
