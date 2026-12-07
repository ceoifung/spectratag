import { GRID, RGB, cssColor } from "./layout";

export function rasterMarker(
  modules: string[][],
  modulePx: number,
  quiet: number,
): { width: number; height: number; rgb: Uint8Array } {
  const span = GRID + 2 * quiet;
  const width = span * modulePx;
  const height = span * modulePx;
  const rgb = new Uint8Array(width * height * 3);
  rgb.fill(255);
  for (let r = 0; r < GRID; r++) {
    for (let c = 0; c < GRID; c++) {
      const [red, green, blue] = RGB[modules[r][c]];
      const y0 = (quiet + r) * modulePx;
      const x0 = (quiet + c) * modulePx;
      for (let y = y0; y < y0 + modulePx; y++) {
        let offset = (y * width + x0) * 3;
        for (let x = 0; x < modulePx; x++) {
          rgb[offset] = red;
          rgb[offset + 1] = green;
          rgb[offset + 2] = blue;
          offset += 3;
        }
      }
    }
  }
  return { width, height, rgb };
}

function paintModules(
  ctx: CanvasRenderingContext2D,
  modules: string[][],
  modulePx: number,
  quiet: number,
  originX: number,
  originY: number,
) {
  const span = GRID + 2 * quiet;
  ctx.fillStyle = cssColor("white");
  ctx.fillRect(originX, originY, span * modulePx, span * modulePx);
  for (let r = 0; r < GRID; r++) {
    for (let c = 0; c < GRID; c++) {
      ctx.fillStyle = cssColor(modules[r][c]);
      ctx.fillRect(
        originX + (quiet + c) * modulePx,
        originY + (quiet + r) * modulePx,
        modulePx,
        modulePx,
      );
    }
  }
}

export function drawMarker(
  modules: string[][],
  modulePx: number,
  quiet: number,
): HTMLCanvasElement {
  const span = GRID + 2 * quiet;
  const canvas = document.createElement("canvas");
  canvas.width = span * modulePx;
  canvas.height = span * modulePx;
  const ctx = canvas.getContext("2d");
  if (!ctx) throw new Error("无法创建画布");
  ctx.imageSmoothingEnabled = false;
  paintModules(ctx, modules, modulePx, quiet, 0, 0);
  return canvas;
}

export function drawSheet(
  markers: Array<{ payload: number; modules: string[][] }>,
  modulePx: number,
  quiet: number,
  columns: number,
  labels: boolean,
): HTMLCanvasElement {
  const span = GRID + 2 * quiet;
  const markerSize = span * modulePx;
  const labelH = labels ? 42 : 0;
  const pad = Math.max(12, Math.floor(modulePx / 2));
  const rows = Math.ceil(markers.length / columns);
  const canvas = document.createElement("canvas");
  canvas.width = columns * markerSize + (columns + 1) * pad;
  canvas.height = rows * (markerSize + labelH) + (rows + 1) * pad;
  const ctx = canvas.getContext("2d");
  if (!ctx) throw new Error("无法创建画布");
  ctx.imageSmoothingEnabled = false;
  ctx.fillStyle = "rgb(242 242 242)";
  ctx.fillRect(0, 0, canvas.width, canvas.height);
  ctx.fillStyle = "rgb(20 20 20)";
  ctx.font = "600 18px sans-serif";
  ctx.textBaseline = "top";
  markers.forEach((marker, index) => {
    const row = Math.floor(index / columns);
    const col = index % columns;
    const x = pad + col * (markerSize + pad);
    const y = pad + row * (markerSize + labelH + pad);
    paintModules(ctx, marker.modules, modulePx, quiet, x, y);
    if (labels) ctx.fillText(`ID ${marker.payload}`, x, y + markerSize + 8);
  });
  return canvas;
}

export function canvasToBlob(canvas: HTMLCanvasElement): Promise<Blob> {
  return new Promise((resolve, reject) => {
    canvas.toBlob((blob) => {
      if (blob) resolve(blob);
      else reject(new Error("无法导出 PNG"));
    }, "image/png");
  });
}
