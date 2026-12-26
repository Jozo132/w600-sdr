import { fileURLToPath } from 'node:url';
const root = process.env.PROBE_ROOT || fileURLToPath(new URL('../../cortex-probe', import.meta.url));
const { CortexProbe } = await import(root + '/host/src/index.js');
const { openDebugTarget } = await import(root + '/host/src/debug/target.js');
const sweep = process.argv[2] === 'sweep';
if (
  sweep &&
  (![1, 2, 4, 5, 6, 7].includes(Number(process.argv[3])) || ![6, 7].includes(Number(process.argv[4])))
)
  throw Error('sweep DIV CHANNEL');
const p = await CortexProbe.connect({ serial: 'CF6088FCDF03D1A3' });
let t,
  stop = false;
const channel = process.argv[2] === 'sweep' ? Number(process.argv[4]) : 6,
  compat = process.argv[2] === 'web';
process.on('SIGTERM', () => {
  stop = true;
});
process.on('SIGINT', () => {
  stop = true;
});
try {
  const policy = await p.system.getFixture();
  if (
    policy.pinout.name !== 'w600-pico' ||
    policy.outputs ||
    policy.dataPin !== 8 ||
    policy.clockPin !== 7 ||
    !['web', 'native', 'sweep', 'check'].includes(process.argv[2])
  )
    throw Error('fixture or channel');
  t = await openDebugTarget(p);
  if (t.id != 'w600') throw Error();
  await t.halt();
  const r = async (a) => (await t.readMemory(a, 4)).readUInt32LE(),
    w = async (a, x) => {
      await t.memory.write32(a, x >>> 0);
    };
  if (t.part !== 0x146085) throw Error();
  const regs = [0x40000a1c, 0x400014cc, 0x40000b00, 0x40000b08],
    [a, m, b, c] = regs,
    P = 0x4001c000;
  const snap = async (list) => {
    let x = [];
    for (let addr of list) x.push(await r(addr));
    return x;
  };
  const init = await snap(regs);
  console.log(
    init.map((x) => x.toString(16)),
    (await snap([0x40000708, 0x40000b04, 0x40001468, 0x40011404, 0x40000a00, 0x40000600])).map((x) =>
      x.toString(16),
    ),
  );
  if (process.argv[2] === 'check') {
    if (init[2] === 0 || !(init[3] & 0x4000000) || (await r(0x40000710)) !== 0x20212)
      throw Error('clock or BBP not restored');
    console.log('Clock and idle BBP verified');
  } else {
    const F = 0x40011400,
      tx = await r(F + 8);
    async function rf(cmd) {
      await w(F + 8, cmd);
      await w(F, 1);
      for (let i = 0; i < 20; i++) if (!((await r(F + 4)) & 0x40000)) return (await r(F + 12)) >>> 16;
      throw Error('rf timeout');
    }
    const rfreg = [];
    try {
      for (let j = 0; j < 22; j++) rfreg.push(await rf((j << 27) | 0x04000000));
    } finally {
      await w(F + 8, tx);
    }

    // W60x SDK rf_set_chan_common_data_20m. Keep board-specific RF[13].
    const fs = await import('node:fs'),
      table = [
        0x0, 0x2a209, 0x4dddd, 0x605e8, 0x82900, 0xa8884, 0xc7785, 0xe030c, 0x1027c0, 0x122003, 0x14dc67,
        0x166600, 0x18fdbc, 0x1a7efe, 0x1c7843, 0x1e57d6, 0x20bfc8, 0x220000, 0x24fdb4, 0x268db6,
        0x286c84, 0x2affff, 0x102640, 0x146967, 0x102641, 0x102740, 0x145327, 0x102741, 0x1027c1,
        0x10cdc0,
      ];
    const set = (word) => rf(word << 10),
      rd = (addr, n) => t.memory.readMemory(addr, n),
      wait = (ms) => new Promise((res) => setTimeout(res, ms));
    const [A, M, B, C] = init,
      clk = 0x40000708,
      gate = 0x40000704,
      mac = 0x400014c8;
    const orig = await snap([clk, gate, mac]);
    if (!(C & 0x4000000) || C & 0x38000000 || M || ![0, 0x502].includes(rfreg[0]))
      throw Error('not idle');
    async function tune(ch) {
      await w(c, C);
      await w(m, 0x190);
      const u = ch === 6 ? 0xa209 : 0xa20b,
        v = ch === 6 ? 0xdddd : 0x3333;
      await set(0x20000 | u);
      await set(0x40000 | v);
      if ((await rf(0xc000000)) !== u || (await rf(0x14000000)) !== v) throw Error('tuning');
      await w(m, 0x19c);
      await wait(5);
    }
    try {
      await w(clk, 0);
      await w(gate, orig[1] | 0x78);
      await w(mac, orig[2] & ~0x1000000);
      await w(m, 0x190);
      for (let i = 3; i < 22; i++) if (i !== 13) await set(table[i]);
      await set(0xc7784);
      await set(0xc7785);
      for (let i = 22; i < 30; i++) await set(table[i]);
      await w(a, A & ~0x18000000);
      await w(b, B | 0x400000);
      await tune(channel);
      if (sweep) {
        const n = Number(process.argv[3]),
          div = 0x40000710,
          base = await r(div);
        if (base !== 0x20212) throw Error('unexpected clock');
        const out = [];
        try {
          if (n !== 1) await w(div, 0x80020002 | (n << 4) | (n << 9));
          if ((await r(div)) !== (0x20002 | (n << 4) | (n << 9))) throw Error('divider failed');
          for (let j = 0; j < 3; j++) {
            await w(c, 0x21ffe000);
            await w(c, 0x31ffe000);
            await wait(3);
            await w(c, 0x35ffe000);
            out.push(await rd(P, 4096));
          }
          if (process.argv[5] === '--dma') {
            const {comparePaths} = await import('./probe-paths.mjs');
            await comparePaths({read:r, write:w, block:rd, restore:t.writeMemory.bind(t), wait});
          }
          fs.writeFileSync('build/ch' + channel + '-div' + n + '.bin', Buffer.concat(out));
        } finally {
          if (n !== 1) await w(div, base | 0x80000000);
          if ((await r(div)) !== base) throw Error('reset board: clock latch');
        }
      } else {
        const D = 0x40000400,
          T = 0x20041000,
          H = 0xe000edf0,
          baud = 0x40010810,
          div = 0x40000710;
        const dregs = [16, 20, 40, 44].map((x) => D + x).concat(baud);
        const ds = await snap(dregs),
          cpu = [];
        const original = await r(div);
        for (let i = 0; i < 17; i++) cpu.push(await t.readRegister(i));
        if (
          cpu[16] & 511 ||
          (await r(D + 36)) ||
          (await r(D + 4)) & 3 ||
          ((await r(D)) & 3) !== 3 ||
          ds[4] !== 0xb0014 ||
          original !== 0x20212 ||
          (await r(0xe000e014)) !== 159999
        )
          throw Error('CPU, clock, UART or DMA busy');
        const image = fs.readFileSync(new URL('../build/radio.bin', import.meta.url));
        if (image.length > 4096 || !image.length) throw Error('invalid image');
        const save = await rd(T - 4096, 16384 + ((image.length + 3) & ~3));
        try {
          await t.writeMemory(T + 12288, image);
          await w(baud, 0x80001);
          await t.writeRegister(0, Number(compat));
          // The stack grows down above the largest 10240-byte web payload.
          await t.writeRegister(13, T + 12288);
          await t.writeRegister(15, T + 12288);
          await t.writeRegister(16, 0x01000000);
          await w(H, 0xa05f000b);
          await w(H, 0xa05f0009);
          console.log('READY');
          const deadline = Date.now() + 120000;
          while (!stop && Date.now() < deadline) {
            await wait(150);
            if (await t.isHalted())
              throw Error('unexpected PC ' + (await t.readRegister(15)).toString(16));
          }
        } finally {
          await w(H, 0xa05f000b);
          await t.halt();
          console.log(
            'at exit',
            (await t.readRegister(15)).toString(16),
            (await snap([div, c, baud, baud + 12, D + 36, 0xe000ed28])).map((x) => x.toString(16)),
          );
          if ((await r(D + 36)) & 1) await w(D + 36, 2);

          for (let i = 0; i < 17; i++) await t.writeRegister(i, cpu[i]);
          for (let i = 0; i < dregs.length; i++) await w(dregs[i], ds[i]);
          await t.writeMemory(T - 4096, save);
          for (let i = 0; i < 17; i++)
            if ((await t.readRegister(i)) !== cpu[i]) throw Error('register mismatch ' + i);
          if (!save.equals(await rd(T - 4096, save.length))) throw Error('scratch mismatch');
          console.log('Restored CPU and scratch');
        }
      }
    } finally {
      await w(c, C);
      await w(b, B);
      await w(m, 0x190);
      for (let i = 1; i < 22; i++) if (i !== 13) await set((i << 17) | rfreg[i]);
      await w(m, M);
      await w(a, A);
      await w(mac, orig[2]);
      await w(gate, orig[1]);
      await w(clk, orig[0]);
      await w(F + 8, tx);
      console.log(
        'cleanup',
        (await snap(regs)).map((x) => x.toString(16)),
        await t.isHalted(),
      );
    }
  }
} finally {
  try {
    await t?.close();
  } finally {
    await p.close();
  }
}
