// 轻量级纯 SVG 图表（无第三方依赖，离线可用）。

// 折线/面积图：学习时长趋势
export function lineChart(points, { color = "#3a4ddb", height = 200 } = {}) {
  const W = 640, H = height, padL = 36, padR = 14, padT = 16, padB = 26;
  const innerW = W - padL - padR, innerH = H - padT - padB;
  const vals = points.map((p) => p.minutes);
  const max = Math.max(10, ...vals);
  const n = points.length;
  const x = (i) => padL + (n <= 1 ? innerW / 2 : (i / (n - 1)) * innerW);
  const y = (v) => padT + innerH - (v / max) * innerH;

  const line = points.map((p, i) => `${i === 0 ? "M" : "L"}${x(i).toFixed(1)},${y(p.minutes).toFixed(1)}`).join(" ");
  const area = `${line} L${x(n - 1).toFixed(1)},${(padT + innerH).toFixed(1)} L${x(0).toFixed(1)},${(padT + innerH).toFixed(1)} Z`;

  // y 轴网格（3 条）
  let grid = "";
  for (let g = 0; g <= 3; g++) {
    const gy = padT + (g / 3) * innerH;
    const gv = Math.round(max - (g / 3) * max);
    grid += `<line x1="${padL}" y1="${gy}" x2="${W - padR}" y2="${gy}" stroke="#e4e7ef" stroke-width="1"/>`;
    grid += `<text x="${padL - 6}" y="${gy + 3.5}" text-anchor="end" font-size="10" fill="#8b94ad">${gv}</text>`;
  }
  // x 轴标签（稀疏）
  let xl = "";
  const step = Math.ceil(n / 7);
  points.forEach((p, i) => {
    if (i % step === 0 || i === n - 1) {
      xl += `<text x="${x(i)}" y="${H - 8}" text-anchor="middle" font-size="10" fill="#8b94ad">${p.date}</text>`;
    }
  });
  const dots = points.map((p, i) => `<circle cx="${x(i).toFixed(1)}" cy="${y(p.minutes).toFixed(1)}" r="2.6" fill="${color}"/>`).join("");

  return `<svg viewBox="0 0 ${W} ${H}" width="100%" preserveAspectRatio="xMidYMid meet" role="img">
    <defs><linearGradient id="lg" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="${color}" stop-opacity="0.22"/>
      <stop offset="100%" stop-color="${color}" stop-opacity="0"/>
    </linearGradient></defs>
    ${grid}
    <path d="${area}" fill="url(#lg)"/>
    <path d="${line}" fill="none" stroke="${color}" stroke-width="2.4" stroke-linejoin="round" stroke-linecap="round"/>
    ${dots}
  </svg>`;
}

// 环形图：错题类型分布
const PALETTE = ["#3a4ddb", "#0fb5a6", "#d98a16", "#d9456b", "#6979f0"];

export function donut(items) {
  const total = items.reduce((s, i) => s + i.value, 0);
  if (total === 0) return "";
  const cx = 90, cy = 90, r = 64, sw = 26;
  const C = 2 * Math.PI * r;
  let offset = 0;
  const segs = items.map((it, idx) => {
    const frac = it.value / total;
    const len = frac * C;
    const seg = `<circle cx="${cx}" cy="${cy}" r="${r}" fill="none" stroke="${PALETTE[idx % PALETTE.length]}"
      stroke-width="${sw}" stroke-dasharray="${len.toFixed(2)} ${(C - len).toFixed(2)}"
      stroke-dashoffset="${(-offset).toFixed(2)}" transform="rotate(-90 ${cx} ${cy})" stroke-linecap="butt"/>`;
    offset += len;
    return seg;
  }).join("");
  return `<svg viewBox="0 0 180 180" width="180" height="180">
    <circle cx="${cx}" cy="${cy}" r="${r}" fill="none" stroke="#eef0f5" stroke-width="${sw}"/>
    ${segs}
    <text x="${cx}" y="${cy - 4}" text-anchor="middle" font-size="30" font-weight="800" fill="#1a2238">${total}</text>
    <text x="${cx}" y="${cy + 16}" text-anchor="middle" font-size="12" fill="#8b94ad">道错题</text>
  </svg>`;
}

export function paletteColor(i) { return PALETTE[i % PALETTE.length]; }
