/**
 * Browser port of the Python generator.
 * The seed never leaves the page: every hash runs in crypto.subtle.
 */

import {
  BEACON_AT,
  CALIBRATION_BITS,
  CALIBRATION_BLOCK,
  FORMAT_ID,
  GRID,
  N_SYMBOLS,
  PAYLOAD_MAX,
  PAYLOAD_MIN,
  TICK_AT,
  TICK_PALETTE,
  blockOrigin,
  borderCells,
} from "./layout";
import { rsEncode } from "./rs";

export class MarkerError extends Error {}

export function checkPayload(payload: number): void {
  if (!Number.isInteger(payload) || payload < PAYLOAD_MIN || payload > PAYLOAD_MAX) {
    throw new MarkerError("任务号要是 0 到 65535 之间的整数");
  }
}

export function checkSeed(seed: string): void {
  if (typeof seed !== "string" || seed.length === 0) {
    throw new MarkerError("先填写种子");
  }
}

function crc8(data: Uint8Array): number {
  let crc = 0;
  for (const byte of data) {
    crc ^= byte;
    for (let bit = 0; bit < 8; bit++) {
      crc = crc & 0x80 ? ((crc << 1) & 0xff) ^ 0x07 : (crc << 1) & 0xff;
    }
  }
  return crc;
}

function dataNibbles(payload: number): number[] {
  const body = new Uint8Array([(payload >> 8) & 0xff, payload & 0xff]);
  const prefixed = new Uint8Array([0x53, 0x54, 0x31, body[0], body[1]]); // b"ST1" + body
  const raw = [body[0], body[1], crc8(prefixed)];
  const nibbles: number[] = [];
  for (const byte of raw) {
    nibbles.push(byte >> 4, byte & 0x0f);
  }
  return nibbles;
}

async function sha256(bytes: Uint8Array): Promise<Uint8Array> {
  const digest = await crypto.subtle.digest("SHA-256", bytes.slice());
  return new Uint8Array(digest);
}

async function stream(seed: string, label: string, nbytes: number): Promise<Uint8Array> {
  const chunks: Uint8Array[] = [];
  let total = 0;
  let counter = 0;
  const enc = new TextEncoder();
  while (total < nbytes) {
    const block = await sha256(enc.encode(`${FORMAT_ID}|${label}|${counter}|${seed}`));
    chunks.push(block);
    total += block.length;
    counter++;
  }
  const out = new Uint8Array(nbytes);
  let offset = 0;
  for (const chunk of chunks) {
    const take = Math.min(chunk.length, nbytes - offset);
    out.set(chunk.subarray(0, take), offset);
    offset += take;
  }
  return out;
}

function permutation(n: number, data: Uint8Array): number[] {
  const idx = Array.from({ length: n }, (_, i) => i);
  let offset = 0;
  for (let i = n - 1; i > 0; i--) {
    const span = i + 1;
    const choice = ((data[offset] << 8) | data[offset + 1]) % span;
    offset += 2;
    const swap = idx[i];
    idx[i] = idx[choice];
    idx[choice] = swap;
  }
  return idx;
}

export type KeyMaterial = {
  perm: number[];
  masks: number[];
  rots: number[];
  mirrors: number[];
  palette: string[];
};

const keyCache = new Map<string, Promise<KeyMaterial>>();

export function deriveKey(seed: string): Promise<KeyMaterial> {
  checkSeed(seed);
  const cached = keyCache.get(seed);
  if (cached) return cached;
  const pending = (async () => {
    const perm = permutation(N_SYMBOLS, await stream(seed, "perm", (N_SYMBOLS - 1) * 2));
    const maskBytes = await stream(seed, "mask", N_SYMBOLS);
    const rotBytes = await stream(seed, "rot", N_SYMBOLS);
    const mirrorBytes = await stream(seed, "mirror", N_SYMBOLS);
    const order = permutation(4, await stream(seed, "palette", 6));
    return {
      perm,
      masks: Array.from(maskBytes, (b) => b & 0x0f),
      rots: Array.from(rotBytes, (b) => b % 4),
      mirrors: Array.from(mirrorBytes, (b) => b & 1),
      palette: order.map((i) => TICK_PALETTE[i]),
    };
  })();
  keyCache.set(seed, pending);
  return pending;
}

function rotateCw(bits: number[]): number[] {
  const [b0, b1, b2, b3] = bits;
  return [b2, b0, b3, b1];
}

function mirrorH(bits: number[]): number[] {
  const [b0, b1, b2, b3] = bits;
  return [b1, b0, b3, b2];
}

function applyTransform(bits: number[], rot: number, mirror: number): number[] {
  let out = bits.slice();
  if (mirror) out = mirrorH(out);
  for (let i = 0; i < rot % 4; i++) out = rotateCw(out);
  return out;
}

function nibbleToBits(nibble: number): number[] {
  return [3, 2, 1, 0].map((shift) => (nibble >> shift) & 1);
}

function writeBlock(grid: string[][], block: number, bits: number[]): void {
  const [r0, c0] = blockOrigin(block);
  bits.forEach((bit, index) => {
    const dr = Math.floor(index / 2);
    const dc = index % 2;
    grid[r0 + dr][c0 + dc] = bit ? "black" : "white";
  });
}

export async function mac16(seed: string, payload: number): Promise<number> {
  const key = await crypto.subtle.importKey(
    "raw",
    new TextEncoder().encode(seed),
    { name: "HMAC", hash: "SHA-256" },
    false,
    ["sign"],
  );
  const prefix = new TextEncoder().encode(`${FORMAT_ID}|mac|`);
  const msg = new Uint8Array(prefix.length + 2);
  msg.set(prefix);
  msg[prefix.length] = (payload >> 8) & 0xff;
  msg[prefix.length + 1] = payload & 0xff;
  const sig = new Uint8Array(await crypto.subtle.sign("HMAC", key, msg));
  return (sig[0] << 8) | sig[1];
}

export async function buildModules(payload: number, seed: string): Promise<string[][]> {
  checkPayload(payload);
  const key = await deriveKey(seed);
  const codeword = rsEncode(dataNibbles(payload));
  const grid = Array.from({ length: GRID }, () => Array.from({ length: GRID }, () => "white"));
  for (const [r, c] of borderCells()) grid[r][c] = "black";
  codeword.forEach((nibble, symbol) => {
    const scrambled = nibble ^ key.masks[symbol];
    const bits = applyTransform(nibbleToBits(scrambled), key.rots[symbol], key.mirrors[symbol]);
    writeBlock(grid, key.perm[symbol], bits);
  });
  writeBlock(grid, CALIBRATION_BLOCK, [...CALIBRATION_BITS]);
  for (const [keyPos, name] of Object.entries(BEACON_AT)) {
    const [r, c] = keyPos.split(",").map(Number);
    grid[r][c] = name;
  }
  const mac = await mac16(seed, payload);
  TICK_AT.forEach(([r, c], index) => {
    const dibit = (mac >> (14 - 2 * index)) & 0b11;
    grid[r][c] = key.palette[dibit];
  });
  return grid;
}

export async function opaqueName(seed: string, payload: number): Promise<string> {
  const digest = await sha256(new TextEncoder().encode(`${FORMAT_ID}|file|${seed}|${payload}`));
  const hex = Array.from(digest, (b) => b.toString(16).padStart(2, "0")).join("");
  return `tag_${hex.slice(0, 10)}.png`;
}

export const MAX_BATCH = 36;

export function parseIds(text: string): number[] {
  const ids: number[] = [];
  for (const part of text.split(",")) {
    const piece = part.trim();
    if (!piece) continue;
    if (piece.includes("-")) {
      const [startText, endText] = piece.split("-", 2);
      if (!/^\d+$/.test(startText.trim()) || !/^\d+$/.test(endText.trim())) {
        throw new MarkerError("范围里要是整数，例如 1-12");
      }
      const start = Number(startText);
      const end = Number(endText);
      if (end < start) throw new MarkerError(`范围 ${piece} 写反了`);
      for (let n = start; n <= end; n++) ids.push(n);
    } else {
      if (!/^\d+$/.test(piece)) throw new MarkerError("任务号要是整数");
      ids.push(Number(piece));
    }
  }
  if (ids.length === 0) throw new MarkerError("还没有任务号");
  const unique: number[] = [];
  const seen = new Set<number>();
  for (const id of ids) {
    checkPayload(id);
    if (!seen.has(id)) {
      seen.add(id);
      unique.push(id);
    }
  }
  if (unique.length > MAX_BATCH) {
    throw new MarkerError(`一次最多生成 ${MAX_BATCH} 张`);
  }
  return unique;
}
