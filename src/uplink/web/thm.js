// Toad Uplink pack 14: a hologram model file (.thm, once gunzipped) as plain arrays. Our own format: the
// build's holo-prep.mjs makes the shapes, its thm-code.mjs packs them (flag 4: the same shapes in about half
// the bytes). No three.js here, so the build's tools check every packed file against its source with this.
//   header, 40 bytes: 'THM1', flags (1: body indices 32-bit, 2: wire indices 32-bit, 4: packed), the box
//   (lo xyz, hi xyz, float32), the body's point and triangle counts.
//   plain:  body points (uint16 xyz), triangles (3 indices), wire point + edge counts, wire points, edges
//           (2 indices), each edge's sharpness (byte); every part padded to 4 bytes.
//   packed: the points numbered in the order the triangles first use them. Triangles: one number each corner
//           (0 = the next new point, 1..THM_LIST = a recently used point, by how recently, more = the next
//           new point's number minus the point's, plus THM_LIST), then each point as its difference from a
//           guess made from points already read (across a shared edge, else between two points, else one),
//           zigzag, every x low byte, every x high byte, then y, then z. The wire: point and edge counts, then
//           for each point how many edges go to higher points and each one's step up, each edge's sharpness,
//           then the points again as differences (from the mean of the lower points they join). The varint
//           parts have their byte count first.
// decodeThm(arrayBuffer) -> { lo: [x, y, z], hi: [x, y, z], bq: Uint16Array (xyz), bidx: Uint16Array or
//   Uint32Array (3 a triangle), wq, widx (2 an edge), sharp: Uint8Array (an edge) }. Throws on a bad file.
export const THM_LIST = 32;

export function decodeThm(buf) {
  const u8 = new Uint8Array(buf);
  const n = u8.length;
  const dv = new DataView(buf);
  if (n < 40 || String.fromCharCode(u8[0], u8[1], u8[2], u8[3]) !== 'THM1') throw new Error('not a model');
  const flags = dv.getUint32(4, true);
  const lo = [0, 1, 2].map(k => dv.getFloat32(8 + k * 4, true));
  const hi = [0, 1, 2].map(k => dv.getFloat32(20 + k * 4, true));
  const bv = dv.getUint32(32, true), bt = dv.getUint32(36, true);
  const big1 = (flags & 1) !== 0, big2 = (flags & 2) !== 0;
  if (!(flags & 4)) return plainThm(buf, dv, lo, hi, bv, bt, big1, big2);
  const bad = () => { throw new Error('bad model'); };
  let off = 40, end = 0;
  const u32 = () => { if (off + 4 > n) bad(); const v = dv.getUint32(off, true); off += 4; return v; };
  const vint = () => {
    let v = 0, s = 0, b;
    do {
      if (off >= end || s > 21) bad();
      b = u8[off++];
      v |= (b & 127) << s;
      s += 7;
    } while (b & 128);
    return v;
  };
  // the body's triangles
  const nB = u32();
  end = off + nB;
  if (end > n || bt * 3 > nB || bv > bt * 3 || (!big1 && bv > 65536)) bad();
  const bidx = big1 ? new Uint32Array(bt * 3) : new Uint16Array(bt * 3);
  const list = new Int32Array(THM_LIST);
  let len = 0, nx = 0;
  for (let i = 0; i < bt * 3; i++) {
    const c = vint();
    let v, at;
    if (c === 0) { if (nx >= bv) bad(); v = nx++; at = len < THM_LIST ? len++ : THM_LIST - 1; }
    else if (c <= THM_LIST) { if (c > len) bad(); at = c - 1; v = list[at]; }
    else { v = nx - (c - THM_LIST); if (v < 0) bad(); at = len < THM_LIST ? len++ : THM_LIST - 1; }
    for (let j = at; j > 0; j--) list[j] = list[j - 1];
    list[0] = v;
    bidx[i] = v;
  }
  if (off !== end || nx !== bv) bad();
  // the body's points
  if (off + bv * 6 > n) bad();
  const rb = off;
  off += bv * 6;
  const first = new Uint32Array(bv + 1);
  for (let i = 0; i < bt * 3; i++) first[bidx[i] + 1]++;
  for (let v = 0; v < bv; v++) first[v + 1] += first[v];
  const tri = new Uint32Array(bt * 3), fill = first.slice(0, bv);
  for (let i = 0; i < bt * 3; i++) tri[fill[bidx[i]]++] = (i / 3) | 0;
  const done = new Uint32Array(bv);
  const bq = new Uint16Array(bv * 3);
  let seen = 0;
  for (let t = 0; t < bt; t++) {
    const i3 = t * 3;
    for (let j = 0; j < 3; j++) {
      const v = bidx[i3 + j];
      if (v !== seen) continue;
      seen++;
      const x = bidx[i3 + (j + 1) % 3], y = bidx[i3 + (j + 2) % 3];
      const ox = x < v, oy = y < v;
      const d = ox && oy ? thmAcross(bidx, tri, first, done, x, y) : -1;
      for (let k = 0; k < 3; k++) {
        let p;
        if (d >= 0) p = bq[x * 3 + k] + bq[y * 3 + k] - bq[d * 3 + k];
        else if (ox && oy) p = (bq[x * 3 + k] + bq[y * 3 + k]) >> 1;
        else if (ox) p = bq[x * 3 + k];
        else if (oy) p = bq[y * 3 + k];
        else p = v > 0 ? bq[(v - 1) * 3 + k] : 0;
        const z = u8[rb + k * 2 * bv + v] | (u8[rb + k * 2 * bv + bv + v] << 8);
        bq[v * 3 + k] = (p + ((z >>> 1) ^ -(z & 1))) & 0xffff;
      }
    }
    done[bidx[i3]]++; done[bidx[i3 + 1]]++; done[bidx[i3 + 2]]++;
  }
  // the wire's edges
  const wv = u32(), we = u32();
  const nW = u32();
  end = off + nW;
  if (end > n || wv + we > nW || (!big2 && wv > 65536)) bad();
  const cnt = new Uint32Array(wv);
  let total = 0;
  for (let v = 0; v < wv; v++) { cnt[v] = vint(); total += cnt[v]; }
  if (total !== we) bad();
  const widx = big2 ? new Uint32Array(we * 2) : new Uint16Array(we * 2);
  let e = 0;
  for (let v = 0; v < wv; v++) {
    let h = v;
    for (let c = 0; c < cnt[v]; c++) {
      const s = vint();
      h += s;
      if (s < 1 || h >= wv) bad();
      widx[e * 2] = v; widx[e * 2 + 1] = h; e++;
    }
  }
  if (off !== end) bad();
  if (off + we + wv * 6 !== n) bad();
  const sharp = u8.slice(off, off + we);
  off += we;
  // the wire's points
  const rw = off;
  const wq = new Uint16Array(wv * 3);
  const sum = new Float64Array(wv * 3), cl = new Uint32Array(wv);
  e = 0;
  for (let v = 0; v < wv; v++) {
    for (let k = 0; k < 3; k++) {
      const p = cl[v] ? Math.floor(sum[v * 3 + k] / cl[v]) : (v > 0 ? wq[(v - 1) * 3 + k] : 0);
      const z = u8[rw + k * 2 * wv + v] | (u8[rw + k * 2 * wv + wv + v] << 8);
      wq[v * 3 + k] = (p + ((z >>> 1) ^ -(z & 1))) & 0xffff;
    }
    for (let c = 0; c < cnt[v]; c++, e++) {
      const h = widx[e * 2 + 1];
      sum[h * 3] += wq[v * 3]; sum[h * 3 + 1] += wq[v * 3 + 1]; sum[h * 3 + 2] += wq[v * 3 + 2]; cl[h]++;
    }
  }
  return { lo, hi, bq, bidx, wq, widx, sharp };
}

// the point across the edge x-y (both already read): of the triangles so far that have both, the latest one
// with the edge running y to x, else the latest with it running x to y; -1 = none
export function thmAcross(bidx, tri, first, done, x, y) {
  let alt = -1;
  for (let a = first[x] + done[x] - 1; a >= first[x]; a--) {
    const u = tri[a] * 3;
    const p = bidx[u], q = bidx[u + 1], r = bidx[u + 2];
    if (p === y && q === x) return r;
    if (q === y && r === x) return p;
    if (r === y && p === x) return q;
    if (alt < 0) {
      if (p === x && q === y) alt = r;
      else if (q === x && r === y) alt = p;
      else if (r === x && p === y) alt = q;
    }
  }
  return alt;
}

function plainThm(buf, dv, lo, hi, bv, bt, big1, big2) {
  const al4 = x => (x + 3) & ~3;
  let off = 40;
  const bq = new Uint16Array(buf, off, bv * 3); off += al4(bv * 6);
  const bidx = big1 ? new Uint32Array(buf.slice(off, off + bt * 12)) : new Uint16Array(buf.slice(off, off + bt * 6));
  if (bidx.length !== bt * 3) throw new Error('bad model');
  off += al4(bt * 3 * (big1 ? 4 : 2));
  const wv = dv.getUint32(off, true), we = dv.getUint32(off + 4, true); off += 8;
  const wq = new Uint16Array(buf, off, wv * 3); off += al4(wv * 6);
  const widx = big2 ? new Uint32Array(buf, off, we * 2) : new Uint16Array(buf, off, we * 2); off += al4(we * 2 * (big2 ? 4 : 2));
  const sharp = new Uint8Array(buf, off, we);
  return { lo, hi, bq, bidx, wq, widx, sharp };
}
