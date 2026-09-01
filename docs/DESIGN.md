# GoodWe Prometheus Exporter — Design

> Last verified against `exporter/` and the `homelabs` deployment manifests on 2026-09-01.

## Fit with homelabs

The homelabs repository deploys home IoT exporters under `infra/home-exporters/`, not under `apps` or a standalone ArgoCD Application. The GoodWe exporter is deployed as:

```text
infra/home-exporters/goodwe-prometheus-exporter/
  kustomization.yaml
  goodwe-prometheus-exporter-configmap.yaml
  goodwe-prometheus-exporter-deployment.yaml
  goodwe-prometheus-exporter-service.yaml
  goodwe-prometheus-exporter-networkpolicy.yaml
  goodwe-prometheus-exporter-externalsecret.yaml
```

It is added to `infra/kustomization.yaml` next to the existing Daikin and DSMR P1 exporters. The standalone Prometheus instance in `observability` scrapes the exporter by static target, matching the Daikin pattern.

## Secret and IP handling

Runtime IP injected as `GOODWE_IP` into the pod via `ExternalSecret` (`goodwe-prometheus-exporter-externalsecret.yaml`):

```text
Vault key:  infra/home-exporters/goodwe-prometheus-exporter
Property:   GOODWE_IP
```

`GOODWE_IP` is synced into a Kubernetes Secret (`goodwe-prometheus-exporter-secrets`) in the `home-exporters` namespace and mounted into the pod via `envFrom.secretRef`. The IP is **never logged** — `goodwe_client.create_client()` only logs the configured port/family, not the host, and the inverter model/serial are logged (not sensitive) after a successful connection.

NetworkPolicy CIDR used by Flux variable substitution:

```text
Vault key:  infra/home-exporters/goodwe-prometheus-exporter
Property:   GOODWE_INVERTER_CIDR   (e.g. 192.168.x.y/32)
```

`GOODWE_INVERTER_CIDR` is synced into the `flux-domain-vars` Secret (in `flux-system`) via `infra/flux-substitution/flux-substitution-externalsecret.yaml`. The root Flux Kustomization at `clusters/k8s-homelab` has `postBuild.substituteFrom` referencing `flux-domain-vars`, so `${GOODWE_INVERTER_CIDR}` is substituted into the NetworkPolicy manifest before it is applied to the cluster. The real CIDR is never committed to Git.

Non-secret runtime config (poll interval, port, timeout, retries, inverter label) is supplied via the plain `goodwe-prometheus-exporter-config` ConfigMap, `envFrom`'d alongside the secret.

## Security posture (current state)

- The Deployment's pod `securityContext` sets `runAsUser: 1000`, `runAsGroup: 1000`, `runAsNonRoot: true`, and `seccompProfile: RuntimeDefault`.
- The container `securityContext` sets `allowPrivilegeEscalation: false`, drops `ALL` capabilities, and sets `readOnlyRootFilesystem: true`.
- `privileged` is not set (defaults to `false`) — no host device access is required, unlike the DSMR P1 exporter which needs a USB serial device.
- This is a stricter posture than the DSMR P1 exporter's Deployment, which currently runs privileged as root for USB device access — see `iot-dsmr-p1-prometheus-exporter/docs/DESIGN.md`.

## Network access

The NetworkPolicy allows:

- **Ingress** from the `observability` namespace to TCP/9100 for Prometheus scraping.
- **Egress** to `${GOODWE_INVERTER_CIDR}` UDP/8899 for the GoodWe local API.

DNS egress is intentionally omitted because the inverter address is provided as a raw IP via `GOODWE_IP` (no DNS lookups needed at runtime).

## Metrics design

- All metrics carry an `inverter` label (`GOODWE_INVERTER_NAME`, default `goodwe`) to support multiple inverters in one Prometheus instance.
- `goodwe_info{model, serial}` is a metadata gauge set once per successful connection (see `metrics.poll_loop`).
- `goodwe_up` / `goodwe_last_scrape_timestamp` / `goodwe_last_scrape_success_timestamp` / `goodwe_scrape_errors_total` track exporter health independent of inverter data.
- AC fields are read with a fallback chain (`vgrid1`/`igrid1`/`fgrid1`/`pgrid1` for NS/ES family devices, falling back to `vac`/`iac`/`fac`/`pac` for older families) since the `goodwe` library's field names vary by inverter generation.
- DC string metrics (`goodwe_dc_voltage_volts`, `goodwe_dc_current_amps`, `goodwe_dc_power_watts`) are labelled `string="1"`/`"2"` and only populated when the underlying `vpvN`/`ipvN`/`ppvN` fields are present in the runtime payload.
- Missing/`None` fields are silently skipped (`_set()` / `_as_float()`), so single-MPPT inverters simply never populate the second string's gauges rather than reporting `0`.

## Generic future-exporter pattern

The same structure can be reused for any local IoT Prometheus exporter (e.g. Shelly).

### Repository layout

| Concern | Location |
|---|---|
| Python exporter code | `exporter/` in the exporter repo |
| Dockerfile | exporter repo root |
| Tests | `tests/` in the exporter repo |
| GHCR build/push action | `.github/workflows/docker-build.yaml` |
| Kubernetes manifests | `infra/home-exporters/<name>/` in homelabs |
| Flux kustomization entry | `infra/kustomization.yaml` in homelabs |
| Secrets | Vault, synced by ExternalSecret |
| Internal IPs in Git | Never — use Vault + Flux substitution |
| Per-exporter NetworkPolicy | `<name>-networkpolicy.yaml` |
| Prometheus scrape job | `infra/observability/prometheus/configmap.yaml` |
| Grafana dashboard | `infra/observability/grafana/dashboard-<name>-configmap.yaml` |

### Checklist for a new Shelly exporter

- [ ] Create `iot-shelly-prometheus-exporter` repository.
- [ ] Copy `exporter/` structure and adapt metric names and client library.
- [ ] Copy `.github/workflows/docker-build.yaml` (update image name).
- [ ] Copy `Dockerfile`, `pyproject.toml`, `requirements.txt`.
- [ ] Store the Shelly IP in Vault at `infra/home-exporters/shelly-prometheus-exporter`.
- [ ] Store `SHELLY_INVERTER_CIDR` (or equivalent) in the same Vault path.
- [ ] Add `SHELLY_INVERTER_CIDR` to `infra/flux-substitution/flux-substitution-externalsecret.yaml`.
- [ ] Create `infra/home-exporters/shelly-prometheus-exporter/` with the six manifests.
- [ ] Add `home-exporters/shelly-prometheus-exporter/` to `infra/kustomization.yaml`.
- [ ] Add a static scrape job to `infra/observability/prometheus/configmap.yaml`.
- [ ] Add a Grafana dashboard configmap under `infra/observability/grafana/`.
- [ ] Add the dashboard configmap to `infra/observability/kustomization.yaml`.
- [ ] Push exporter code; wait for GHCR action to publish the image.
- [ ] Push homelabs manifests; wait for Flux to reconcile.
