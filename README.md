# Unified Flow Plot Viewer

A static browser app for loading FCS/CSV flow cytometry data and plotting it interactively.

## Features

- Dynamic FCS/CSV upload in the browser
- General scatter plotting view
- Multiple Comparison view with configurable gate, X marker, and Y marker channels
- Optional automatic singlet filtering
- Adjustable axis max sliders
- Point color controls
- Scatter, heatmap, contour, and histogram graph modes
- PNG export

## Run Locally

Serve the project folder with any static file server, then open:

```text
unified_viewer/index.html
```

For example:

```bash
python -m http.server 8888
```

Then visit:

```text
http://127.0.0.1:8888/unified_viewer/index.html
```
