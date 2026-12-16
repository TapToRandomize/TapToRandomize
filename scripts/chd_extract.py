#!/usr/bin/env python3
"""Minimal CHD v5 track extractor (pure Python, memory-efficient).

Extracts a single MODE2_RAW track (track 1, the data track) from a MAME CHD
to a raw .bin, matching `chdman extractcd` output for single-track raw discs.

The CHD is mmap'd and hunks are decoded one at a time and streamed straight to
the output file, so peak memory stays low (a few MB plus the OS-managed mmap
pages) -- important on memory-constrained targets such as the MiSTer. This
relies on the map having no SELF/PARENT (deduplicated-hunk) references; game
discs compressed with cdzs/cdzl normally have none. If one is present the
extractor raises rather than silently producing a wrong image.

Codec support:
  - cdzl (CD Deflate)   -> stdlib zlib (raw deflate)
  - cdzs (CD Zstandard) -> zstandard wheel (bundled py3.12) or compression.zstd (py3.14+)
  - cdfl (CD FLAC)      -> not supported (raise)

Usage: chd_extract.py input.chd output.bin [track]
"""
import mmap
import re
import struct
import sys
import zlib

# --- big-endian readers ---
def u16be(b, o=0): return int.from_bytes(b[o:o+2], "big")
def u24be(b, o=0): return int.from_bytes(b[o:o+3], "big")
def u32be(b, o=0): return int.from_bytes(b[o:o+4], "big")
def u48be(b, o=0): return int.from_bytes(b[o:o+6], "big")
def u64be(b, o=0): return int.from_bytes(b[o:o+8], "big")

# --- MSB-first bitstream reader ---
class BitReader:
    def __init__(self, data):
        self.data = data
        self.pos = 0  # bit position
    def _peek(self, n):
        # peek up to n bits (n<=32) from current bit position
        byte_pos = self.pos >> 3
        bit_off = self.pos & 7
        avail = len(self.data) - byte_pos
        if avail <= 0:
            raise ValueError("bitstream overflow")
        nbytes = min(avail, (bit_off + n + 7) >> 3)
        val = 0
        for i in range(nbytes):
            val = (val << 8) | self.data[byte_pos + i]
        shift = (nbytes * 8) - bit_off - n
        return (val >> shift) & ((1 << n) - 1)
    def read(self, n):
        v = self._peek(n)
        self.pos += n
        return v
    def peek(self, n):
        return self._peek(n)

# --- CRC-16 (MAME util::crc16_creator::simple: CCITT poly 0x1021, init 0xFFFF, MSB-first) ---
def _crc16_table():
    table = []
    for i in range(256):
        c = i << 8
        for _ in range(8):
            c = ((c << 1) ^ 0x1021) & 0xFFFF if (c & 0x8000) else (c << 1) & 0xFFFF
        table.append(c)
    return table

_CRC16_TABLE = _crc16_table()

def crc16(data):
    crc = 0xFFFF
    for b in data:
        crc = ((crc << 8) ^ _CRC16_TABLE[((crc >> 8) ^ b) & 0xFF]) & 0xFFFF
    return crc

# --- Huffman decoder (faithful port of libchdr libchdr_huffman.c) ---
class HuffmanDecoder:
    def __init__(self, numcodes, maxbits, br):
        self.numcodes = numcodes
        self.maxbits = maxbits
        self.numbits = [0] * numcodes
        self._import_tree_rle(br)
        self.code = [0] * numcodes
        self._assign_canonical()
        self._build_lookup()

    def _import_tree_rle(self, br):
        nb = 5 if self.maxbits >= 16 else (4 if self.maxbits >= 8 else 3)
        curnode = 0
        while curnode < self.numcodes:
            v1 = br.read(nb)
            if v1 != 1:
                self.numbits[curnode] = v1
                curnode += 1
            else:
                v2 = br.read(nb)
                if v2 == 1:
                    self.numbits[curnode] = v2
                    curnode += 1
                else:
                    repcount = br.read(nb) + 3
                    if repcount + curnode > self.numcodes:
                        raise ValueError("huffman tree invalid")
                    for _ in range(repcount):
                        self.numbits[curnode] = v2
                        curnode += 1

    def _assign_canonical(self):
        bithisto = [0] * 33
        for c in range(self.numcodes):
            L = self.numbits[c]
            if L > self.maxbits:
                raise ValueError("huffman internal inconsistency")
            if L <= 32:
                bithisto[L] += 1
        curstart = 0
        for codelen in range(32, 0, -1):
            cnt = bithisto[codelen]
            nextstart = (curstart + cnt) >> 1
            if codelen != 1 and nextstart * 2 != (curstart + cnt):
                raise ValueError("huffman internal inconsistency")
            bithisto[codelen] = curstart
            curstart = nextstart
        for c in range(self.numcodes):
            L = self.numbits[c]
            if L > 0:
                if bithisto[L] >= (1 << L):
                    raise ValueError("huffman oversubscribed tree")
                self.code[c] = bithisto[L]
                bithisto[L] += 1

    def _build_lookup(self):
        self.lookup = [None] * (1 << self.maxbits)
        for c in range(self.numcodes):
            L = self.numbits[c]
            if L > 0:
                C = self.code[c]
                shift = self.maxbits - L
                lo = C << shift
                hi = ((C + 1) << shift) - 1
                for pat in range(lo, hi + 1):
                    self.lookup[pat] = (c, L)

    def decode_one(self, br):
        bits = br.peek(self.maxbits)
        entry = self.lookup[bits]
        if entry is None:
            raise ValueError("huffman decode error (incomplete tree)")
        sym, L = entry
        br.read(L)
        return sym

# --- zstd decode (wheel or stdlib) ---
def _get_zstd_decompressor():
    try:
        import zstandard as zstd  # bundled py3.12 wheel
        d = zstd.ZstdDecompressor()
        return lambda data, max_size: d.decompress(data, max_output_size=max_size)
    except ImportError:
        pass
    try:
        import compression.zstd as zstd  # py3.14 stdlib
        return lambda data, max_size: zstd.decompress(data)
    except ImportError:
        raise RuntimeError("no zstd decoder available (need zstandard wheel or py3.14+)")

ZSTD_DECOMPRESS = None

# CD frame geometry (libchdr cdrom.h)
CD_MAX_SECTOR_DATA = 2352
CD_MAX_SUBCODE_DATA = 96
CD_FRAME_SIZE = CD_MAX_SECTOR_DATA + CD_MAX_SUBCODE_DATA  # 2448


def _zstd_decode(data, max_size):
    global ZSTD_DECOMPRESS
    if ZSTD_DECOMPRESS is None:
        ZSTD_DECOMPRESS = _get_zstd_decompressor()
    return ZSTD_DECOMPRESS(data, max_size)


def _cd_codec_split(comp, destlen):
    """Split a CD-compressed hunk (cdzs/cdzl/cdlz) into (base, subcode) per libchdr."""
    frames = destlen // CD_FRAME_SIZE
    complen_bytes = 2 if destlen < 65536 else 3
    ecc_bytes = (frames + 7) // 8
    header_bytes = ecc_bytes + complen_bytes
    if len(comp) < header_bytes:
        raise ValueError("CD hunk too short for header")
    complen_base = int.from_bytes(comp[ecc_bytes:ecc_bytes + complen_bytes], "big")
    if complen_base > len(comp) - header_bytes:
        raise ValueError("CD hunk complen_base overflow")
    base = comp[header_bytes:header_bytes + complen_base]
    subcode = comp[header_bytes + complen_base:]
    return frames, base, subcode


def decode_hunk(codec_tag, comp, destlen):
    """Decompress one CD hunk to DATA-only (frames * 2352 bytes), matching chdman's
    MODE2_RAW track output (subcode is discarded)."""
    tagstr = codec_tag.to_bytes(4, "big")
    frames, base, subcode = _cd_codec_split(comp, destlen)
    data_size = frames * CD_MAX_SECTOR_DATA
    if tagstr == b"cdzs":  # CD_ZSTD: base = zstd frame
        return _zstd_decode(base, data_size)
    if tagstr == b"cdzl":  # CD_DEFLATE: base = zlib stream
        try:
            return zlib.decompress(base)
        except zlib.error:
            return zlib.decompressobj(-15).decompress(base)
    if tagstr == b"cdlz":  # CD_LZMA (rare)
        raise RuntimeError("CD LZMA (cdlz) codec not supported")
    if tagstr == b"cdfl":  # CD_FLAC
        raise RuntimeError("CD FLAC (cdfl) codec not supported by this extractor")
    raise RuntimeError(f"unsupported CD codec tag: {tagstr!r}")

# --- header parse ---
def parse_header(data):
    if data[0:8] != b"MComprHD":
        raise ValueError("not a CHD file")
    hdrlen = u32be(data, 8)
    if hdrlen != 124:
        raise ValueError(f"unsupported header length {hdrlen}")
    version = u32be(data, 12)
    if version != 5:
        raise ValueError(f"unsupported CHD version {version}")
    compression = [u32be(data, 16), u32be(data, 20), u32be(data, 24), u32be(data, 28)]
    logicalbytes = u64be(data, 32)
    mapoffset = u64be(data, 40)
    metaoffset = u64be(data, 48)
    hunkbytes = u32be(data, 56)
    unitbytes = u32be(data, 60)
    hunkcount = (logicalbytes + hunkbytes - 1) // hunkbytes
    unitcount = (logicalbytes + unitbytes - 1) // unitbytes
    return {
        "version": version, "compression": compression,
        "logicalbytes": logicalbytes, "mapoffset": mapoffset,
        "metaoffset": metaoffset, "hunkbytes": hunkbytes,
        "unitbytes": unitbytes, "hunkcount": hunkcount, "unitcount": unitcount,
    }

# --- map decompress ---
COMPRESSION_TYPE_0 = 0
COMPRESSION_TYPE_1 = 1
COMPRESSION_TYPE_2 = 2
COMPRESSION_TYPE_3 = 3
COMPRESSION_NONE = 4
COMPRESSION_SELF = 5
COMPRESSION_PARENT = 6
COMPRESSION_RLE_SMALL = 7
COMPRESSION_RLE_LARGE = 8
COMPRESSION_SELF_0 = 9
COMPRESSION_SELF_1 = 10
COMPRESSION_PARENT_SELF = 11
COMPRESSION_PARENT_0 = 12
COMPRESSION_PARENT_1 = 13

def decompress_map(data, hdr):
    mapoffset = hdr["mapoffset"]
    if mapoffset == 0:
        raise ValueError("no map offset")
    rawbuf = data[mapoffset:mapoffset + 16]
    mapbytes = u32be(rawbuf, 0)
    firstoffs = u48be(rawbuf, 4)
    mapcrc = u16be(rawbuf, 10)
    lengthbits = rawbuf[12]
    selfbits = rawbuf[13]
    parentbits = rawbuf[14]
    compressed = data[mapoffset + 16: mapoffset + 16 + mapbytes]
    br = BitReader(compressed + b"\x00" * 16)  # pad to avoid end-of-data overflow
    dec = HuffmanDecoder(16, 8, br)

    hunkcount = hdr["hunkcount"]
    hunkbytes = hdr["hunkbytes"]
    unitbytes = hdr["unitbytes"]

    # Pass 1: compression types
    types = []
    lastcomp = 0
    repcount = 0
    for _ in range(hunkcount):
        if repcount > 0:
            types.append(lastcomp)
            repcount -= 1
        else:
            val = dec.decode_one(br)
            if val == COMPRESSION_RLE_SMALL:
                types.append(lastcomp)
                repcount = 2 + dec.decode_one(br)
            elif val == COMPRESSION_RLE_LARGE:
                types.append(lastcomp)
                repcount = 2 + 16 + (dec.decode_one(br) << 4) + dec.decode_one(br)
            else:
                lastcomp = val
                types.append(val)

    # Pass 2: length / offset / crc per hunk
    curoffset = firstoffs
    last_self = 0
    last_parent = 0
    entries = []  # (type, length, offset, crc)
    for hunknum in range(hunkcount):
        t = types[hunknum]
        offset = curoffset
        length = 0
        crc = 0
        if t in (COMPRESSION_TYPE_0, COMPRESSION_TYPE_1, COMPRESSION_TYPE_2, COMPRESSION_TYPE_3):
            length = br.read(lengthbits)
            curoffset += length
            crc = br.read(16)
        elif t == COMPRESSION_NONE:
            length = hunkbytes
            curoffset += length
            crc = br.read(16)
        elif t == COMPRESSION_SELF:
            last_self = offset = br.read(selfbits)
        elif t == COMPRESSION_PARENT:
            offset = br.read(parentbits)
            last_parent = offset
        elif t == COMPRESSION_SELF_1:
            last_self += 1
            t = COMPRESSION_SELF
            offset = last_self
        elif t == COMPRESSION_SELF_0:
            t = COMPRESSION_SELF
            offset = last_self
        elif t == COMPRESSION_PARENT_SELF:
            t = COMPRESSION_PARENT
            last_parent = offset = (hunknum * hunkbytes) // unitbytes
        elif t == COMPRESSION_PARENT_1:
            last_parent += hunkbytes // unitbytes
            t = COMPRESSION_PARENT
            offset = last_parent
        elif t == COMPRESSION_PARENT_0:
            t = COMPRESSION_PARENT
            offset = last_parent
        else:
            raise ValueError(f"unknown compression type {t}")
        entries.append((t, length, offset, crc))

    # Validate map CRC
    rawmap = bytearray()
    for (t, length, offset, crc) in entries:
        rawmap += struct.pack(">B", t)
        rawmap += struct.pack(">I", length)[1:]  # u24be
        rawmap += struct.pack(">Q", offset)[2:]  # u48be
        rawmap += struct.pack(">H", crc)
    if crc16(bytes(rawmap)) != mapcrc:
        raise ValueError("map CRC mismatch (decode error)")
    return entries

# --- CHT2 track metadata (ASCII key:value blobs in the metadata section) ---
def parse_cht2(data, hdr):
    mo = hdr["metaoffset"]
    window = data[mo:mo + 16384]
    tracks = []
    for m in re.finditer(
            rb"TRACK:(\d+)\s+TYPE:(\w+)\s+SUBTYPE:(\w+)\s+FRAMES:(\d+)\s+PREGAP:(\d+)",
            window):
        tracks.append({
            "track": int(m.group(1)),
            "type": m.group(2).decode(),
            "subtype": m.group(3).decode(),
            "frames": int(m.group(4)),
            "pregap": int(m.group(5)),
        })
    return tracks


def extract_track(chd_path, out_path, track=1):
    """Stream the given MODE2_RAW track to out_path as a raw .bin (data-only,
    subcode dropped), matching chdman extractcd for single-track raw discs.

    Returns the number of bytes written.
    """
    f = open(chd_path, "rb")
    try:
        data = mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)
    except ValueError:
        raise RuntimeError("CHD file is empty")
    try:
        hdr = parse_header(data)
        entries = decompress_map(data, hdr)
        tracks = parse_cht2(data, hdr)
        if not tracks:
            raise RuntimeError("no CHT2 track metadata found in CHD")
        tgt = next((t for t in tracks if t["track"] == track), None)
        if tgt is None:
            raise RuntimeError(f"track {track} not in CHT2 (have: {[t['track'] for t in tracks]})")
        if tgt["type"] != "MODE2_RAW":
            raise RuntimeError(f"unsupported track type {tgt['type']!r}; extractor handles MODE2_RAW only")

        # Frame offset of this track within the logical (data-only) stream.
        start = 0
        for t in tracks:
            if t["track"] == track:
                start += t["pregap"]
                break
            start += t["frames"] + t["pregap"]
        end = start + tgt["frames"]

        hunkbytes = hdr["hunkbytes"]
        logicalbytes = hdr["logicalbytes"]
        compression = hdr["compression"]

        written_frames = 0
        frame_cursor = 0
        with open(out_path, "wb") as out:
            for hunknum in range(hdr["hunkcount"]):
                t, length, offset, _crc = entries[hunknum]
                expected = min(hunkbytes, logicalbytes - hunknum * hunkbytes)
                hunk_frames = expected // CD_FRAME_SIZE
                hunk_lo = frame_cursor
                hunk_hi = frame_cursor + hunk_frames
                frame_cursor = hunk_hi
                lo = max(hunk_lo, start)
                hi = min(hunk_hi, end)
                if hi <= lo:
                    continue  # hunk lies wholly outside the target track
                if t in (COMPRESSION_TYPE_0, COMPRESSION_TYPE_1,
                         COMPRESSION_TYPE_2, COMPRESSION_TYPE_3):
                    res = decode_hunk(compression[t], data[offset:offset + length], expected)
                elif t == COMPRESSION_NONE:
                    # stored as raw units (2448/frame); drop subcode -> 2352/frame
                    full = data[offset:offset + length]
                    res = b"".join(full[f * CD_FRAME_SIZE: f * CD_FRAME_SIZE + CD_MAX_SECTOR_DATA]
                                   for f in range(hunk_frames))
                elif t in (COMPRESSION_SELF, COMPRESSION_PARENT,
                           COMPRESSION_SELF_0, COMPRESSION_SELF_1,
                           COMPRESSION_PARENT_SELF, COMPRESSION_PARENT_0,
                           COMPRESSION_PARENT_1):
                    raise RuntimeError(
                        "CHD map uses SELF/PARENT (deduplicated) hunk references, "
                        "which this streaming extractor does not support")
                else:
                    raise ValueError(f"cannot read hunk type {t}")
                b0 = (lo - hunk_lo) * CD_MAX_SECTOR_DATA
                b1 = (hi - hunk_lo) * CD_MAX_SECTOR_DATA
                out.write(res[b0:b1])
                written_frames += hi - lo
        if written_frames != tgt["frames"]:
            raise RuntimeError(f"wrote {written_frames} frames, expected {tgt['frames']}")
        return written_frames * CD_MAX_SECTOR_DATA
    finally:
        data.close()
        f.close()


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        sys.exit(1)
    inp, outp = sys.argv[1], sys.argv[2]
    track = int(sys.argv[3]) if len(sys.argv) > 3 else 1
    n = extract_track(inp, outp, track)
    print(f"extracted track {track}: {n} bytes -> {outp}")


if __name__ == "__main__":
    main()
