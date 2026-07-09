# Energy Cost Compare — HA Integration

A custom Home Assistant integration that exposes a single WebSocket command used by the [Energy Cost Cards](https://github.com/mr-miles/ha-energy-cost-comparison-frontend) to compute historical weekday cost averages server-side.

Instead of sending ~840 raw recorder rows to the browser, this integration queries the recorder, groups by weekday, and returns 24 averaged numbers plus a standard-deviation band.

---

## Prerequisites

- Home Assistant **2022.12** or later
- Energy configured in **Settings → Energy** with at least one grid tariff that generates `stat_cost` statistics

---

## Installation

### Via HACS

1. HACS → ⋮ → **Custom repositories**
2. URL: `https://github.com/mr-miles/ha-energy-cost-comparison` · Category: **Integration** → Add
3. Find **Energy Cost Compare** → **Download**
4. Restart HA
5. **Settings → Integrations → Add Integration** → search "Energy Cost Compare" → **Submit**

No `configuration.yaml` changes needed.

### Manually

1. Copy `custom_components/energy_cost_compare/` to your HA config directory
2. Restart HA
3. **Settings → Integrations → Add Integration** → search "Energy Cost Compare" → **Submit**

---

## WebSocket command

```
energy_cost_compare/weekday_average
```

| Field | Type | Default | Description |
|-------|------|---------|-------------|
| `weeks` | int | `5` | Weeks of history to average (1–12) |
| `weekday` | int | today | JS weekday (0 = Sun … 6 = Sat). Omit to use the server's current weekday. |

Response:

```json
{
  "avg":       [0.12, 0.31, "..."],
  "std_dev":   [0.02, 0.05, "..."],
  "day_count": 5
}
```

---

## Development

```bash
pip install pytest
pytest
```
