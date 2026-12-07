/** RS(15, 6) encoder over GF(16). Same generator and systematic form as the Python package. */

const N_DATA = 6;
const N_PARITY = 9;

class GF16 {
  exp = new Array<number>(30).fill(0);
  log = new Array<number>(16).fill(-1);

  constructor() {
    let x = 1;
    for (let i = 0; i < 15; i++) {
      this.exp[i] = x;
      this.log[x] = i;
      x <<= 1;
      if (x & 0x10) x ^= 0x13;
    }
    for (let i = 15; i < 30; i++) this.exp[i] = this.exp[i - 15];
  }

  mul(a: number, b: number): number {
    if (a === 0 || b === 0) return 0;
    return this.exp[this.log[a] + this.log[b]];
  }

  pow(a: number, n: number): number {
    n %= 15;
    if (n === 0) return 1;
    if (a === 0) return 0;
    return this.exp[(this.log[a] * n) % 15];
  }
}

const GF = new GF16();

function polyMul(p: number[], q: number[]): number[] {
  const out = new Array<number>(p.length + q.length - 1).fill(0);
  for (let i = 0; i < p.length; i++) {
    if (p[i] === 0) continue;
    for (let j = 0; j < q.length; j++) {
      if (q[j]) out[i + j] ^= GF.mul(p[i], q[j]);
    }
  }
  return out;
}

let generator: number[] | null = null;

function rsGenerator(): number[] {
  if (!generator) {
    let g = [1];
    for (let i = 0; i < N_PARITY; i++) g = polyMul(g, [1, GF.pow(2, i)]);
    generator = g;
  }
  return generator;
}

export function rsEncode(data: number[]): number[] {
  if (data.length !== N_DATA) throw new Error("RS data must be 6 nibbles");
  const gen = rsGenerator();
  const out = data.concat(new Array<number>(N_PARITY).fill(0));
  for (let i = 0; i < N_DATA; i++) {
    const coef = out[i];
    if (coef === 0) continue;
    for (let j = 1; j < gen.length; j++) out[i + j] ^= GF.mul(gen[j], coef);
  }
  for (let i = 0; i < N_DATA; i++) out[i] = data[i];
  return out;
}
