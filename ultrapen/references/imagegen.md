# Filling glyph gaps with image generation

Real handwriting is always better. Use generated glyphs only for characters the user cannot or
does not want to write. Always show them which glyphs were generated.

## 1. Prepare (any harness)

```bash
python3 "$SKILL/scripts/imagegen.py" prepare --library hwcs/lib --missing hwcs/missing.txt --out hwcs/gen
#   or --chars "ψξℵ"   or --min-variants 2  (also tops up characters with < 2 real copies)
```

This writes:
- `hwcs/gen/style_reference.png`: the style to copy. When the library is calibrated (the template's sentence
  and formula pages, or `calibrate.py`), these are the writer's REAL sentence and formula lines (`LIB/natural/`), which image
  models imitate far better; otherwise lines composited from their real glyphs.
- `hwcs/gen/requests.json`: one request per character, with `char`, `prompt` and `out` (the PNG path to save).
- `hwcs/gen/prompts.md`: the same as `requests.json`, for copy-paste into a chat app if needed.

The prompt asks for the character 3 times in a row, black ink on pure white, with no grid or labels.

## 2a. Built-in image tool (preferred - no API key)

For each request:
1. Attach or load `style_reference.png` as the reference/input image. In Codex, view the file
   first so it is in context.
2. Call the image tool with the request's `prompt` exactly. Use a landscape canvas if the tool
   lets you choose (3:2, e.g. 1536x1024).
3. Save the result to the request's `out` path. Codex's built-in `image_gen` saves under
   `$CODEX_HOME/generated_images/...`, so copy the file to `out`.

Generate one request at a time, and check each image before moving on. Regenerate if it shows:
- the wrong character
- printed (typeset) letters instead of handwriting
- lines, a grid or a frame
- a coloured background
- copies touching each other

## 2b. API fallback

```bash
export OPENAI_API_KEY=...   # or GEMINI_API_KEY=...
python3 "$SKILL/scripts/imagegen.py" run hwcs/gen --provider openai            # images/edits, reference attached
python3 "$SKILL/scripts/imagegen.py" run hwcs/gen --provider gemini            # Interactions / generateContent
python3 "$SKILL/scripts/imagegen.py" run hwcs/gen --provider openai --dry-run  # just list what would be sent
```

Model names change often. The defaults are `gpt-image-2` and `gemini-3.1-flash-image`, and
`--model` overrides them. If a call fails with an HTTP 400/404 about the model, look up the
provider's current image model id and pass it with `--model`.

## 3. Ingest and review

```bash
python3 "$SKILL/scripts/imagegen.py" ingest hwcs/gen --library hwcs/lib
```

Ingest does the following:
1. Splits each image into its copies at the widest blank column gaps.
2. Scales each copy so it matches the writer's metrics. It uses the median ink box of existing
   real variants of that character if there are any, otherwise a per-class default (x-height
   letter, ascender, descender, bracket, operator...).
3. Adds the copies as source `G` with weight 0.7.

Then **view `hwcs/gen/review*.png`**:
- red line = baseline, blue = x-height.
- Check that each glyph sits right relative to these lines, and that its stroke weight is close
  to the user's.
- Disable bad ones: `libtool.py disable hwcs/lib <id>`.
- Re-run `qa.py coverage` to confirm nothing is still missing.

## Optional: hand-drawn figures

By default figures are pasted unchanged (exactly as in the original). If the user explicitly wants
sketch-style figures, you can ask the image tool to redraw a figure "as a quick pen sketch on
white paper, same labels". Then check every label and arrow against the original before using
it. Two things make this work much better:

- **Style reference for the labels.** Give the model a collage of 5-6 of the writer's real lines
  from `LIB/natural/` (pick lines with capitals, small letters, digits, a fraction and brackets),
  stacked on one white image, e.g. `hwcs/gen/handwriting_style_ref.png`. The labels then look like
  their hand instead of a generic "handwriting" font.
- **Clean white before use.** Generated images, JPEGs above all, have a near-white background with
  compression noise (values around 245-254). Pasted as is, it shows as a faint grey box and the
  automatic trim keeps the margins. Before putting a figure into `hwcs/figures/`, whiten near-white
  pixels and crop tight (the renderer itself only whitens 248 and up):

  ```bash
  python3 - fig.png <<'PY'
  import sys; from PIL import Image, ImageOps
  p = sys.argv[1]; im = Image.open(p).convert('RGB')
  im = im.point(lambda v: 255 if v >= 242 else v)                        # near-white -> white
  box = ImageOps.invert(im.convert('L')).getbbox()
  im.crop(box).save(p.rsplit('.', 1)[0] + '.png')                         # PNG: no new JPEG noise
  PY
  ```

  Then point the `[fig ...]` line at the `.png`.
