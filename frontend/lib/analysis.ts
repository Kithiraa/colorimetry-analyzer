import { BoundingBox, Indicator } from "@/types/annotation";

export type Reading = { rgb: [number, number, number]; hex: string; value: number; low: number; high: number; unit: "pH" | "ppm" };
export interface ConcentrationEstimator {
  estimate(indicator: Indicator, rgb: [number, number, number]): Pick<Reading, "value" | "low" | "high" | "unit">;
}

// Demo references. Replace this estimator with a calibrated model or API later.
const references: Record<Indicator, { value: number; rgb: [number, number, number] }[]> = {
  ph: [[4, 220, 90, 85], [5, 236, 146, 91], [6, 240, 192, 91], [7, 168, 194, 110], [8, 89, 171, 153], [9, 77, 139, 185], [10, 115, 105, 165]].map(([value, ...rgb]) => ({ value, rgb: rgb as [number, number, number] })),
  chlorine: [[0, 246, 238, 228], [10, 241, 209, 213], [50, 232, 166, 185], [100, 218, 125, 160], [150, 204, 102, 147], [200, 190, 79, 135]].map(([value, ...rgb]) => ({ value, rgb: rgb as [number, number, number] })),
  hardness: [[0, 115, 140, 183], [25, 110, 128, 175], [50, 109, 119, 165], [75, 116, 109, 158], [125, 127, 100, 151], [200, 141, 91, 145], [250, 157, 83, 141], [400, 179, 75, 136], [500, 195, 70, 132]].map(([value, ...rgb]) => ({ value, rgb: rgb as [number, number, number] })),
};

export const demoEstimator: ConcentrationEstimator = {
  estimate(indicator, rgb) {
    const brightness = (rgb[0] + rgb[1] + rgb[2]) / 3;
    const score = (target: [number, number, number]) => {
      const mean = (target[0] + target[1] + target[2]) / 3;
      return target.reduce((sum, channel, i) => sum + ((channel - mean) - (rgb[i] - brightness)) ** 2, 0);
    };
    const ranked = [...references[indicator]].sort((a, b) => score(a.rgb) - score(b.rgb));
    return { value: ranked[0].value, low: Math.min(ranked[0].value, ranked[1].value), high: Math.max(ranked[0].value, ranked[1].value), unit: indicator === "ph" ? "pH" : "ppm" };
  },
};

export function sampleBox(image: HTMLImageElement, box: BoundingBox, indicator: Indicator, estimator = demoEstimator): Reading | null {
  const canvas = document.createElement("canvas");
  canvas.width = image.naturalWidth; canvas.height = image.naturalHeight;
  const context = canvas.getContext("2d", { willReadFrequently: true });
  if (!context) return null;
  context.drawImage(image, 0, 0);
  const x = Math.max(0, Math.floor(box.x + box.width * 0.25));
  const y = Math.max(0, Math.floor(box.y + box.height * 0.25));
  const width = Math.min(canvas.width - x, Math.floor(box.width * 0.5));
  const height = Math.min(canvas.height - y, Math.floor(box.height * 0.5));
  if (width < 1 || height < 1) return null;
  const data = context.getImageData(x, y, width, height).data;
  const channels: number[][] = [[], [], []];
  const fallback: number[][] = [[], [], []];
  for (let i = 0; i < data.length; i += 4) {
    if (data[i + 3] < 128) continue;
    const max = Math.max(data[i], data[i + 1], data[i + 2]);
    const min = Math.min(data[i], data[i + 1], data[i + 2]);
    for (let c = 0; c < 3; c++) {
      fallback[c].push(data[i + c]);
      const coloured = max > 55 && (max - min) / max > 0.1;
      // Hardness pads are blue/purple/pink: blue stays above green.
      // Yellow tape is red/green-heavy and is excluded even when saturated.
      const expectedHue = indicator !== "hardness" || data[i + 2] > data[i + 1] * 1.06;
      if (coloured && expectedHue) channels[c].push(data[i + c]);
    }
  }
  if (!fallback[0].length) return null;
  // The central half rejects tape at the strip edges. A pale chlorine control
  // falls back to all central pixels; hardness refuses a tape-only region.
  if (indicator === "hardness" && channels[0].length < fallback[0].length * 0.08) return null;
  const samples = channels[0].length > fallback[0].length * 0.08 ? channels : fallback;
  const rgb = samples.map(channel => {
    channel.sort((a, b) => a - b);
    return channel[Math.floor(channel.length / 2)];
  }) as [number, number, number];
  return { rgb, hex: `#${rgb.map(value => value.toString(16).padStart(2, "0")).join("")}`, ...estimator.estimate(indicator, rgb) };
}

export function detectColourBoxes(image: HTMLImageElement, sensitivity = 50, indicator: Indicator = "hardness"): BoundingBox[] {
  const ratio = Math.min(1, 900 / Math.max(image.naturalWidth, image.naturalHeight));
  const canvas = document.createElement("canvas");
  canvas.width = Math.max(1, Math.round(image.naturalWidth * ratio));
  canvas.height = Math.max(1, Math.round(image.naturalHeight * ratio));
  const context = canvas.getContext("2d", { willReadFrequently: true });
  if (!context) return [];
  context.drawImage(image, 0, 0, canvas.width, canvas.height);
  const { data } = context.getImageData(0, 0, canvas.width, canvas.height);
  const w = canvas.width, h = canvas.height;
  const mask = new Uint8Array(w * h);
  for (let p = 0; p < mask.length; p++) {
    const i = p * 4, r = data[i], g = data[i + 1], b = data[i + 2];
    const max = Math.max(r, g, b), min = Math.min(r, g, b);
    const saturation = max ? (max - min) / max : 0;
    const threshold = 0.27 - sensitivity * 0.0022;
    const stripColour = indicator === "hardness" ? b > g * 1.06 : !(g > b * 1.15 && r > b * 1.2);
    mask[p] = saturation > threshold && max > 65 && min > 36 && stripColour && !(r > g * 1.3 && r > b * 1.3 && g < 105) ? 1 : 0;
  }
  const visited = new Uint8Array(mask.length), results: BoundingBox[] = [];
  const minArea = Math.max(35, w * h * 0.00006);
  for (let p = 0; p < mask.length; p++) {
    if (!mask[p] || visited[p]) continue;
    const queue = [p]; visited[p] = 1;
    let left = w, top = h, right = 0, bottom = 0, area = 0;
    for (let q = 0; q < queue.length; q++) {
      const index = queue[q], x = index % w, y = Math.floor(index / w);
      left = Math.min(left, x); right = Math.max(right, x);
      top = Math.min(top, y); bottom = Math.max(bottom, y); area++;
      for (const next of [index - 1, index + 1, index - w, index + w]) {
        if (next < 0 || next >= mask.length || visited[next] || !mask[next]) continue;
        if (Math.abs((next % w) - x) + Math.abs(Math.floor(next / w) - y) !== 1) continue;
        visited[next] = 1; queue.push(next);
      }
    }
    const bw = right - left + 1, bh = bottom - top + 1;
    if (area < minArea || bw < 7 || bh < 7 || bw > w * 0.45 || bh > h * 0.45 || area / (bw * bh) < 0.26) continue;
    results.push({ id: crypto.randomUUID(), x: left / ratio, y: top / ratio, width: bw / ratio, height: bh / ratio, source: "detected" });
  }
  return results.sort((a, b) => a.y - b.y || a.x - b.x).slice(0, 40);
}
