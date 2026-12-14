
# Optional print proof

Run `hwcs.py --work DIR proof --dpi 300 --mono --contrast 1.15 --stroke 0.025 --safe 9 --flip short`.
`proof/300/proof.pdf` and `proof.json` are separate from the normal render. Read the warnings,
measurements in millimetres and block ids. Choose 300 or 600 dpi, contrast 1–2 and additional stroke
width 0–0.15 mm. Short or long edge refers to turning the page sideways. The program checks the
requested edge and does not rotate the back. Check the printer dialog and test one physical sheet.

To include review metrics in a regular render, set `"review": true` in config.json.
Default review thresholds are `safe_mm` 8, `min_ink_mm` 0.65 and `max_script_ratio` 0.80.
The report flags small ink, unplaced blocks, margins, possible uncovered radicals and oversized side
scripts. These heuristics cannot verify the math or detect omitted source paragraphs. The proof
checks collisions at 200 dpi before optional enhancement and measures edge clearance afterward.
Inspect fine strokes by eye. Normal renders skip the added measurements by default.
