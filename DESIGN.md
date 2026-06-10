# GoodWe Prometheus Exporter — Design

## Fit with homelabs

The homelabs repository deploys home IoT exporters under `infra/home-exporters`, not under `apps` or a standalone ArgoCD Application. The GoodWe exporter is deployed as:

```text
infra/home-exporters/goodwe-prometheus-exporter/
```

It is added to `infra/kustomization.yaml` next to the existing Daikin exporter. The standalone Prometheus instance in `observability` scrapes the exporter by static target, matching the Daikin pattern.

## Secret and IP handling

Runtime IP injected as `GOODWE_IP` into the pod via ExternalSecret:

```text
Vault key:  infra/home-exporters/goodwe-prometheus-exporter
Property:   GOODWE_IP
```

NetworkPolicy CIDR used by Flux variable substitution:

```text
Vault key:  infra/home-exporters/goodwe-prometheus-exporter
Property:   GOODWE_INVERTER_CIDR   (e.g. 192.168.x.y/32)
```

`GOODWE_IP` is synced to the `home-exporters` namespace as a Kubernetes Secret by the ExternalSecret in `goodwe-prometheus-exporter-externalsecret.yaml`.

`GOODWE_INVERTER_CIDR` is synced into the `flux-domain-vars` Secret (in `flux-system`) via `infra/flux-substitution/flux-substitution-externalsecret.yaml`. The root Flux Kustomization at `clusters/k8s-homelab` has `postBuild.substituteFrom` referencing `flux-domain-vars`, so `${GOODWE_INVERTER_CIDR}` is substituted into the NetworkPolicy manifest before it is applied to the cluster. The real CIDR is never committed to Git.

## Network access

The exporter requires:

- **Ingress** from the `observability` namespace to TCP/9100 for Prometheus scraping.
- **Egress** to `${GOODWE_INVERTER_CIDR}` UDP/8899 for the GoodWe local API.

DNS egress is intentionally omitted because the inverter address is provided as a raw IP via `GOODWE_IP`.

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
