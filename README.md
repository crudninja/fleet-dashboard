# Fleet Dashboard

A self-contained fleet status dashboard built from `fleet_status.csv` — a snapshot of GPS tracking devices across Australia.

Open **`fleet_dashboard.html`** in any browser, or regenerate it:

```bash
python3 fleet_dashboard.py
```

### Publish to GitHub

```bash
gh auth login          # one-time, opens browser
./publish.sh           # creates public repo and pushes
```

Override the repo name: `./publish.sh my-fleet-dashboard`

## What's included

| File | Description |
|------|-------------|
| `fleet_dashboard.py` | Generator script (Python standard library only) |
| `fleet_dashboard.html` | Single-file dashboard (map, device list, summary) |
| `fleet_status.csv` | Source data (provided for the challenge) |

## Dashboard features

1. **Summary** — device counts by status (active, idle, offline, low battery)
2. **Map** — SVG map with markers colour-coded by status
3. **Device list** — status, battery, relative last seen, and location

---

## My Approach

### How I used AI to complete this task

I used Cursor’s AI agent as a pair programmer: I pasted the challenge requirements and CSV sample, then iterated on a single Python script that reads the CSV and emits one HTML file. The agent proposed the overall layout (summary cards, SVG map, sortable-style table), handled edge cases in the dirty data (missing GPS, invalid coordinates, battery outliers, future timestamps), and kept everything within the “stdlib only / no external files” constraints. I reviewed the generated logic—especially reference-time calculation for “last seen” and which rows are excluded from the map—before treating the output as submission-ready.

### What colour/status logic I chose and why

| Status | Colour | Why |
|--------|--------|-----|
| **active** | Green (`#16a34a`) | Moving or reporting normally — “healthy / go”. |
| **idle** | Amber (`#ca8a04`) | Online but not active — visible but not urgent. |
| **offline** | Slate (`#64748b`) | No reliable contact — de-emphasised but still listed. |
| **low_battery** | Red (`#dc2626`) | Needs action soon — highest urgency after safety issues. |
| **maintenance** | Purple (`#7c3aed`) | Present in the CSV (e.g. TRK032) — distinct from idle/offline so workshops aren’t misread as “parked”. |

Invalid or missing battery values are styled in red; devices without plottable GPS show a small **no map** hint in the table so managers don’t assume a vehicle is missing when coordinates are bad.

### One thing I would add if this were a real product

**Live refresh with alerting** — poll an API (or WebSocket) on an interval, update the map and counts without a manual re-run, and push notifications when status changes matter (e.g. offline → active is fine; active → offline or low_battery in a geofence is not). The static HTML proves the UX; production would need server time, auth, and rules-driven alerts fleet managers can trust.

---

## Challenge brief (original)

<details>
<summary>Original SolidGPS task description</summary>

Write a Python script that reads `fleet_status.csv` and produces `fleet_dashboard.html` with:

- A map — devices at GPS locations, colour-coded by status
- A device list — status, battery, how long ago last seen
- A summary — counts per status

Rules: Python standard library only; one script → one HTML file; runs in under 30 seconds; HTML is self-contained (no external files).

</details>
