"use strict";

// Hand-written SVG charts: thin lines, labels at the line ends, light gridlines.
// Text goes in as text only; the numbers come from the server (api/charts).

const SVG = "http://www.w3.org/2000/svg";
const COLOURS = ["#16498c", "#b4532a", "#4d7c3a"];
const WIDTH = 1100;

function svg(tag, attributes = {}, text) {
  const node = document.createElementNS(SVG, tag);
  for (const [name, value] of Object.entries(attributes)) node.setAttribute(name, value);
  if (text !== undefined) node.textContent = String(text).replace(/\b(NaN|undefined)\b/g, "—");
  return node;
}

// A round top for the axis, and four gridlines up to it.
function scale(highest) {
  const power = 10 ** Math.floor(Math.log10(Math.max(highest, 1) / 4));
  const step = [1, 2, 2.5, 5, 10].map((m) => m * power).find((s) => s * 4 >= highest);
  return { top: step * 4, ticks: [0, 1, 2, 3, 4].map((i) => i * step) };
}

/* series: [{name, points: [[x, y]]}]; limits: [{value, label, below}];
   ticks: [[x, text]]; a line breaks where x jumps by more than `gap`. */
function lineChart({ series, limits = [], ticks, unit, label, gap = 1 }) {
  const height = 380, left = 48, right = 200, top = 24, bottom = 34;
  const xs = series.flatMap((s) => s.points.map((p) => p[0]));
  const first = Math.min(...xs), last = Math.max(...xs);
  const y = scale(Math.max(...series.flatMap((s) => s.points.map((p) => p[1])), ...limits.map((l) => l.value)) * 1.05);
  const px = (x) => left + ((x - first) / (last - first || 1)) * (WIDTH - left - right);
  const py = (v) => height - bottom - (v / y.top) * (height - top - bottom);
  const chart = svg("svg", { viewBox: `0 0 ${WIDTH} ${height}`, role: "img", "aria-label": label, class: "plot" });
  for (const tick of y.ticks) {
    chart.append(svg("line", { x1: left, x2: WIDTH - right, y1: py(tick), y2: py(tick), class: "grid" }),
      svg("text", { x: left - 8, y: py(tick) + 5, "text-anchor": "end", class: "tick" }, number(tick)));
  }
  chart.append(svg("text", { x: 0, y: 12, class: "tick" }, unit));
  for (const [x, text] of ticks) {
    chart.append(svg("text", { x: px(x), y: height - 8, "text-anchor": "middle", class: "tick" }, text));
  }
  for (const limit of limits) {
    chart.append(svg("line", { x1: left, x2: WIDTH - right, y1: py(limit.value), y2: py(limit.value), class: "limit" }),
      svg("text", { x: left + 6, y: py(limit.value) + (limit.below ? 17 : -6), class: "limit-label" }, limit.label));
  }
  const ends = [];
  series.forEach((s, i) => {
    const colour = COLOURS[i % COLOURS.length];
    let path = "";
    s.points.forEach(([x, v], j) => {
      path += `${j && x - s.points[j - 1][0] <= gap ? "L" : "M"}${px(x).toFixed(1)} ${py(v).toFixed(1)}`;
    });
    chart.append(svg("path", { d: path, stroke: colour, class: "series" }));
    for (const [x, v] of s.points) {
      const dot = svg("circle", { cx: px(x), cy: py(v), r: 2.5, fill: colour });
      dot.append(svg("title", {}, `${s.name}: ${number(v)} ${unit}`));
      chart.append(dot);
    }
    const [x, v] = s.points[s.points.length - 1];
    ends.push({ x: px(x), y: py(v), text: s.name, colour });
  });
  // Labels at the line ends, pushed apart where two would overlap.
  ends.sort((a, b) => a.y - b.y).forEach((end, i) => {
    if (i && end.y - ends[i - 1].y < 20) end.y = ends[i - 1].y + 20;
    chart.append(svg("text", { x: end.x + 10, y: end.y + 5, fill: end.colour, class: "end" }, end.text));
  });
  return chart;
}

/* rows: [{name, value, text}] as horizontal bars. */
function barChart(rows, label) {
  const row = 34, left = 330, right = 170;
  const top = Math.max(...rows.map((r) => r.value), 1);
  const chart = svg("svg", { viewBox: `0 0 ${WIDTH} ${rows.length * row}`, role: "img", "aria-label": label, class: "plot" });
  rows.forEach((r, i) => {
    const length = (r.value / top) * (WIDTH - left - right);
    chart.append(
      svg("text", { x: left - 10, y: i * row + 22, "text-anchor": "end", class: "name" }, r.name),
      svg("rect", { x: left, y: i * row + 7, width: length, height: 20, rx: 3, fill: COLOURS[0] }),
      svg("text", { x: left + length + 8, y: i * row + 22, class: "end" }, r.text),
    );
  });
  return chart;
}
