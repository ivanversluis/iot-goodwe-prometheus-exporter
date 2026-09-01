# GoodWe Prometheus Exporter

Prometheus exporter for a GoodWe inverter over the local network API. It is intended for the `ivanversluis/homelabs` `home-exporters` setup and publishes to GHCR as:

```text
ghcr.io/ivanversluis/iot-goodwe-prometheus-exporter
```

## Architecture

```
GoodWe inverter (UDP/8899) ──> goodwe_client.py ──> metrics.py ──> /metrics (Prometheus)
   (local network)              (connect, read         (Gauges/Counters,
                                 runtime data)           polled every POLL_INTERVAL)
```

- `exporter/goodwe_client.py` builds a `GoodWeConfig` from environment variables and wraps the
  `goodwe` library to connect and fetch runtime data. The inverter host/IP is never logged.
- `exporter/metrics.py` maps runtime data fields onto labelled Prometheus Gauges/Counters
  (labelled by `inverter`) and runs the async poll loop.

Deployed as a single-replica Kubernetes Deployment (non-root, read-only root filesystem, no
capabilities) in the `homelabs` repo, under `infra/home-exporters/goodwe-prometheus-exporter/`.
The inverter IP is injected via Vault/ExternalSecret, never committed to Git.

For deployment details, secret/network handling, and the reusable exporter pattern, see
[docs/DESIGN.md](docs/DESIGN.md).

## Runtime configuration

`GOODWE_IP` is required and should come from Vault through External Secrets in the homelabs repository.

| Variable | Default | Purpose |
|---|---:|---|
| `GOODWE_IP` | required | Inverter IP address from Vault |
| `GOODWE_PORT` | `8899` | GoodWe local UDP API port |
| `GOODWE_TIMEOUT` | `5` | GoodWe request timeout in seconds |
| `GOODWE_RETRIES` | `3` | GoodWe request retries |
| `GOODWE_FAMILY` | auto | Optional GoodWe family override, for example `DT` |
| `GOODWE_INVERTER_NAME` | `goodwe` | Prometheus `inverter` label |
| `METRICS_PORT` | `9100` | HTTP metrics port |
| `POLL_INTERVAL` | `10` | Poll interval in seconds |

## Metrics

All metrics carry an `inverter` label (`GOODWE_INVERTER_NAME`, default `goodwe`):

| Metric | Labels | Description |
|--------|--------|-------------|
| `goodwe_info` | `inverter`, `model`, `serial` | Always `1`; identifies the connected inverter |
| `goodwe_up` | `inverter` | `1` when the last scrape succeeded |
| `goodwe_power_watts` | `inverter` | Instantaneous total PV power |
| `goodwe_dc_power_watts` | `inverter`, `string` | DC power per PV string |
| `goodwe_daily_generation_kwh` | `inverter` | Today's generation |
| `goodwe_total_generation_kwh` | `inverter` | All-time generation |
| `goodwe_total_hours` | `inverter` | Total inverter runtime hours |
| `goodwe_ac_voltage_volts` | `inverter` | AC grid voltage |
| `goodwe_ac_current_amps` | `inverter` | AC grid current |
| `goodwe_ac_power_watts` | `inverter` | AC output power |
| `goodwe_ac_frequency_hz` | `inverter` | AC grid frequency |
| `goodwe_temperature_celsius` | `inverter` | Inverter internal temperature |
| `goodwe_dc_voltage_volts` | `inverter`, `string` | DC input voltage per PV string |
| `goodwe_dc_current_amps` | `inverter`, `string` | DC input current per PV string |
| `goodwe_power_factor` | `inverter` | AC power factor |
| `goodwe_rssi_dbm` | `inverter` | Wi-Fi RSSI |
| `goodwe_work_mode` | `inverter`, `mode_label` | Work mode code (0=Wait, 1=Normal, 2=Error, 3=Check) |
| `goodwe_last_scrape_timestamp` | `inverter` | Unix timestamp of the last scrape attempt |
| `goodwe_last_scrape_success_timestamp` | `inverter` | Unix timestamp of the last successful scrape |
| `goodwe_scrape_errors_total` | `inverter` | Total failed scrape attempts (Counter) |

AC fields fall back between field-name variants depending on inverter family (`vgrid1`/`igrid1`/
`fgrid1`/`pgrid1` for NS/ES family, `vac`/`iac`/`fac`/`pac` for older families) — see
[docs/DESIGN.md](docs/DESIGN.md#metrics-design).

## Local run

```bash
export GOODWE_IP="192.0.2.10"
make install
make run
curl http://127.0.0.1:9100/metrics
```

## Testing

```bash
make install-dev
make test       # pytest tests/ -v
make coverage   # pytest with coverage report
```

## Container build

The GitHub Actions workflow at `.github/workflows/docker-build.yaml` builds and pushes to GHCR on every push to `main`, on version tags (`v*`), and on `workflow_dispatch`. Pull requests run the validate step only (no push). The image is published as:

- `ghcr.io/ivanversluis/iot-goodwe-prometheus-exporter:main`
- `ghcr.io/ivanversluis/iot-goodwe-prometheus-exporter:latest`
- `ghcr.io/ivanversluis/iot-goodwe-prometheus-exporter:<tag>`
- `ghcr.io/ivanversluis/iot-goodwe-prometheus-exporter:sha-<commit>`

## Homelabs deployment

Kubernetes manifests live in the `ivanversluis/homelabs` repository under `infra/home-exporters/goodwe-prometheus-exporter/`. See [docs/DESIGN.md](docs/DESIGN.md) for the full deployment pattern.
