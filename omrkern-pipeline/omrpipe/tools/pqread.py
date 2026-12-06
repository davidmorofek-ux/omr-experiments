"""Minimal pure-Python parquet reader for string columns (PLAIN or dictionary encoded, snappy or
uncompressed), enough to pull the kern text out of the polish-scores parquet without pyarrow."""
import struct, sys, json


class Thrift:
    def __init__(self, b, pos=0):
        self.b = b; self.p = pos

    def varint(self):
        r = 0; s = 0
        while True:
            c = self.b[self.p]; self.p += 1; r |= (c & 0x7f) << s
            if not c & 0x80:
                return r
            s += 7

    def zigzag(self):
        n = self.varint(); return (n >> 1) ^ -(n & 1)

    def read_struct(self):
        out = {}; last = 0
        while True:
            byte = self.b[self.p]; self.p += 1
            if byte == 0:
                return out
            delta = byte >> 4; typ = byte & 0x0f
            fid = last + delta if delta else self.zigzag()
            last = fid
            out[fid] = self.read_val(typ)

    def read_val(self, typ):
        if typ in (1, 2):
            return typ == 1
        if typ == 3:
            v = self.b[self.p]; self.p += 1; return v
        if typ in (4, 5, 6):
            return self.zigzag()
        if typ == 7:
            v = struct.unpack_from('<d', self.b, self.p)[0]; self.p += 8; return v
        if typ == 8:
            n = self.varint(); v = self.b[self.p:self.p + n]; self.p += n
            try:
                return v.decode()
            except Exception:
                return v
        if typ in (9, 10):
            h = self.b[self.p]; self.p += 1; n = h >> 4; et = h & 0x0f
            if n == 15:
                n = self.varint()
            return [self.read_val(et) for _ in range(n)]
        if typ == 12:
            return self.read_struct()
        raise ValueError(f"thrift type {typ}")


def snappy(src):
    p = 0; n = 0; s = 0
    while True:
        c = src[p]; p += 1; n |= (c & 0x7f) << s
        if not c & 0x80:
            break
        s += 7
    out = bytearray()
    while p < len(src):
        tag = src[p]; p += 1; t = tag & 3
        if t == 0:
            ln = tag >> 2
            if ln >= 60:
                k = ln - 59; ln = int.from_bytes(src[p:p + k], 'little'); p += k
            ln += 1; out += src[p:p + ln]; p += ln
        else:
            if t == 1:
                ln = ((tag >> 2) & 7) + 4; off = ((tag >> 5) << 8) | src[p]; p += 1
            elif t == 2:
                ln = (tag >> 2) + 1; off = int.from_bytes(src[p:p + 2], 'little'); p += 2
            else:
                ln = (tag >> 2) + 1; off = int.from_bytes(src[p:p + 4], 'little'); p += 4
            start = len(out) - off
            for i in range(ln):
                out.append(out[start + i])
    assert len(out) == n, (len(out), n)
    return bytes(out)


def decompress(codec, data, size):
    if codec == 0:
        return data
    if codec == 1:
        return snappy(data)
    if codec == 2:
        import gzip; return gzip.decompress(data)
    if codec == 6:
        try:
            from compression import zstd; return zstd.decompress(data)
        except ImportError:
            import zstandard; return zstandard.ZstdDecompressor().decompress(data, max_output_size=size)
    raise ValueError(f"codec {codec}")


def rle_hybrid(buf, bitwidth, count):
    """RLE / bit-packed hybrid decoding of `count` values."""
    out = []; p = 0; t = Thrift(buf)
    while len(out) < count and t.p < len(buf):
        h = t.varint()
        if h & 1:
            groups = h >> 1; nb = groups * bitwidth; data = buf[t.p:t.p + nb]; t.p += nb
            bits = int.from_bytes(data, 'little')
            for i in range(groups * 8):
                out.append((bits >> (i * bitwidth)) & ((1 << bitwidth) - 1))
        else:
            run = h >> 1; nb = (bitwidth + 7) // 8; v = int.from_bytes(buf[t.p:t.p + nb], 'little') if nb else 0; t.p += nb
            out += [v] * run
    return out[:count]


def read_column(path, colname):
    f = open(path, 'rb'); f.seek(-8, 2); n = struct.unpack('<I', f.read(4))[0]; f.seek(-8 - n, 2)
    meta = Thrift(f.read(n)).read_struct()
    names = ['.'.join(c[3][3]) for c in meta[4][0][1]]
    ci = names.index(colname)
    values = []
    for rg in meta[4]:
        col = rg[1][ci][3]; codec = col[4]; off = min(x for x in (col.get(9), col.get(11)) if x)
        nvals = col[5]; f.seek(off); dictionary = None; got = 0
        while got < nvals:
            buf = f.read(64 * 1024)
            t = Thrift(buf); ph = t.read_struct(); hlen = t.p
            f.seek(-len(buf) + hlen, 1)
            comp = f.read(ph[3]); ptype = ph[1]
            if ptype == 2:  # dictionary page
                raw = decompress(codec, comp, ph[2]); dh = ph[7]; cnt = dh[1]; dictionary = []; p = 0
                for _ in range(cnt):
                    ln = struct.unpack_from('<I', raw, p)[0]; p += 4; dictionary.append(raw[p:p + ln].decode('utf-8', 'replace')); p += ln
                continue
            if ptype == 0:
                dh = ph[5]; cnt = dh[1]; enc = dh[2]; raw = decompress(codec, comp, ph[2]); p = 0
                # definition levels (optional column, max level 1): length-prefixed RLE hybrid
                ln = struct.unpack_from('<I', raw, p)[0]; p += 4; defs = rle_hybrid(raw[p:p + ln], 1, cnt); p += ln
            elif ptype == 3:
                dh = ph[8]; cnt = dh[1]; enc = dh[4]; dl = dh[5]; rl = dh[6]
                levels = comp[:rl + dl]; body = comp[rl + dl:]
                raw = decompress(codec, body, ph[2] - rl - dl) if dh.get(7, True) else body
                defs = rle_hybrid(levels[rl:], 1, cnt) if dl else [1] * cnt; p = 0
            else:
                raise ValueError(f"page type {ptype}")
            ndef = sum(defs)
            if enc in (2, 8):   # dictionary indices
                bw = raw[p]; p += 1; idx = rle_hybrid(raw[p:], bw, ndef); vals = [dictionary[i] for i in idx]
            elif enc == 0:
                vals = []
                for _ in range(ndef):
                    ln = struct.unpack_from('<I', raw, p)[0]; p += 4; vals.append(raw[p:p + ln].decode('utf-8', 'replace')); p += ln
            else:
                raise ValueError(f"encoding {enc}")
            it = iter(vals); values += [next(it) if d else None for d in defs]; got += cnt
    return names, values


if __name__ == "__main__":
    path, col = sys.argv[1], sys.argv[2]
    names, vals = read_column(path, col)
    print(names, len(vals), file=sys.stderr)
    json.dump(vals, open(sys.argv[3], 'w'))
