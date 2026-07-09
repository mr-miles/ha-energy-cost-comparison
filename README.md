# HA Energy Cost Dashboard

Two custom Lovelace cards and a companion Home Assistant integration that show **energy cost (£/$/€) over time** — the same data as the built-in Energy Dashboard but with money on the axis instead of kWh.

## Cards

### `energy-cost-graph-card`
A bar chart of energy cost per period. When placed on the Energy Dashboard it syncs with the dashboard's native date picker automatically; the card's own date controls hide in that context.

### `energy-cost-compare-card`
A line chart comparing today's cumulative cost from midnight against the historical average for the same weekday over the last N weeks. Includes a standard-deviation band and a live "now" marker.

---

## Prerequisites

- Home Assistant **2022.12** or later (requires the `change` field in recorder statistics)
- Energy configured in **Settings → Energy** with at least one grid tariff that produces `stat_cost` statistics

---

## Installation

### Integration (required for the compare card)

The compare card offloads its historical fetch to a custom WebSocket command — this integration provides that command.

**Via HACS:**

1. HACS → Integrations → ⋮ → **Custom repositories**
2. URL: `https://github.com/mr-miles/ha-energy-cost-comparison` · Category: **Integration**
3. Install **Energy Cost Compare** and restart HA
4. Add to `configuration.yaml`:
   ```yaml
   energy_cost_compare:
   ```
5. Restart HA again

**Manually:**

Copy `custom_components/energy_cost_compare/` to your HA config directory and follow steps 4–5 above.

---

### Graph card

**Via HACS:**

1. HACS → Frontend → ⋮ → **Custom repositories**
2. URL: `https://github.com/mr-miles/ha-energy-cost-comparison` · Category: **Lovelace**
3. Install **Energy Cost Graph Card** — HACS registers the resource automatically

**Manually:**

Copy `energy-cost-graph-card.js` to `/config/www/` and add a Lovelace resource pointing to `/local/energy-cost-graph-card.js` (type: JavaScript module).

---

### Compare card

Copy `energy-cost-compare-card.js` to `/config/www/` and register `/local/energy-cost-compare-card.js` as a Lovelace resource.

---

## Card configuration

```yaml
type: custom:energy-cost-graph-card
title: Energy Cost   # optional — defaults to "Energy Cost"
period: day          # day | week | month | year  (default: day)
```

```yaml
type: custom:energy-cost-compare-card
title: Cost vs Average   # optional — defaults to "Energy Cost — Today vs Average"
weeks: 5                 # weeks of history to average, 1–12  (default: 5)
```

---

## Development

```bash
pip install pytest
pytest
```
