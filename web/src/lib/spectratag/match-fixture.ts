/**
 * Compare the browser generator with the Python package.
 * Run from web/: npx tsx src/lib/spectratag/match-fixture.ts
 */
import { execFileSync } from "node:child_process";
import { existsSync, readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { deflateSync } from "node:zlib";

import { buildModules } from "./codec";
import { rasterMarker } from "./paint";

const here = dirname(fileURLToPath(import.meta.url));
const root = resolve(here, "../../../..");

type Fixture = { seed: string; payload: number; modules: string[][] };

const fixtures = JSON.parse(readFileSync(resolve(here, "fixtures.json"), "utf8")) as Fixture[];

function png(rgb: Uint8Array, width: number, height: number): Buffer {
  const stride = width * 3;
  const raw = Buffer.alloc((stride + 1) * height);
  for (let y = 0; y < height; y++) {
    raw[y * (stride + 1)] = 0;
    Buffer.from(rgb.buffer, rgb.byteOffset + y * stride, stride).copy(raw, y * (stride + 1) + 1);
  }
  const idat = deflateSync(raw);
  const ihdr = Buffer.alloc(13);
  ihdr.writeUInt32BE(width, 0);
  ihdr.writeUInt32BE(height, 4);
  ihdr[8] = 8;
  ihdr[9] = 2;
  const chunk = (type: string, data: Buffer) => {
    const typeBuf = Buffer.from(type);
    const out = Buffer.alloc(12 + data.length);
    out.writeUInt32BE(data.length, 0);
    typeBuf.copy(out, 4);
    data.copy(out, 8);
    out.writeUInt32BE(crc32(Buffer.concat([typeBuf, data])), 8 + data.length);
    return out;
  };
  return Buffer.concat([
    Buffer.from([137, 80, 78, 71, 13, 10, 26, 10]),
    chunk("IHDR", ihdr),
    chunk("IDAT", idat),
    chunk("IEND", Buffer.alloc(0)),
  ]);
}

function crc32(data: Buffer): number {
  let crc = 0xffffffff;
  for (const byte of data) {
    crc ^= byte;
    for (let bit = 0; bit < 8; bit++) crc = (crc >>> 1) ^ (0xedb88320 & -(crc & 1));
  }
  return (~crc) >>> 0;
}

async function main() {
  for (const item of fixtures) {
    const modules = await buildModules(item.payload, item.seed);
    if (JSON.stringify(modules) !== JSON.stringify(item.modules)) {
      throw new Error(`grid mismatch payload=${item.payload} seed=${item.seed}`);
    }
  }
  console.log(`grids match Python on ${fixtures.length} cases`);

  const python = existsSync(resolve(root, ".venv/bin/python"))
    ? resolve(root, ".venv/bin/python")
    : "python3";
  const sample = await buildModules(42, "sample-secret");
  const image = rasterMarker(sample, 8, 1);
  const encoded = png(image.rgb, image.width, image.height);
  const script = `
import sys
import cv2
import numpy as np
from spectratag import decode_image
from spectratag.render import generate_marker
buf = np.frombuffer(sys.stdin.buffer.read(), dtype=np.uint8)
image = cv2.imdecode(buf, cv2.IMREAD_COLOR)
expect = generate_marker(42, "sample-secret", module_px=8, quiet_modules=1)
if image.shape != expect.shape or not np.array_equal(image, expect):
    raise SystemExit(f"pixels differ {image.shape} vs {expect.shape}")
found = decode_image(image, "sample-secret")
if len(found) != 1 or found[0].payload != 42:
    raise SystemExit(f"decode failed: {found}")
print("pixels match and decode to 42")
`;
  const output = execFileSync(python, ["-c", script], {
    input: encoded,
    cwd: root,
  });
  process.stdout.write(output);
}

main().catch((error: unknown) => {
  console.error(error);
  process.exit(1);
});
