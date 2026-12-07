/** Geometry shared with the Python package. Keep the two copies in lockstep. */

export const GRID = 12;
export const CORE_ORIGIN = 2;
export const BLOCKS_PER_SIDE = 4;
export const CALIBRATION_BLOCK = 15;
export const N_SYMBOLS = 15;
export const N_DATA_SYMBOLS = 6;
export const PAYLOAD_MIN = 0;
export const PAYLOAD_MAX = 65535;
export const FORMAT_ID = "spectratag-v1";
export const CALIBRATION_BITS = [1, 0, 0, 1] as const;
export const TICK_PALETTE = ["red", "green", "blue", "yellow"] as const;

export const BEACON_AT: Record<string, string> = {
  "1,1": "green",
  "1,10": "yellow",
  "10,1": "cyan",
  "10,10": "magenta",
};

export const TICK_AT: ReadonlyArray<readonly [number, number]> = [
  [1, 4],
  [1, 7],
  [4, 10],
  [7, 10],
  [10, 7],
  [10, 4],
  [7, 1],
  [4, 1],
];

/** RGB, matching the Python BGR table after channel swap. */
export const RGB: Record<string, readonly [number, number, number]> = {
  white: [255, 255, 255],
  black: [18, 18, 18],
  red: [220, 24, 24],
  green: [24, 170, 24],
  blue: [24, 40, 220],
  yellow: [230, 210, 24],
  cyan: [24, 200, 220],
  magenta: [190, 24, 200],
};

export function cssColor(name: string): string {
  const [r, g, b] = RGB[name];
  return `rgb(${r} ${g} ${b})`;
}

export function blockOrigin(block: number): [number, number] {
  const br = Math.floor(block / BLOCKS_PER_SIDE);
  const bc = block % BLOCKS_PER_SIDE;
  return [CORE_ORIGIN + br * 2, CORE_ORIGIN + bc * 2];
}

export function borderCells(): Array<[number, number]> {
  const cells: Array<[number, number]> = [];
  for (let r = 0; r < GRID; r++) {
    for (let c = 0; c < GRID; c++) {
      if (Math.min(r, c, GRID - 1 - r, GRID - 1 - c) === 0) cells.push([r, c]);
    }
  }
  return cells;
}
