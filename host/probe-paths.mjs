// Run only from the halted SWD divider experiment. Never persist application SRAM.
export async function comparePaths({read, write, block, restore, wait}) {
  const dma = 0x40000400;
  const ctrl = 0x40000b08;
  const dest = 0x20040000;
  const size = 4096;
  const regs = [16, 20, 40, 44].map(offset => dma + offset);
  if ((await read(dma + 36)) || ((await read(dma + 4)) & 3) || ((await read(dma)) & 3) !== 3)
    throw Error('DMA0 busy or unmasked');
  const saved = [];
  for (const address of regs) saved.push(await read(address));
  const scratch = await block(dest, size);
  const original = await read(ctrl);

  async function copy(source) {
    const values = [source, dest, 0, (size << 8) | 0xca];
    for (const [i, address] of regs.entries()) await write(address, values[i]);
    await write(dma + 36, 1);
    for (let attempt = 0; attempt < 20; attempt++) {
      if (!((await read(dma + 36)) & 1)) {
        const flags = (await read(dma + 4)) & 3;
        await write(dma + 4, flags);
        if (!(flags & 2)) throw Error('DMA completion missing');
        return block(dest, size);
      }
    }
    throw Error('DMA timeout');
  }

  try {
    for (const [source, mode] of [[0x20008000, 0x11ffe000], [0x4001c000, 0x31ffe000]]) {
      const arm = async () => {
        await write(ctrl, mode & ~0x10000000);
        await write(ctrl, mode);
        await wait(3);
      };
      const before = await block(source, size);
      await arm();
      const first = await copy(source);
      let repeats = 0;
      for (let j = 0; j < 2; j++) if (first.equals(await copy(source))) repeats++;
      await write(ctrl, mode | 0x04000000);
      const frozen = await copy(source);
      if (!frozen.equals(await block(source, size))) throw Error('Direct read differs from DMA');
      await arm();
      await write(ctrl, mode | 0x04000000);
      const next = await copy(source);
      console.log(source.toString(16), {
        armedUnique: new Set(new Uint32Array(first.buffer, first.byteOffset, size / 4)).size,
        repeats, unchanged: before.equals(frozen), freshAfterRearm: !frozen.equals(next),
      });
    }
  } finally {
    await write(ctrl, original);
    if ((await read(dma + 36)) & 1) await write(dma + 36, 2);
    if ((await read(dma + 36)) & 1) throw Error('DMA still running. Reset board.');
    for (const [i, address] of regs.entries()) await write(address, saved[i]);
    await restore(dest, scratch);
    if (!scratch.equals(await block(dest, size))) throw Error('DMA scratch mismatch');
  }
}
