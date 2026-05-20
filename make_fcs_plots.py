from __future__ import annotations

import argparse
import json
import math
import struct
from pathlib import Path


def parse_header(raw: bytes) -> dict[str, int | str]:
    header = raw[:58].decode("ascii", errors="replace")
    return {
        "version": header[:6].strip(),
        "text_start": int(header[10:18].strip()),
        "text_end": int(header[18:26].strip()),
        "data_start": int(header[26:34].strip()),
        "data_end": int(header[34:42].strip()),
        "analysis_start": int(header[42:50].strip()),
        "analysis_end": int(header[50:58].strip()),
    }


def parse_text_segment(raw: bytes, start: int, end: int) -> dict[str, str]:
    text = raw[start : end + 1].decode("ascii", errors="replace")
    delimiter = text[0]
    parts = text.split(delimiter)
    metadata: dict[str, str] = {}
    for i in range(1, len(parts) - 1, 2):
        metadata[parts[i]] = parts[i + 1]
    return metadata


def channels_from_metadata(metadata: dict[str, str]) -> list[dict[str, str | int]]:
    par = int(metadata["$PAR"])
    channels = []
    for i in range(1, par + 1):
        name = metadata.get(f"$P{i}N", f"P{i}")
        stain = metadata.get(f"$P{i}S", name)
        display = metadata.get(f"P{i}DISPLAY", "LIN")
        channels.append(
            {
                "index": i - 1,
                "name": name,
                "label": stain if stain and stain != name else name,
                "display": display,
            }
        )
    return channels


def read_fcs(path: Path) -> dict:
    raw = path.read_bytes()
    header = parse_header(raw)
    metadata = parse_text_segment(raw, int(header["text_start"]), int(header["text_end"]))

    data_start = int(metadata.get("$BEGINDATA", header["data_start"]))
    data_end = int(metadata.get("$ENDDATA", header["data_end"]))
    par = int(metadata["$PAR"])
    total = int(metadata["$TOT"])
    datatype = metadata["$DATATYPE"]
    byte_order = metadata.get("$BYTEORD", "1,2,3,4")

    if datatype != "F":
        raise ValueError(f"{path.name}: only 32-bit float FCS data is supported, got {datatype!r}")
    if byte_order != "1,2,3,4":
        raise ValueError(f"{path.name}: only little-endian data is supported, got {byte_order!r}")

    data = raw[data_start : data_end + 1]
    expected = total * par * 4
    if len(data) < expected:
        raise ValueError(f"{path.name}: data segment is shorter than expected")

    values = struct.unpack(f"<{total * par}f", data[:expected])
    rows = [list(values[i : i + par]) for i in range(0, len(values), par)]
    channels = channels_from_metadata(metadata)

    return {
        "name": path.name,
        "version": header["version"],
        "events": total,
        "parameters": par,
        "date": metadata.get("$DATE", ""),
        "cytometer": metadata.get("$CYT", ""),
        "channels": channels,
        "data": rows,
        "ranges": summarize_ranges(rows, channels),
    }


def summarize_ranges(rows: list[list[float]], channels: list[dict[str, str | int]]) -> dict[str, dict[str, float]]:
    ranges: dict[str, dict[str, float]] = {}
    for channel in channels:
        idx = int(channel["index"])
        vals = [row[idx] for row in rows if math.isfinite(row[idx])]
        if vals:
            ranges[str(idx)] = {"min": min(vals), "max": max(vals)}
    return ranges


def write_viewer(out_dir: Path, datasets: list[dict]) -> None:
    out_dir.mkdir(exist_ok=True)
    (out_dir / "data.js").write_text(
        "window.FCS_DATA = " + json.dumps(datasets, separators=(",", ":")) + ";\n",
        encoding="utf-8",
    )
    (out_dir / "index.html").write_text(HTML, encoding="utf-8")


HTML = r"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>FCS Plot Viewer</title>
  <style>
    :root {
      color-scheme: light;
      font-family: Arial, Helvetica, sans-serif;
      --ink: #18212f;
      --muted: #667085;
      --line: #d8dde6;
      --panel: #f7f8fb;
      --accent: #0f766e;
      --accent-dark: #115e59;
      --bg: #ffffff;
    }
    * { box-sizing: border-box; }
    body { margin: 0; color: var(--ink); background: var(--bg); }
    .app { min-height: 100vh; display: grid; grid-template-columns: 320px 1fr; }
    aside { background: var(--panel); border-right: 1px solid var(--line); padding: 18px; overflow: auto; }
    main { padding: 18px; display: grid; grid-template-rows: auto 1fr auto; gap: 12px; min-width: 0; }
    h1 { margin: 0 0 14px; font-size: 20px; line-height: 1.2; }
    label { display: block; margin: 14px 0 6px; font-size: 12px; font-weight: 700; color: #344054; }
    select, input[type="range"], input[type="color"] { width: 100%; }
    select {
      appearance: none;
      border: 1px solid var(--line);
      border-radius: 6px;
      background: white;
      color: var(--ink);
      padding: 9px 10px;
      font-size: 14px;
    }
    .value { font-variant-numeric: tabular-nums; color: var(--muted); font-size: 12px; }
    input[type="color"] {
      height: 38px;
      border: 1px solid var(--line);
      border-radius: 6px;
      background: white;
      padding: 4px;
    }
    .row { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }
    .checks { display: grid; gap: 8px; margin-top: 12px; font-size: 13px; }
    .checks label { margin: 0; display: flex; gap: 8px; align-items: center; font-weight: 500; color: var(--ink); }
    .meta { margin-top: 16px; border-top: 1px solid var(--line); padding-top: 12px; color: var(--muted); font-size: 13px; line-height: 1.45; }
    .toolbar { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 10px; }
    .title { font-size: 18px; font-weight: 700; }
    .pill { border: 1px solid var(--line); border-radius: 999px; padding: 6px 10px; font-size: 12px; color: var(--muted); background: white; }
    .plot-wrap { position: relative; min-height: 460px; border: 1px solid var(--line); border-radius: 8px; overflow: hidden; background: white; }
    canvas { display: block; width: 100%; height: 100%; min-height: 460px; }
    .hint { color: var(--muted); font-size: 12px; }
    button {
      border: 1px solid var(--accent-dark);
      border-radius: 6px;
      background: var(--accent);
      color: white;
      padding: 9px 12px;
      font-weight: 700;
      cursor: pointer;
    }
    button:hover { background: var(--accent-dark); }
    @media (max-width: 820px) {
      .app { grid-template-columns: 1fr; }
      aside { border-right: 0; border-bottom: 1px solid var(--line); }
      .plot-wrap, canvas { min-height: 380px; }
    }
  </style>
</head>
<body>
  <div class="app">
    <aside>
      <h1>FCS Plot Viewer</h1>
      <label for="file">Sample</label>
      <select id="file"></select>

      <div class="row">
        <div>
          <label for="xAxis">X axis</label>
          <select id="xAxis"></select>
        </div>
        <div>
          <label for="yAxis">Y axis</label>
          <select id="yAxis"></select>
        </div>
      </div>

      <label for="pointSize">Point size</label>
      <input id="pointSize" type="range" min="1" max="5" value="2">

      <div class="row">
        <div>
          <label for="xMax">X max</label>
          <input id="xMax" type="range">
          <div class="value" id="xMaxValue"></div>
        </div>
        <div>
          <label for="yMax">Y max</label>
          <input id="yMax" type="range">
          <div class="value" id="yMaxValue"></div>
        </div>
      </div>

      <label for="pointColor">Point color</label>
      <input id="pointColor" type="color" value="#0f766e">

      <div class="checks">
        <label><input id="autoScale" type="checkbox" checked> Use channel display scale</label>
        <label><input id="density" type="checkbox" checked> Density coloring</label>
      </div>

      <div class="meta" id="meta"></div>
    </aside>

    <main>
      <div class="toolbar">
        <div class="title" id="plotTitle"></div>
        <button id="save">Save PNG</button>
      </div>
      <div class="plot-wrap">
        <canvas id="plot"></canvas>
      </div>
      <div class="hint">Tip: fluorescence channels marked LOG use log10(value + 1) when auto scale is on. FSC/SSC and Time remain linear.</div>
    </main>
  </div>

  <script src="data.js"></script>
  <script>
    const datasets = window.FCS_DATA;
    const fileSelect = document.getElementById("file");
    const xAxis = document.getElementById("xAxis");
    const yAxis = document.getElementById("yAxis");
    const autoScale = document.getElementById("autoScale");
    const density = document.getElementById("density");
    const pointSize = document.getElementById("pointSize");
    const xMax = document.getElementById("xMax");
    const yMax = document.getElementById("yMax");
    const xMaxValue = document.getElementById("xMaxValue");
    const yMaxValue = document.getElementById("yMaxValue");
    const pointColor = document.getElementById("pointColor");
    const meta = document.getElementById("meta");
    const title = document.getElementById("plotTitle");
    const canvas = document.getElementById("plot");
    const ctx = canvas.getContext("2d");

    datasets.forEach((d, i) => fileSelect.add(new Option(d.name, i)));

    function current() {
      return datasets[Number(fileSelect.value)];
    }

    function setAxes() {
      const d = current();
      const oldX = xAxis.value;
      const oldY = yAxis.value;
      xAxis.innerHTML = "";
      yAxis.innerHTML = "";
      d.channels.forEach((c) => {
        const label = `${c.name}${c.label !== c.name ? " / " + c.label : ""}`;
        xAxis.add(new Option(label, c.index));
        yAxis.add(new Option(label, c.index));
      });
      xAxis.value = d.channels.some(c => String(c.index) === oldX) ? oldX : "1";
      yAxis.value = d.channels.some(c => String(c.index) === oldY) ? oldY : "3";
      if (!d.channels.some(c => String(c.index) === xAxis.value)) xAxis.value = "0";
      if (!d.channels.some(c => String(c.index) === yAxis.value)) yAxis.value = String(Math.min(1, d.channels.length - 1));
    }

    function transform(value, channel) {
      if (!Number.isFinite(value)) return NaN;
      if (autoScale.checked && channel.display === "LOG") return Math.log10(Math.max(0, value) + 1);
      return value;
    }

    function niceTicks(min, max, count = 5) {
      if (min === max) return [min];
      const step = (max - min) / Math.max(1, count - 1);
      return Array.from({length: count}, (_, i) => min + step * i);
    }

    function hexToRgb(hex) {
      const clean = hex.replace("#", "");
      const num = parseInt(clean.length === 3 ? clean.split("").map(c => c + c).join("") : clean, 16);
      return {r: (num >> 16) & 255, g: (num >> 8) & 255, b: num & 255};
    }

    function autoBounds() {
      const d = current();
      const xi = Number(xAxis.value);
      const yi = Number(yAxis.value);
      const xc = d.channels[xi];
      const yc = d.channels[yi];
      const pts = d.data.map(row => [transform(row[xi], xc), transform(row[yi], yc)])
        .filter(p => Number.isFinite(p[0]) && Number.isFinite(p[1]));
      let minX = Math.min(...pts.map(p => p[0]));
      let maxX = Math.max(...pts.map(p => p[0]));
      let minY = Math.min(...pts.map(p => p[1]));
      let maxY = Math.max(...pts.map(p => p[1]));
      const padX = (maxX - minX || 1) * 0.04;
      const padY = (maxY - minY || 1) * 0.04;
      return {minX: minX - padX, maxX: maxX + padX, minY: minY - padY, maxY: maxY + padY};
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
      xMaxValue.textContent = Number(xMax.value).toPrecision(4);
      yMaxValue.textContent = Number(yMax.value).toPrecision(4);
    }

    function renderPlot(targetCtx, w, h) {
      const d = current();
      const xi = Number(xAxis.value);
      const yi = Number(yAxis.value);
      const xc = d.channels[xi];
      const yc = d.channels[yi];
      const margin = {left: 72, right: 22, top: 22, bottom: 62};
      const pw = w - margin.left - margin.right;
      const ph = h - margin.top - margin.bottom;

      const pts = d.data.map(row => [transform(row[xi], xc), transform(row[yi], yc)])
        .filter(p => Number.isFinite(p[0]) && Number.isFinite(p[1]));
      const bounds = autoBounds();
      let minX = bounds.minX;
      let maxX = bounds.maxX;
      let minY = bounds.minY;
      let maxY = bounds.maxY;
      const requestedXMax = Number(xMax.value);
      const requestedYMax = Number(yMax.value);
      if (Number.isFinite(requestedXMax) && requestedXMax > minX) maxX = requestedXMax;
      if (Number.isFinite(requestedYMax) && requestedYMax > minY) maxY = requestedYMax;

      const sx = v => margin.left + ((v - minX) / (maxX - minX)) * pw;
      const sy = v => margin.top + ph - ((v - minY) / (maxY - minY)) * ph;

      targetCtx.fillStyle = "#ffffff";
      targetCtx.fillRect(0, 0, w, h);

      targetCtx.save();
      targetCtx.strokeStyle = "#eef1f6";
      targetCtx.lineWidth = 0.75;
      niceTicks(minX, maxX).forEach(t => {
        const x = sx(t);
        targetCtx.beginPath(); targetCtx.moveTo(x, margin.top); targetCtx.lineTo(x, margin.top + ph); targetCtx.stroke();
      });
      niceTicks(minY, maxY).forEach(t => {
        const y = sy(t);
        targetCtx.beginPath(); targetCtx.moveTo(margin.left, y); targetCtx.lineTo(margin.left + pw, y); targetCtx.stroke();
      });
      targetCtx.restore();

      const bins = new Map();
      if (density.checked) {
        pts.forEach(([xv, yv]) => {
          const bx = Math.floor((sx(xv) - margin.left) / Math.max(1, pw) * 80);
          const by = Math.floor((sy(yv) - margin.top) / Math.max(1, ph) * 80);
          const k = `${bx},${by}`;
          bins.set(k, (bins.get(k) || 0) + 1);
        });
      }
      const maxBin = Math.max(1, ...bins.values());
      const radius = Number(pointSize.value);
      const color = hexToRgb(pointColor.value);
      pts.forEach(([xv, yv]) => {
        const x = sx(xv), y = sy(yv);
        if (x < margin.left || x > margin.left + pw || y < margin.top || y > margin.top + ph) return;
        if (density.checked) {
          const bx = Math.floor((x - margin.left) / Math.max(1, pw) * 80);
          const by = Math.floor((y - margin.top) / Math.max(1, ph) * 80);
          const v = (bins.get(`${bx},${by}`) || 1) / maxBin;
          targetCtx.fillStyle = `rgba(${Math.round(color.r * (0.35 + 0.65 * v))}, ${Math.round(color.g * (0.35 + 0.65 * v))}, ${Math.round(color.b * (0.35 + 0.65 * v))}, 0.58)`;
        } else {
          targetCtx.fillStyle = `rgba(${color.r}, ${color.g}, ${color.b}, 0.45)`;
        }
        targetCtx.beginPath();
        targetCtx.arc(x, y, radius, 0, Math.PI * 2);
        targetCtx.fill();
      });

      targetCtx.strokeStyle = "#18212f";
      targetCtx.lineWidth = 1.5;
      targetCtx.strokeRect(margin.left, margin.top, pw, ph);

      const tickLen = 5;
      targetCtx.font = "11px Arial";
      targetCtx.fillStyle = "#18212f";
      targetCtx.strokeStyle = "#18212f";
      targetCtx.lineWidth = 1;
      targetCtx.textAlign = "center";
      targetCtx.textBaseline = "top";
      niceTicks(minX, maxX).forEach(t => {
        const x = sx(t);
        targetCtx.beginPath(); targetCtx.moveTo(x, margin.top + ph); targetCtx.lineTo(x, margin.top + ph + tickLen); targetCtx.stroke();
        targetCtx.fillText(t.toPrecision(3), x, margin.top + ph + tickLen + 3);
      });
      targetCtx.textAlign = "right";
      targetCtx.textBaseline = "middle";
      niceTicks(minY, maxY).forEach(t => {
        const y = sy(t);
        targetCtx.beginPath(); targetCtx.moveTo(margin.left - tickLen, y); targetCtx.lineTo(margin.left, y); targetCtx.stroke();
        targetCtx.fillText(t.toPrecision(3), margin.left - tickLen - 4, y);
      });

      targetCtx.fillStyle = "#18212f";
      targetCtx.font = "bold 13px Arial";
      targetCtx.textAlign = "center";
      targetCtx.textBaseline = "middle";
      const xLabel = `${xc.name}${autoScale.checked && xc.display === "LOG" ? " (log10)" : ""}`;
      const yLabel = `${yc.name}${autoScale.checked && yc.display === "LOG" ? " (log10)" : ""}`;
      targetCtx.fillText(xLabel, margin.left + pw / 2, h - 14);
      targetCtx.save();
      targetCtx.translate(16, margin.top + ph / 2);
      targetCtx.rotate(-Math.PI / 2);
      targetCtx.fillText(yLabel, 0, 0);
      targetCtx.restore();
    }

    function draw() {
      updateAxisValueLabels();
      const d = current();
      const xi = Number(xAxis.value);
      const yi = Number(yAxis.value);
      const xc = d.channels[xi];
      const yc = d.channels[yi];
      const rect = canvas.getBoundingClientRect();
      const scale = window.devicePixelRatio || 1;
      canvas.width = Math.max(1, Math.floor(rect.width * scale));
      canvas.height = Math.max(1, Math.floor(rect.height * scale));
      ctx.setTransform(scale, 0, 0, scale, 0, 0);
      renderPlot(ctx, rect.width, rect.height);

      title.textContent = `${d.name}: ${xc.name} vs ${yc.name}`;
      meta.innerHTML = `
        <div><strong>${d.name}</strong></div>
        <div>${d.version} · ${d.events.toLocaleString()} events · ${d.parameters} parameters</div>
        <div>${d.cytometer || "Unknown cytometer"} ${d.date ? "· " + d.date : ""}</div>
      `;
    }

    fileSelect.addEventListener("change", () => { setAxes(); configureAxisSliders(); draw(); });
    [xAxis, yAxis, autoScale].forEach(el => el.addEventListener("input", () => { configureAxisSliders(); draw(); }));
    [density, pointSize, xMax, yMax, pointColor].forEach(el => el.addEventListener("input", draw));
    window.addEventListener("resize", draw);
    document.getElementById("save").addEventListener("click", () => {
      const d = current();
      const xi = Number(xAxis.value);
      const yi = Number(yAxis.value);
      const xc = d.channels[xi];
      const yc = d.channels[yi];
      const rect = canvas.getBoundingClientRect();
      const EXPORT_SCALE = 3;
      const off = document.createElement("canvas");
      off.width = Math.max(1, Math.floor(rect.width * EXPORT_SCALE));
      off.height = Math.max(1, Math.floor(rect.height * EXPORT_SCALE));
      const offCtx = off.getContext("2d");
      offCtx.setTransform(EXPORT_SCALE, 0, 0, EXPORT_SCALE, 0, 0);
      renderPlot(offCtx, rect.width, rect.height);
      const a = document.createElement("a");
      a.download = `${d.name.replace(/\.fcs$/i, "")}_${xc.name}_vs_${yc.name}.png`.replace(/[\\/:*?"<>|]/g, "_");
      a.href = off.toDataURL("image/png");
      a.click();
    });

    fileSelect.value = "0";
    setAxes();
    configureAxisSliders();
    draw();
  </script>
</body>
</html>
"""


def main() -> None:
    parser = argparse.ArgumentParser(description="Build a local interactive FCS plot viewer.")
    parser.add_argument("--input", default=".", help="Folder containing .fcs files")
    parser.add_argument("--output", default="fcs_plots", help="Output folder for the viewer")
    args = parser.parse_args()

    input_dir = Path(args.input)
    files = sorted(input_dir.glob("*.fcs"), key=lambda p: p.name.lower())
    if not files:
        raise SystemExit("No .fcs files found.")

    datasets = [read_fcs(path) for path in files]
    write_viewer(Path(args.output), datasets)
    print(f"Wrote {Path(args.output) / 'index.html'} with {len(datasets)} FCS files.")


if __name__ == "__main__":
    main()
