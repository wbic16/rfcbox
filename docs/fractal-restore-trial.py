#!/usr/bin/env python3
"""Fractal-restore trial over the ietf.phext corpus (Judge, 2026-11-18).

Question: can the RFC texts be stored as an ecosystem of shared pieces,
each document restored from piece addresses alone, byte-exact?

Method: content-defined chunking (cut after a line whose crc32 hits a mask;
boundaries align across documents wherever content repeats).
- census <mask>: total pieces, unique pieces, unique bytes, address-stream
  estimate for the whole corpus. Nothing stored but hashes.
- proof: two passes at the ~512B scale. Pass A assigns piece ids in
  first-appearance order and records the address sequences of five sampled
  RFCs and of a 200-RFC slice. Pass B stores only the pieces those sequences
  reference, rebuilds the samples from addresses alone, and SHA-256-checks
  them against the corpus receipts; writes the slice's real block store +
  address stream to disk for size comparison against plain xz.
"""
import hashlib, json, os, sys, zlib

sys.path.insert(0, '/home/hatch/workspace/phext')
import parse_phext

SRC = json.load(open('/home/hatch/workspace/phext/ietf-source.json'))
BY_COORD = {e['coordinate']: e for e in SRC['entries']}
MARKER = '--- RFC TEXT AS SERVED BY THE RFC EDITOR ---'
OUT = os.path.expanduser('~/workspace/judgement-division/fractal-try')
os.makedirs(OUT, exist_ok=True)
MASK = 0b111  # cut probability ~1/8 per line -> ~512B pieces

def texts():
    for coord, body in parse_phext.parse('/home/hatch/workspace/phext/ietf.phext'):
        e = BY_COORD.get(coord)
        if not e or e['fetch_status'] != 'ok':
            continue
        i = body.find(MARKER)
        if i < 0:
            continue
        j = body.find('\n', i)
        text = body[j + 1:]
        if text.startswith('\n'):
            text = text[1:]  # one separator blank line after the marker
        yield e, text.encode('utf-8', 'surrogateescape')

def chunks(text, mask, min_lines=3, max_lines=400):
    lines = text.split(b'\n')
    buf = []
    for ln in lines:
        buf.append(ln)
        if (len(buf) >= min_lines and (zlib.crc32(ln) & mask) == mask) or len(buf) >= max_lines:
            yield b'\n'.join(buf)
            buf = []
    if buf:
        yield b'\n'.join(buf)

def varint(n):
    out = bytearray()
    while True:
        b = n & 0x7F
        n >>= 7
        if n:
            out.append(b | 0x80)
        else:
            out.append(b)
            return bytes(out)

def census(mask):
    uniq = {}
    total_chunks = 0
    for e, text in texts():
        for c in chunks(text, mask):
            total_chunks += 1
            h = hashlib.sha1(c).digest()
            if h in uniq:
                uniq[h] += 1
            else:
                uniq[h] = 1
    # unique bytes need lengths; recompute cheaply from a second dict is
    # wasteful — lengths were not kept, so track them in a parallel pass:
    return total_chunks, len(uniq)

def census_full(mask):
    uniq = {}  # sha1 -> [length, count]
    total_chunks = 0
    for e, text in texts():
        for c in chunks(text, mask):
            total_chunks += 1
            h = hashlib.sha1(c).digest()
            v = uniq.get(h)
            if v:
                v[1] += 1
            else:
                uniq[h] = [len(c), 1]
    uniq_bytes = sum(v[0] for v in uniq.values())
    import math
    idb = max(1, math.ceil(math.log2(max(2, len(uniq))) / 7))
    return dict(mask=mask, total_chunks=total_chunks, unique_chunks=len(uniq),
                unique_bytes=uniq_bytes, addr_bytes_est=total_chunks * idb,
                encoded_est=uniq_bytes + total_chunks * idb)

def proof():
    samples = {9110, 9000, 8446, 2616, 791}
    hash2id = {}
    sample_seqs = {}
    slice_seqs = []
    slice_raw = 0
    # Pass A: ids + sequences only
    for e, text in texts():
        seq = []
        for c in chunks(text, MASK):
            h = hashlib.sha1(c).digest()
            i = hash2id.get(h)
            if i is None:
                i = len(hash2id)
                hash2id[h] = i
            seq.append(i)
        if e['rfc'] in samples:
            sample_seqs[e['rfc']] = (seq, e['text_sha256'])
        if len(slice_seqs) < 200:
            slice_seqs.append(seq)
            slice_raw += len(text)
    want = set()
    for seq, _ in sample_seqs.values():
        want.update(seq)
    slice_ids = set()
    for seq in slice_seqs:
        slice_ids.update(seq)
    want |= slice_ids
    # Pass B: store only wanted pieces
    store = {}
    id_of_hash = hash2id
    for e, text in texts():
        for c in chunks(text, MASK):
            h = hashlib.sha1(c).digest()
            i = id_of_hash[h]
            if i in want and i not in store:
                store[i] = c
        if len(store) == len(want):
            break
    results = {}
    for rfc, (seq, receipt) in sample_seqs.items():
        rebuilt = b'\n'.join(store[i] for i in seq)
        results[rfc] = (hashlib.sha256(rebuilt).hexdigest() == receipt)
    with open(os.path.join(OUT, 'slice.blocks'), 'wb') as bf:
        for i in sorted(slice_ids):
            bf.write(store[i])
    with open(os.path.join(OUT, 'slice.refs'), 'wb') as rf:
        for seq in slice_seqs:
            for i in seq:
                rf.write(varint(i))
            rf.write(b'\xff\xff\xff\x7f')
    with open(os.path.join(OUT, 'slice.raw'), 'wb') as rawf:
        n = 0
        for e, text in texts():
            rawf.write(text)
            rawf.write(b'\x00RFC-SEPARATOR\x00')
            n += 1
            if n >= 200:
                break
    print(json.dumps(dict(samples=results, slice_docs=len(slice_seqs),
                          slice_raw_bytes=slice_raw,
                          slice_unique_pieces=len(slice_ids),
                          slice_blocks_bytes=os.path.getsize(os.path.join(OUT, 'slice.blocks')),
                          slice_refs_bytes=os.path.getsize(os.path.join(OUT, 'slice.refs')),
                          corpus_unique_pieces=len(hash2id))))

def line_census():
    uniq = {}  # sha1 -> [length, count]
    total = 0
    for e, text in texts():
        for ln in text.split(b'\n'):
            total += 1
            h = hashlib.sha1(ln).digest()
            v = uniq.get(h)
            if v:
                v[1] += 1
            else:
                uniq[h] = [len(ln), 1]
    uniq_bytes = sum(v[0] + 1 for v in uniq.values())  # +1: newline per stored line
    import math
    idb = max(1, math.ceil(math.log2(max(2, len(uniq))) / 7))
    return dict(total_lines=total, unique_lines=len(uniq), unique_bytes=uniq_bytes,
                addr_bytes_est=total * idb, encoded_est=uniq_bytes + total * idb)

if __name__ == '__main__':
    if sys.argv[1] == 'census':
        print(json.dumps(census_full(int(sys.argv[2]))))
    elif sys.argv[1] == 'lines':
        print(json.dumps(line_census()))
    elif sys.argv[1] == 'proof':
        proof()
