from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

from make_fcs_plots import read_fcs


MARKERS = {
    "CD11c": "FL1-A",
    "CD86": "FL2-A",
    "CD80": "FL6-A",
}

CONTROL_FILE_ALIASES = {
    "unstained": ["Unstained Tu.fcs", "unstained.fcs"],
    "CD11c single stain": ["11c tu.fcs", "11c.fcs"],
    "CD80 single stain": ["80 tu.fcs", "80.fcs"],
    "CD86 single stain": ["86 tu.fcs", "86.fcs"],
}


def percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    values = sorted(v for v in values if math.isfinite(v))
    if not values:
        return 0.0
    pos = (len(values) - 1) * pct / 100
    low = math.floor(pos)
    high = math.ceil(pos)
    if low == high:
        return values[low]
    return values[low] + (values[high] - values[low]) * (pos - low)


def channel_index(dataset: dict, channel_name: str) -> int:
    for channel in dataset["channels"]:
        if channel["name"] == channel_name:
            return int(channel["index"])
    raise ValueError(f"{dataset['name']} does not contain {channel_name}")


def find_fcs(input_dir: Path, aliases: list[str]) -> Path:
    available = {path.name.lower(): path for path in input_dir.glob("*.fcs")}
    for alias in aliases:
        match = available.get(alias.lower())
        if match:
            return match
    raise FileNotFoundError(
        f"Could not find any of {', '.join(aliases)} in {input_dir}"
    )


def log_value(value: float) -> float:
    return math.log10(max(0.0, value) + 1.0)


def marker_values(dataset: dict) -> dict[str, list[float]]:
    indexes = {marker: channel_index(dataset, channel) for marker, channel in MARKERS.items()}
    return {
        marker: [log_value(row[index]) for row in dataset["data"]]
        for marker, index in indexes.items()
    }


def build_dataset(input_dir: Path) -> dict:
    unstained = read_fcs(find_fcs(input_dir, CONTROL_FILE_ALIASES["unstained"]))
    controls = {
        name: read_fcs(find_fcs(input_dir, aliases))
        for name, aliases in CONTROL_FILE_ALIASES.items()
        if name != "unstained"
    }
    groups = [read_fcs(input_dir / f"{i}.fcs") for i in range(1, 7)]

    unstained_values = marker_values(unstained)
    thresholds = {
        marker: percentile(values, 99)
        for marker, values in unstained_values.items()
    }

    packed_groups = []
    for group in groups:
        values = marker_values(group)
        events = [
            [values["CD11c"][i], values["CD80"][i], values["CD86"][i]]
            for i in range(group["events"])
        ]
        packed_groups.append(
            {
                "name": group["name"],
                "events": group["events"],
                "date": group.get("date", ""),
                "values": events,
            }
        )

    control_summary = {}
    for name, control in controls.items():
        available = {channel["name"] for channel in control["channels"]}
        channel = next((ch for ch in MARKERS.values() if ch in available), None)
        if channel:
            idx = channel_index(control, channel)
            vals = [log_value(row[idx]) for row in control["data"]]
            control_summary[name] = {
                "channel": channel,
                "median": percentile(vals, 50),
                "p99": percentile(vals, 99),
                "events": control["events"],
            }

    return {
        "markers": MARKERS,
        "thresholds": thresholds,
        "groups": packed_groups,
        "controls": control_summary,
        "unstained": {
            "name": unstained["name"],
            "events": unstained["events"],
            "threshold_percentile": 99,
        },
    }


def write_viewer(output_dir: Path, payload: dict) -> None:
    output_dir.mkdir(exist_ok=True)
    data_script = "window.MATURATION_DATA = " + json.dumps(payload, separators=(",", ":")) + ";\n"
    (output_dir / "maturation_data.js").write_text(
        data_script,
        encoding="utf-8",
    )
    (output_dir / "index.html").write_text(HTML, encoding="utf-8")
    standalone = HTML.replace(
        '<script src="maturation_data.js"></script>',
        f"<script>\n{data_script}</script>",
    )
    (output_dir / "standalone.html").write_text(standalone, encoding="utf-8")


HTML = r"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>CD80 vs CD86 Maturation</title>
  <style>
    :root {
      font-family: Arial, Helvetica, sans-serif;
      color: #172033;
      background: #ffffff;
      --line: #d7dde8;
      --muted: #667085;
      --soft: #f5f7fa;
      --cd: #0f766e;
      --quad: #b42318;
    }
    * { box-sizing: border-box; }
    body { margin: 0; }
    .app { min-height: 100vh; display: grid; grid-template-columns: 300px 1fr; }
    aside { padding: 18px; background: var(--soft); border-right: 1px solid var(--line); }
    main { padding: 18px; min-width: 0; }
    h1 { margin: 0 0 14px; font-size: 20px; line-height: 1.2; }
    h2 { margin: 0; font-size: 15px; }
    label { display: block; margin: 14px 0 6px; color: #344054; font-size: 12px; font-weight: 700; }
    input[type="range"] { width: 100%; }
    input[type="color"] { width: 100%; }
    input[type="color"] {
      height: 38px;
      border: 1px solid var(--line);
      border-radius: 6px;
      background: white;
      padding: 4px;
    }
    .row { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }
    .value { font-variant-numeric: tabular-nums; color: var(--muted); font-size: 12px; }
    .checks { display: grid; gap: 8px; margin-top: 14px; font-size: 13px; }
    .checks label { margin: 0; display: flex; align-items: center; gap: 8px; font-weight: 500; color: #172033; }
    .meta { margin-top: 16px; padding-top: 12px; border-top: 1px solid var(--line); font-size: 13px; line-height: 1.45; color: var(--muted); }
    .grid { display: grid; grid-template-columns: repeat(3, minmax(260px, 1fr)); gap: 14px; }
    .panel { border: 1px solid var(--line); border-radius: 8px; overflow: hidden; background: white; }
    .panel-head { display: flex; align-items: start; justify-content: space-between; gap: 8px; padding: 10px 12px; border-bottom: 1px solid var(--line); }
    .stats { color: var(--muted); font-size: 12px; line-height: 1.45; text-align: right; min-width: 168px; }
    .quad-stats { display: grid; grid-template-columns: 1fr 1fr; gap: 2px 10px; margin-top: 4px; color: #344054; }
    .quad-stats span { white-space: nowrap; }
    canvas { width: 100%; height: 310px; display: block; }
    button {
      margin-top: 16px;
      width: 100%;
      border: 1px solid #115e59;
      border-radius: 6px;
      background: var(--cd);
      color: white;
      padding: 9px 12px;
      font-weight: 700;
      cursor: pointer;
    }
    button:hover { background: #115e59; }
    .legend { display: flex; flex-wrap: wrap; gap: 10px; margin-bottom: 12px; color: var(--muted); font-size: 12px; }
    .dot { display: inline-block; width: 10px; height: 10px; border-radius: 999px; background: var(--cd); margin-right: 5px; }
    .line { display: inline-block; width: 18px; height: 2px; background: var(--quad); margin: 0 5px 3px 0; }
    @media (max-width: 980px) {
      .app { grid-template-columns: 1fr; }
      aside { border-right: 0; border-bottom: 1px solid var(--line); }
      .grid { grid-template-columns: 1fr; }
    }
  </style>
</head>
<body>
  <div class="app">
    <aside>
      <h1>CD80 vs CD86 Maturation</h1>

      <label for="cd11cGate">CD11c+ gate</label>
      <input id="cd11cGate" type="range" min="0" max="7" step="0.01">
      <div class="value" id="cd11cValue"></div>

      <label for="cd80Gate">CD80+ quadrant</label>
      <input id="cd80Gate" type="range" min="0" max="7" step="0.01">
      <div class="value" id="cd80Value"></div>

      <label for="cd86Gate">CD86+ quadrant</label>
      <input id="cd86Gate" type="range" min="0" max="7" step="0.01">
      <div class="value" id="cd86Value"></div>

      <div class="row">
        <div>
          <label for="xMax">CD80 max</label>
          <input id="xMax" type="range">
          <div class="value" id="xMaxValue"></div>
        </div>
        <div>
          <label for="yMax">CD86 max</label>
          <input id="yMax" type="range">
          <div class="value" id="yMaxValue"></div>
        </div>
      </div>

      <label for="pointColor">Point color</label>
      <input id="pointColor" type="color" value="#0f766e">

      <div class="checks">
        <label><input id="gateCd11c" type="checkbox" checked> Show CD11c+ events only</label>
        <label><input id="quadrants" type="checkbox" checked> Show CD80/CD86 quadrants</label>
      </div>

      <button id="save">Save Combined PNG</button>

      <div class="meta" id="meta"></div>
    </aside>

    <main>
      <div class="legend">
        <span><span class="dot"></span>events</span>
        <span><span class="line"></span>positivity gate from unstained p99</span>
        <span>Axes are log10(signal + 1)</span>
      </div>
      <div class="grid" id="grid"></div>
    </main>
  </div>

  <script src="maturation_data.js"></script>
  <script>
    const payload = window.MATURATION_DATA;
    const grid = document.getElementById("grid");
    const gateCd11c = document.getElementById("gateCd11c");
    const quadrants = document.getElementById("quadrants");
    const cd11cGate = document.getElementById("cd11cGate");
    const cd80Gate = document.getElementById("cd80Gate");
    const cd86Gate = document.getElementById("cd86Gate");
    const xMax = document.getElementById("xMax");
    const yMax = document.getElementById("yMax");
    const xMaxValue = document.getElementById("xMaxValue");
    const yMaxValue = document.getElementById("yMaxValue");
    const pointColor = document.getElementById("pointColor");
    const cd11cValue = document.getElementById("cd11cValue");
    const cd80Value = document.getElementById("cd80Value");
    const cd86Value = document.getElementById("cd86Value");
    const meta = document.getElementById("meta");

    cd11cGate.value = payload.thresholds.CD11c.toFixed(2);
    cd80Gate.value = payload.thresholds.CD80.toFixed(2);
    cd86Gate.value = payload.thresholds.CD86.toFixed(2);

    payload.groups.forEach((group, idx) => {
      const panel = document.createElement("section");
      panel.className = "panel";
      panel.innerHTML = `
        <div class="panel-head">
          <h2>Group ${idx + 1}</h2>
          <div class="stats" id="stats-${idx}"></div>
        </div>
        <canvas id="plot-${idx}"></canvas>
      `;
      grid.appendChild(panel);
    });

    function allVisibleEvents() {
      const cGate = Number(cd11cGate.value);
      return payload.groups.flatMap(g => g.values.filter(v => !gateCd11c.checked || v[0] >= cGate));
    }

    function autoBounds() {
      const visible = allVisibleEvents();
      const xs = visible.map(v => v[1]);
      const ys = visible.map(v => v[2]);
      const pad = 0.12;
      return {
        minX: Math.min(...xs) - pad,
        maxX: Math.max(...xs) + pad,
        minY: Math.min(...ys) - pad,
        maxY: Math.max(...ys) + pad
      };
    }

    function configureAxisSliders() {
      const b = autoBounds();
      const xSpan = Math.max(0.01, b.maxX - b.minX);
      const ySpan = Math.max(0.01, b.maxY - b.minY);
      xMax.min = String(b.minX + xSpan * 0.05);
      xMax.max = String(b.maxX);
      xMax.step = String(xSpan / 300);
      xMax.value = String(b.maxX);
      yMax.min = String(b.minY + ySpan * 0.05);
      yMax.max = String(b.maxY);
      yMax.step = String(ySpan / 300);
      yMax.value = String(b.maxY);
      updateAxisValueLabels();
    }

    function updateAxisValueLabels() {
      xMaxValue.textContent = Number(xMax.value).toFixed(2);
      yMaxValue.textContent = Number(yMax.value).toFixed(2);
    }

    function computeBounds() {
      const b = autoBounds();
      const minX = b.minX;
      const minY = b.minY;
      let maxX = b.maxX;
      let maxY = b.maxY;
      const requestedXMax = Number(xMax.value);
      const requestedYMax = Number(yMax.value);
      if (Number.isFinite(requestedXMax) && requestedXMax > minX) maxX = requestedXMax;
      if (Number.isFinite(requestedYMax) && requestedYMax > minY) maxY = requestedYMax;
      return {
        minX,
        maxX,
        minY,
        maxY
      };
    }

    function hexToRgb(hex) {
      const clean = hex.replace("#", "");
      const num = parseInt(clean.length === 3 ? clean.split("").map(c => c + c).join("") : clean, 16);
      return {r: (num >> 16) & 255, g: (num >> 8) & 255, b: num & 255};
    }

    function renderPanel(targetCtx, w, h, group, bounds) {
      const margin = {left: 54, right: 18, top: 16, bottom: 46};
      const pw = w - margin.left - margin.right;
      const ph = h - margin.top - margin.bottom;
      const xGate = Number(cd80Gate.value);
      const yGate = Number(cd86Gate.value);
      const cGate = Number(cd11cGate.value);
      const events = group.values.filter(v => !gateCd11c.checked || v[0] >= cGate);

      const sx = v => margin.left + ((v - bounds.minX) / (bounds.maxX - bounds.minX)) * pw;
      const sy = v => margin.top + ph - ((v - bounds.minY) / (bounds.maxY - bounds.minY)) * ph;

      targetCtx.fillStyle = "#ffffff";
      targetCtx.fillRect(0, 0, w, h);

      targetCtx.save();
      targetCtx.strokeStyle = "#eef1f5";
      targetCtx.lineWidth = 0.75;
      for (let i = 0; i <= 4; i++) {
        const xVal = bounds.minX + (bounds.maxX - bounds.minX) * i / 4;
        const x = sx(xVal);
        targetCtx.beginPath(); targetCtx.moveTo(x, margin.top); targetCtx.lineTo(x, margin.top + ph); targetCtx.stroke();
      }
      for (let i = 0; i <= 4; i++) {
        const yVal = bounds.minY + (bounds.maxY - bounds.minY) * i / 4;
        const y = sy(yVal);
        targetCtx.beginPath(); targetCtx.moveTo(margin.left, y); targetCtx.lineTo(margin.left + pw, y); targetCtx.stroke();
      }
      targetCtx.restore();

      const bins = new Map();
      events.forEach(v => {
        const bx = Math.floor((sx(v[1]) - margin.left) / pw * 55);
        const by = Math.floor((sy(v[2]) - margin.top) / ph * 55);
        const key = `${bx},${by}`;
        bins.set(key, (bins.get(key) || 0) + 1);
      });
      const maxBin = Math.max(1, ...bins.values());
      const color = hexToRgb(pointColor.value);
      events.forEach(v => {
        const x = sx(v[1]);
        const y = sy(v[2]);
        if (x < margin.left || x > margin.left + pw || y < margin.top || y > margin.top + ph) return;
        const bx = Math.floor((x - margin.left) / pw * 55);
        const by = Math.floor((y - margin.top) / ph * 55);
        const dense = (bins.get(`${bx},${by}`) || 1) / maxBin;
        targetCtx.fillStyle = `rgba(${Math.round(color.r * (0.35 + 0.65 * dense))}, ${Math.round(color.g * (0.35 + 0.65 * dense))}, ${Math.round(color.b * (0.35 + 0.65 * dense))}, 0.58)`;
        targetCtx.beginPath();
        targetCtx.arc(x, y, 1.9, 0, Math.PI * 2);
        targetCtx.fill();
      });

      if (quadrants.checked) {
        targetCtx.strokeStyle = "#b42318";
        targetCtx.lineWidth = 1.75;
        targetCtx.setLineDash([5, 4]);
        targetCtx.beginPath(); targetCtx.moveTo(sx(xGate), margin.top); targetCtx.lineTo(sx(xGate), margin.top + ph); targetCtx.stroke();
        targetCtx.beginPath(); targetCtx.moveTo(margin.left, sy(yGate)); targetCtx.lineTo(margin.left + pw, sy(yGate)); targetCtx.stroke();
        targetCtx.setLineDash([]);
      }

      targetCtx.strokeStyle = "#172033";
      targetCtx.lineWidth = 1.5;
      targetCtx.strokeRect(margin.left, margin.top, pw, ph);

      const tickLen = 4;
      targetCtx.font = "11px Arial";
      targetCtx.fillStyle = "#172033";
      targetCtx.strokeStyle = "#172033";
      targetCtx.lineWidth = 1;
      targetCtx.textAlign = "center";
      targetCtx.textBaseline = "top";
      for (let i = 0; i <= 4; i++) {
        const xVal = bounds.minX + (bounds.maxX - bounds.minX) * i / 4;
        const x = sx(xVal);
        targetCtx.beginPath(); targetCtx.moveTo(x, margin.top + ph); targetCtx.lineTo(x, margin.top + ph + tickLen); targetCtx.stroke();
        targetCtx.fillText(xVal.toFixed(1), x, margin.top + ph + tickLen + 3);
      }
      targetCtx.textAlign = "right";
      targetCtx.textBaseline = "middle";
      for (let i = 0; i <= 4; i++) {
        const yVal = bounds.minY + (bounds.maxY - bounds.minY) * i / 4;
        const y = sy(yVal);
        targetCtx.beginPath(); targetCtx.moveTo(margin.left - tickLen, y); targetCtx.lineTo(margin.left, y); targetCtx.stroke();
        targetCtx.fillText(yVal.toFixed(1), margin.left - tickLen - 4, y);
      }

      targetCtx.fillStyle = "#172033";
      targetCtx.font = "bold 12px Arial";
      targetCtx.textAlign = "center";
      targetCtx.textBaseline = "middle";
      targetCtx.fillText("CD80 / FL6-A", margin.left + pw / 2, h - 14);
      targetCtx.save();
      targetCtx.translate(14, margin.top + ph / 2);
      targetCtx.rotate(-Math.PI / 2);
      targetCtx.fillText("CD86 / FL2-A", 0, 0);
      targetCtx.restore();
    }

    function drawPanel(group, idx, bounds) {
      const canvas = document.getElementById(`plot-${idx}`);
      const ctx = canvas.getContext("2d");
      const rect = canvas.getBoundingClientRect();
      const scale = window.devicePixelRatio || 1;
      canvas.width = Math.floor(rect.width * scale);
      canvas.height = Math.floor(rect.height * scale);
      ctx.setTransform(scale, 0, 0, scale, 0, 0);
      renderPanel(ctx, rect.width, rect.height, group, bounds);

      const cGate = Number(cd11cGate.value);
      const xGate = Number(cd80Gate.value);
      const yGate = Number(cd86Gate.value);
      const events = group.values.filter(v => !gateCd11c.checked || v[0] >= cGate);
      const total = group.values.length;
      const cd11cPositive = group.values.filter(v => v[0] >= cGate).length;
      const denomEvents = gateCd11c.checked ? events : group.values;
      const q1 = denomEvents.filter(v => v[1] < xGate && v[2] >= yGate).length;
      const q2 = denomEvents.filter(v => v[1] >= xGate && v[2] >= yGate).length;
      const q3 = denomEvents.filter(v => v[1] < xGate && v[2] < yGate).length;
      const q4 = denomEvents.filter(v => v[1] >= xGate && v[2] < yGate).length;
      const denom = Math.max(1, denomEvents.length);
      document.getElementById(`stats-${idx}`).innerHTML = `
        CD11c+: ${(cd11cPositive / total * 100).toFixed(1)}%<br>
        shown: ${denomEvents.length.toLocaleString()}<br>
        <div class="quad-stats">
          <span>CD80-CD86+: ${(q1 / denom * 100).toFixed(1)}%</span>
          <span>CD80+CD86+: ${(q2 / denom * 100).toFixed(1)}%</span>
          <span>CD80-CD86-: ${(q3 / denom * 100).toFixed(1)}%</span>
          <span>CD80+CD86-: ${(q4 / denom * 100).toFixed(1)}%</span>
        </div>
      `;
    }

    function draw() {
      updateAxisValueLabels();
      cd11cValue.textContent = Number(cd11cGate.value).toFixed(2);
      cd80Value.textContent = Number(cd80Gate.value).toFixed(2);
      cd86Value.textContent = Number(cd86Gate.value).toFixed(2);

      const bounds = computeBounds();
      payload.groups.forEach((group, idx) => drawPanel(group, idx, bounds));

      const controls = Object.entries(payload.controls)
        .map(([name, c]) => `${name}: ${c.channel}, median ${c.median.toFixed(2)}, p99 ${c.p99.toFixed(2)}`)
        .join("<br>");
      meta.innerHTML = `
        <strong>Marker mapping</strong><br>
        CD11c = ${payload.markers.CD11c}<br>
        CD80 = ${payload.markers.CD80}<br>
        CD86 = ${payload.markers.CD86}<br><br>
        Gates initialized from ${payload.unstained.name} p${payload.unstained.threshold_percentile}.<br><br>
        ${controls}
      `;
    }

    [cd11cGate, gateCd11c].forEach(el => el.addEventListener("input", () => { configureAxisSliders(); draw(); }));
    [cd80Gate, cd86Gate, xMax, yMax, pointColor, quadrants].forEach(el => el.addEventListener("input", draw));
    window.addEventListener("resize", draw);
    document.getElementById("save").addEventListener("click", () => {
      const EXPORT_SCALE = 3;
      const PANEL_W = 450;
      const PANEL_H = 360;
      const COL = 3;
      const ROWS = Math.ceil(payload.groups.length / COL);
      const MARGIN_X = 30;
      const TOP_H = 70;
      const COL_STEP = 480;
      const ROW_STEP = 430;
      const LABEL_H = 14;
      const cssW = MARGIN_X + COL * COL_STEP;
      const cssH = TOP_H + ROWS * ROW_STEP;

      const combined = document.createElement("canvas");
      combined.width = Math.round(cssW * EXPORT_SCALE);
      combined.height = Math.round(cssH * EXPORT_SCALE);
      const c = combined.getContext("2d");
      c.setTransform(EXPORT_SCALE, 0, 0, EXPORT_SCALE, 0, 0);
      c.fillStyle = "#ffffff";
      c.fillRect(0, 0, cssW, cssH);
      c.fillStyle = "#172033";
      c.font = "bold 24px Arial";
      c.textBaseline = "top";
      c.fillText("CD80 vs CD86 Maturation", MARGIN_X, 18);

      const bounds = computeBounds();
      payload.groups.forEach((group, idx) => {
        const panelX = MARGIN_X + (idx % COL) * COL_STEP;
        const panelY = TOP_H + Math.floor(idx / COL) * ROW_STEP;
        c.fillStyle = "#172033";
        c.font = "bold 14px Arial";
        c.textBaseline = "top";
        c.fillText(`Group ${idx + 1}`, panelX, panelY);

        const off = document.createElement("canvas");
        off.width = Math.round(PANEL_W * EXPORT_SCALE);
        off.height = Math.round(PANEL_H * EXPORT_SCALE);
        const offCtx = off.getContext("2d");
        offCtx.setTransform(EXPORT_SCALE, 0, 0, EXPORT_SCALE, 0, 0);
        renderPanel(offCtx, PANEL_W, PANEL_H, group, bounds);
        c.drawImage(off, panelX, panelY + LABEL_H, PANEL_W, PANEL_H);
      });

      const a = document.createElement("a");
      a.download = "cd80_cd86_maturation_groups_1_to_6.png";
      a.href = combined.toDataURL("image/png");
      a.click();
    });

    configureAxisSliders();
    draw();
  </script>
</body>
</html>
"""


def main() -> None:
    parser = argparse.ArgumentParser(description="Build CD80 vs CD86 maturation plots for groups 1-6.")
    parser.add_argument("--input", default=".", help="Folder containing .fcs files")
    parser.add_argument("--output", default="fcs_maturation", help="Output folder")
    args = parser.parse_args()

    payload = build_dataset(Path(args.input))
    write_viewer(Path(args.output), payload)
    print(f"Wrote {Path(args.output) / 'index.html'} for {len(payload['groups'])} experimental groups.")


if __name__ == "__main__":
    main()
