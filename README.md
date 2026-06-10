# GoodWe Prometheus Exporter

Prometheus exporter for a GoodWe inverter over the local network API. It is intended for the `ivanversluis/homelabs` `home-exporters` setup and publishes to GHCR as:

```text
ghcr.io/ivanversluis/iot-goodwe-prometheus-exporter
```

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

The exporter emits the primary GoodWe runtime values:

- `goodwe_power_watts`
- `goodwe_total_generation_kwh`
- `goodwe_total_hours`
- `goodwe_ac_voltage_volts`
- `goodwe_ac_current_amps`
- `goodwe_ac_frequency_hz`
- `goodwe_temperature_celsius`
- `goodwe_dc_voltage_volts{string="1|2"}`
- `goodwe_dc_current_amps{string="1|2"}`
- `goodwe_power_factor`
- `goodwe_rssi_dbm`
- `goodwe_up`
- `goodwe_last_scrape_timestamp`
- `goodwe_last_scrape_success_timestamp`
- `goodwe_scrape_errors_total`

## Local run

```bash
export GOODWE_IP="192.0.2.10"
python -m pip install -r requirements.txt
python -m exporter
curl http://127.0.0.1:9100/metrics
```

## Container build

The GitHub Actions workflow at `.github/workflows/docker-build.yaml` builds and pushes to GHCR on every push to `main`, on version tags (`v*`), and on `workflow_dispatch`. Pull requests run the validate step only (no push). The image is published as:

- `ghcr.io/ivanversluis/iot-goodwe-prometheus-exporter:main`
- `ghcr.io/ivanversluis/iot-goodwe-prometheus-exporter:latest`
- `ghcr.io/ivanversluis/iot-goodwe-prometheus-exporter:<tag>`
- `ghcr.io/ivanversluis/iot-goodwe-prometheus-exporter:sha-<commit>`

## Homelabs deployment

Kubernetes manifests live in the `ivanversluis/homelabs` repository under `infra/home-exporters/goodwe-prometheus-exporter/`. See [DESIGN.md](DESIGN.md) for the full deployment pattern.
