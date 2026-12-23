// Extract a small loudness envelope from the very WAV that the player loops.
function wavEnvelope(buffer) {
  const view = new DataView(buffer);
  if (view.byteLength < 12 || view.getUint32(0) !== 0x52494646 || view.getUint32(8) !== 0x57415645) return null;
  let format, data;
  for (let offset = 12; offset + 8 <= view.byteLength;) {
    const type = view.getUint32(offset);
    const size = view.getUint32(offset + 4, true);
    const start = offset + 8;
    if (start + size > view.byteLength) return null;
    if (type === 0x666d7420 && size >= 16) {
      let encoding = view.getUint16(start, true);
      if (encoding === 0xfffe && size >= 40) encoding = view.getUint16(start + 24, true);
      format = {
        encoding, channels: view.getUint16(start + 2, true), rate: view.getUint32(start + 4, true),
        align: view.getUint16(start + 12, true), bits: view.getUint16(start + 14, true)
      };
    } else if (type === 0x64617461) {
      data = { start, size };
    }
    if (format && data) break;
    offset = start + size + size % 2;
  }
  if (!format || !data) return null;
  const { encoding, channels, rate, align, bits } = format;
  if (!rate || !channels || align !== channels * bits / 8) return null;
  let read;
  if (encoding === 1 && bits === 8) read = p => (view.getUint8(p) - 128) / 128;
  if (encoding === 1 && bits === 16) read = p => view.getInt16(p, true) / 32768;
  if (encoding === 1 && bits === 24) read = p => ((view.getUint8(p) | view.getUint8(p + 1) << 8 | view.getInt8(p + 2) << 16)) / 8388608;
  if (encoding === 1 && bits === 32) read = p => view.getInt32(p, true) / 2147483648;
  if (encoding === 3 && bits === 32) read = p => view.getFloat32(p, true);
  if (!read) return null;

  const frames = Math.floor(data.size / align);
  const windowFrames = Math.max(1, Math.round(rate / 20));
  const step = windowFrames / rate;
  const levels = [];
  let peak = 0;
  for (let first = 0; first < frames; first += windowFrames) {
    const end = Math.min(first + windowFrames, frames);
    let energy = 0;
    for (let frame = first; frame < end; frame++) {
      for (let channel = 0; channel < channels; channel++) {
        const value = read(data.start + frame * align + channel * bits / 8);
        if (Number.isFinite(value)) energy += value * value;
      }
    }
    const rms = Math.sqrt(energy / ((end - first) * channels));
    levels.push(rms);
    peak = Math.max(peak, rms);
  }
  return { step, levels: levels.map(level => peak ? Math.round(level / peak * 255) : 0) };
}

module.exports = wavEnvelope;
