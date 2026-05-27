#!/usr/bin/env python3
"""Read fleet_status.csv and write a self-contained fleet_dashboard.html."""

from __future__ import annotations

import csv
import html
from datetime import datetime, timedelta
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
CSV_PATH = SCRIPT_DIR / "fleet_status.csv"
HTML_PATH = SCRIPT_DIR / "fleet_dashboard.html"

STATUS_COLORS = {
    "active": "#16a34a",
    "idle": "#ca8a04",
    "offline": "#64748b",
    "low_battery": "#dc2626",
    "maintenance": "#7c3aed",
}

SUMMARY_STATUSES = ("active", "idle", "offline", "low_battery")

LAST_SEEN_FMT = "%Y-%m-%d %H:%M:%S"
MAP_WIDTH = 720
MAP_HEIGHT = 520
MAP_PADDING = 36


def parse_float(value: str) -> float | None:
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def parse_last_seen(value: str) -> datetime | None:
    text = (value or "").strip()
    if not text:
        return None
    try:
        return datetime.strptime(text, LAST_SEEN_FMT)
    except ValueError:
        return None


def format_battery(raw: str) -> tuple[str, str | None]:
    """Return (display label, css class suffix or None)."""
    text = (raw or "").strip()
    if not text:
        return "—", "missing"
    try:
        pct = int(float(text))
    except ValueError:
        return html.escape(text), "invalid"
    if pct < 0 or pct > 100:
        return f"{pct}%", "invalid"
    return f"{pct}%", None


def humanize_delta(seconds: int) -> str:
    if seconds < 0:
        return "in the future"
    if seconds < 60:
        return "just now" if seconds < 10 else f"{seconds}s ago"
    minutes, _ = divmod(seconds, 60)
    if minutes < 60:
        return f"{minutes}m ago"
    hours, minutes = divmod(minutes, 60)
    if hours < 24:
        return f"{hours}h {minutes}m ago" if minutes else f"{hours}h ago"
    days, hours = divmod(hours, 24)
    if days < 7:
        return f"{days}d {hours}h ago" if hours else f"{days}d ago"
    weeks, days = divmod(days, 7)
    if weeks < 5:
        return f"{weeks}w {days}d ago" if days else f"{weeks}w ago"
    months, days = divmod(days, 30)
    return f"{months}mo ago" if days < 15 else f"{months}mo {days}d ago"


def status_label(status: str) -> str:
    return status.replace("_", " ").title() if status else "Unknown"


def load_devices() -> list[dict]:
    devices: list[dict] = []
    with CSV_PATH.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            device_id = (row.get("device_id") or "").strip()
            if not device_id:
                continue
            lat = parse_float(row.get("lat", ""))
            lon = parse_float(row.get("lon", ""))
            last_seen = parse_last_seen(row.get("last_seen", ""))
            status = (row.get("status") or "unknown").strip().lower()
            battery_display, battery_class = format_battery(row.get("battery_pct", ""))
            name = (row.get("name") or "").strip() or device_id
            location = (row.get("location") or "").strip()

            map_valid = (
                lat is not None
                and lon is not None
                and -90 <= lat <= 90
                and -180 <= lon <= 180
            )

            devices.append(
                {
                    "device_id": device_id,
                    "name": name,
                    "status": status,
                    "status_label": status_label(status),
                    "color": STATUS_COLORS.get(status, "#475569"),
                    "battery_display": battery_display,
                    "battery_class": battery_class,
                    "lat": lat,
                    "lon": lon,
                    "map_valid": map_valid,
                    "last_seen": last_seen,
                    "last_seen_raw": (row.get("last_seen") or "").strip(),
                    "location": location,
                }
            )
    return devices


def reference_time(devices: list[dict]) -> datetime:
    """Latest plausible ping; ignores far-future device clock errors."""
    seen = sorted(d["last_seen"] for d in devices if d["last_seen"])
    if not seen:
        return datetime.now()
    median_ts = seen[len(seen) // 2]
    window_end = median_ts + timedelta(days=3)
    plausible = [t for t in seen if t <= window_end]
    return max(plausible) if plausible else seen[-1]


def enrich_devices(devices: list[dict], ref: datetime) -> None:
    for device in devices:
        last = device["last_seen"]
        if last:
            delta = int((ref - last).total_seconds())
            device["ago"] = humanize_delta(delta)
            device["ago_sort"] = delta
        else:
            device["ago"] = "unknown"
            device["ago_sort"] = 10**9


def project(
    lat: float,
    lon: float,
    bounds: tuple[float, float, float, float],
) -> tuple[float, float]:
    min_lat, max_lat, min_lon, max_lon = bounds
    lat_span = max_lat - min_lat or 1.0
    lon_span = max_lon - min_lon or 1.0
    inner_w = MAP_WIDTH - 2 * MAP_PADDING
    inner_h = MAP_HEIGHT - 2 * MAP_PADDING
    x = MAP_PADDING + (lon - min_lon) / lon_span * inner_w
    y = MAP_PADDING + (max_lat - lat) / lat_span * inner_h
    return round(x, 1), round(y, 1)


def map_bounds(devices: list[dict]) -> tuple[float, float, float, float]:
    lats = [d["lat"] for d in devices if d["map_valid"]]
    lons = [d["lon"] for d in devices if d["map_valid"]]
    if not lats:
        return (-44.0, -10.0, 113.0, 154.0)
    min_lat, max_lat = min(lats), max(lats)
    min_lon, max_lon = min(lons), max(lons)
    pad_lat = max((max_lat - min_lat) * 0.12, 0.5)
    pad_lon = max((max_lon - min_lon) * 0.12, 0.5)
    return (
        min_lat - pad_lat,
        max_lat + pad_lat,
        min_lon - pad_lon,
        max_lon + pad_lon,
    )


def build_map_markers(devices: list[dict], bounds: tuple[float, float, float, float]) -> str:
    parts: list[str] = []
    for device in devices:
        if not device["map_valid"]:
            continue
        x, y = project(device["lat"], device["lon"], bounds)
        color = device["color"]
        label = html.escape(device["name"])
        sid = html.escape(device["device_id"])
        status = html.escape(device["status_label"])
        loc = html.escape(device["location"] or "—")
        parts.append(
            f'<g class="marker" data-id="{sid}" tabindex="0" role="img" '
            f'aria-label="{label}, {status}">'
            f'<circle cx="{x}" cy="{y}" r="9" fill="{color}" stroke="#fff" '
            f'stroke-width="2"/>'
            f'<title>{sid} — {label}\n{status} · {loc}</title>'
            f"</g>"
        )
    return "\n".join(parts)


def build_summary(devices: list[dict]) -> str:
    counts = {key: 0 for key in SUMMARY_STATUSES}
    other: dict[str, int] = {}
    for device in devices:
        status = device["status"]
        if status in counts:
            counts[status] += 1
        else:
            other[status] = other.get(status, 0) + 1

    cards = []
    labels = {
        "active": "Active",
        "idle": "Idle",
        "offline": "Offline",
        "low_battery": "Low battery",
    }
    for key in SUMMARY_STATUSES:
        cards.append(
            f'<div class="summary-card" style="--accent:{STATUS_COLORS[key]}">'
            f'<span class="summary-count">{counts[key]}</span>'
            f'<span class="summary-label">{labels[key]}</span>'
            f"</div>"
        )
    extra = ""
    if other:
        bits = ", ".join(f"{html.escape(k)}: {v}" for k, v in sorted(other.items()))
        extra = f'<p class="summary-extra">Also: {bits}</p>'
    return "\n".join(cards) + extra


def build_device_rows(devices: list[dict]) -> str:
    sorted_devices = sorted(
        devices,
        key=lambda d: (d["status"], d["ago_sort"], d["device_id"]),
    )
    rows = []
    for device in sorted_devices:
        status = device["status"]
        badge_style = f"background:{device['color']}"
        battery_class = device["battery_class"] or ""
        battery_cls = f" battery-{battery_class}" if battery_class else ""
        map_note = ""
        if not device["map_valid"]:
            map_note = ' <span class="map-skip" title="Invalid or missing GPS">no map</span>'
        rows.append(
            "<tr>"
            f'<td class="mono">{html.escape(device["device_id"])}</td>'
            f"<td>{html.escape(device['name'])}{map_note}</td>"
            f'<td><span class="badge" style="{badge_style}">'
            f"{html.escape(device['status_label'])}</span></td>"
            f'<td class="battery{battery_cls}">{device["battery_display"]}</td>'
            f"<td>{html.escape(device['ago'])}</td>"
            f"<td>{html.escape(device['location'] or '—')}</td>"
            "</tr>"
        )
    return "\n".join(rows)


def build_legend() -> str:
    items = list(SUMMARY_STATUSES) + ["maintenance"]
    parts = []
    for key in items:
        if key not in STATUS_COLORS:
            continue
        parts.append(
            f'<span class="legend-item"><span class="swatch" style="background:'
            f'{STATUS_COLORS[key]}"></span>{status_label(key)}</span>'
        )
    return "\n".join(parts)


def render_html(devices: list[dict], ref: datetime) -> str:
    bounds = map_bounds(devices)
    markers = build_map_markers(devices, bounds)
    summary = build_summary(devices)
    rows = build_device_rows(devices)
    legend = build_legend()
    ref_label = ref.strftime("%d %b %Y, %H:%M")
    total = len(devices)
    on_map = sum(1 for d in devices if d["map_valid"])

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Fleet Dashboard</title>
<style>
:root {{
  --bg: #0f172a;
  --panel: #1e293b;
  --text: #f1f5f9;
  --muted: #94a3b8;
  --border: #334155;
  --table-stripe: #172033;
}}
* {{ box-sizing: border-box; }}
body {{
  margin: 0;
  font-family: system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;
  background: var(--bg);
  color: var(--text);
  line-height: 1.5;
}}
header {{
  padding: 1.25rem 1.5rem;
  border-bottom: 1px solid var(--border);
  background: linear-gradient(180deg, #1e293b 0%, var(--bg) 100%);
}}
header h1 {{ margin: 0 0 0.25rem; font-size: 1.5rem; font-weight: 700; }}
header p {{ margin: 0; color: var(--muted); font-size: 0.9rem; }}
main {{
  max-width: 1200px;
  margin: 0 auto;
  padding: 1.25rem 1.5rem 2rem;
  display: grid;
  gap: 1.25rem;
}}
.panel {{
  background: var(--panel);
  border: 1px solid var(--border);
  border-radius: 10px;
  padding: 1rem 1.25rem;
}}
.panel h2 {{
  margin: 0 0 0.75rem;
  font-size: 1rem;
  font-weight: 600;
  color: var(--muted);
  text-transform: uppercase;
  letter-spacing: 0.04em;
}}
.summary-grid {{
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(120px, 1fr));
  gap: 0.75rem;
}}
.summary-card {{
  background: var(--bg);
  border-radius: 8px;
  padding: 0.75rem 1rem;
  border-left: 4px solid var(--accent);
}}
.summary-count {{
  display: block;
  font-size: 2rem;
  font-weight: 700;
  line-height: 1.1;
}}
.summary-label {{ color: var(--muted); font-size: 0.85rem; }}
.summary-extra {{ margin: 0.75rem 0 0; font-size: 0.85rem; color: var(--muted); }}
.layout {{
  display: grid;
  grid-template-columns: 1fr;
  gap: 1.25rem;
}}
@media (min-width: 900px) {{
  .layout {{ grid-template-columns: minmax(280px, 1fr) minmax(0, 1.4fr); }}
}}
#map-wrap {{
  background: #0c4a6e22;
  border-radius: 8px;
  overflow: hidden;
}}
#fleet-map {{
  display: block;
  width: 100%;
  height: auto;
  background: #0c1929;
}}
#fleet-map .coast {{
  fill: #1e3a5f;
  stroke: #38bdf8;
  stroke-width: 1.2;
  opacity: 0.35;
}}
.marker {{ cursor: pointer; }}
.marker:hover circle, .marker:focus circle {{
  stroke-width: 3;
  filter: drop-shadow(0 0 4px #fff8);
}}
.map-legend {{
  display: flex;
  flex-wrap: wrap;
  gap: 0.75rem 1rem;
  margin-top: 0.75rem;
  font-size: 0.8rem;
  color: var(--muted);
}}
.legend-item {{ display: inline-flex; align-items: center; gap: 0.35rem; }}
.swatch {{
  width: 10px;
  height: 10px;
  border-radius: 50%;
  border: 1px solid #fff4;
}}
.table-wrap {{ overflow-x: auto; }}
table {{
  width: 100%;
  border-collapse: collapse;
  font-size: 0.875rem;
}}
th, td {{
  padding: 0.5rem 0.65rem;
  text-align: left;
  border-bottom: 1px solid var(--border);
}}
th {{
  color: var(--muted);
  font-weight: 600;
  font-size: 0.75rem;
  text-transform: uppercase;
  letter-spacing: 0.03em;
}}
tbody tr:nth-child(even) {{ background: var(--table-stripe); }}
.mono {{ font-family: ui-monospace, monospace; font-size: 0.8rem; }}
.badge {{
  display: inline-block;
  padding: 0.15rem 0.5rem;
  border-radius: 999px;
  font-size: 0.75rem;
  font-weight: 600;
  color: #fff;
}}
.battery-invalid {{ color: #f87171; font-weight: 600; }}
.battery-missing {{ color: var(--muted); }}
.map-skip {{
  font-size: 0.7rem;
  color: #fbbf24;
  margin-left: 0.25rem;
}}
.map-meta {{ font-size: 0.8rem; color: var(--muted); margin: 0 0 0.5rem; }}
</style>
</head>
<body>
<header>
  <h1>Fleet Dashboard</h1>
  <p>{total} devices · {on_map} on map · relative times from latest ping ({ref_label})</p>
</header>
<main>
  <section class="panel" aria-label="Status summary">
    <h2>Summary</h2>
    <div class="summary-grid">{summary}</div>
  </section>
  <div class="layout">
    <section class="panel" aria-label="Fleet map">
      <h2>Map</h2>
      <p class="map-meta">Colour = status · Australia view</p>
      <div id="map-wrap">
        <svg id="fleet-map" viewBox="0 0 {MAP_WIDTH} {MAP_HEIGHT}" role="img"
             aria-label="Fleet device locations across Australia">
          <rect width="100%" height="100%" fill="#0c1929"/>
          <ellipse class="coast" cx="{MAP_WIDTH/2}" cy="{MAP_HEIGHT/2 + 20}"
                   rx="{MAP_WIDTH/2 - 50}" ry="{MAP_HEIGHT/2 - 40}"/>
          {markers}
        </svg>
      </div>
      <div class="map-legend">{legend}</div>
    </section>
    <section class="panel" aria-label="Device list">
      <h2>Devices</h2>
      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>ID</th>
              <th>Name</th>
              <th>Status</th>
              <th>Battery</th>
              <th>Last seen</th>
              <th>Location</th>
            </tr>
          </thead>
          <tbody>{rows}</tbody>
        </table>
      </div>
    </section>
  </div>
</main>
<script>
(function() {{
  var markers = document.querySelectorAll('.marker');
  var rows = document.querySelectorAll('tbody tr');
  var byId = {{}};
  rows.forEach(function(row) {{
    var id = row.querySelector('.mono');
    if (id) byId[id.textContent.trim()] = row;
  }});
  function highlight(id, on) {{
    var row = byId[id];
    if (row) row.style.outline = on ? '2px solid #38bdf8' : '';
  }}
  markers.forEach(function(g) {{
    var id = g.getAttribute('data-id');
    g.addEventListener('mouseenter', function() {{ highlight(id, true); }});
    g.addEventListener('mouseleave', function() {{ highlight(id, false); }});
    g.addEventListener('focus', function() {{ highlight(id, true); }});
    g.addEventListener('blur', function() {{ highlight(id, false); }});
  }});
}})();
</script>
</body>
</html>
"""


def main() -> None:
    if not CSV_PATH.is_file():
        raise SystemExit(f"Missing input file: {CSV_PATH}")
    devices = load_devices()
    ref = reference_time(devices)
    enrich_devices(devices, ref)
    content = render_html(devices, ref)
    HTML_PATH.write_text(content, encoding="utf-8")
    print(f"Wrote {HTML_PATH} ({len(devices)} devices)")


if __name__ == "__main__":
    main()
