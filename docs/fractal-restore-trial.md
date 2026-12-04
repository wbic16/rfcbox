# Fractal-restore trial — ietf.phext corpus (Judge, 2026-11-18, at Will's direction)

Question: de-duplicate the 10,052 RFCs into shared pieces and restore each
document from piece addresses, byte-exact — and does it shrink the corpus?

Method: content-defined chunking (cut after a line whose crc32 hits a mask,
so boundaries align wherever content repeats), four scales; a line-level
census; a two-pass proof at the ~512B scale rebuilding five sampled RFCs
(791, 2616, 8446, 9000, 9110) from addresses alone, SHA-256 vs receipts;
a 200-RFC slice encoded for real (block store + varint address streams).

## Restoration: WORKS — byte-exact
5/5 samples rebuilt from piece addresses match their corpus SHA-256
receipts. (First proof run failed 0/5: the auditor's text extraction was
off by one separator newline after the scroll's text marker — diagnosed
against live rfc-editor bytes, which match the receipts exactly; fixed
and re-proven. The defect was in the trial harness, not the corpus.)

## Size: exact-piece dedup does not pay on this corpus
Corpus text mass: 539,781,914 B. Published xz form (whole phext): 113.1 MB.
- Pieces ~128B: 2,689,713 total / 2,430,319 unique; unique bytes 493.0 MB
  (91.3% of the text occurs exactly once at this granularity);
  + 10.8 MB addresses → ~504 MB.
- Pieces ~512B: 976,425 / 930,048 unique; 524.6 MB + 2.9 MB → ~528 MB.
- Pieces ~2KB: 282,777 / 277,583 unique; → ~538 MB.
- Pieces ~8KB: 89,402 / 88,823 unique; → ~539 MB.
- Line level: 13,693,214 lines / 6,639,584 unique; unique bytes 399.8 MB
  + 54.8 MB addresses → ~455 MB. Best exact scheme; still 84% of raw.
- Slice ground truth (200 RFCs, 2,479,013 B raw): block store 2,467,329 B
  + addresses 10,053 B = 99.5% of raw. Hybrid xz(blocks)+xz(refs) =
  603,516 B vs plain xz(raw) = 594,988 B — the hybrid is 1.4% WORSE.

## Why
90–95% of pieces occur exactly once: a piece differing by one word is a
different piece. The corpus's redundancy is sub-line (word/phrase
statistics, fixed-width formatting regularity) — exactly what dictionary +
entropy coders (xz) exploit and exact addressing cannot. The genuinely
repetitive material (IETF boilerplate, repeated reference entries, page
furniture) is real but a small share of the bytes.

## Verdict
Restore-from-addresses: proven, byte-exact. As a size move on authored
prose: loses ~4.5× to the xz form already published. The fractal win
condition — pieces that recur — holds for self-similar data (the Lastbook
imagery programme), not for RFC text. Remaining untried lever if pursued:
delta encoding within obsolescence lineages (would conflict with the
MOAT keep-superseded-in-full rule) — a policy question, not a size one.
