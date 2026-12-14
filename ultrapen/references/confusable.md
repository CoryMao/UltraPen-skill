
# Targeted handwriting practice

Run `hwcs.py --work DIR supplement --confusable --copies 4 --threshold 0.90`.
This compares variants of commonly confused glyph pairs against the full sheet inventory,
including symbols near the end of long formulas. It skips generated and synthetic variants.
A lower threshold (0–1) includes more pairs. Suggested glyph ids favor representative samples
distinct from their rivals. Review them before using a `variant` edit. If needed, fill the
generated template (1–5 copies per glyph) and ingest it as usual. Normal renders skip ranking.
