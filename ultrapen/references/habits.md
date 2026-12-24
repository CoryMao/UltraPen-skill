# 参数说明 / Parameters

图形编辑器（`hwcs.py editor`）里的每个控件、每个书写习惯参数是什么意思，改了会怎样，配示例图。
What every control of the graphical editor and every writing habit means, with pictures.

- [x 高 / x-height](#x-高--x-height)
- [编辑器里的控件 / Editor controls](#编辑器里的控件--editor-controls)
- [九个滑块，带示例图 / The nine sliders, with pictures](#九个滑块带示例图--the-nine-sliders-with-pictures)
- [全部书写习惯 / All writing habits](#全部书写习惯--all-writing-habits)
- [整张纸的笔迹设置 / Sheet-wide pen settings](#整张纸的笔迹设置--sheet-wide-pen-settings)
- [在哪里改 / Where to set them](#在哪里改--where-to-set-them)

## x 高 / x-height

大多数数值的单位是 **x 高**：小写字母 x 的高度。整张纸的字号就是 1 个 x 高等于多少毫米（编辑器顶上显示，
例如 "x 高 1.45 mm"）。所以 `word_space` = 0.58 表示两个词之间空 0.58 个 x 字母那么高的距离，字号变了，
间距跟着按比例变。没有写单位的数值是比例（如 1.2 = 大 20%）或角度（`jit_rot`，度）。

Most values are in **x-heights**: the height of a small letter x. The sheet's handwriting size is how many
millimetres one x-height is (shown at the top of the editor, e.g. "x-height 1.45 mm"), so `word_space` = 0.58
means a gap of 0.58 of an x between two words, at any size. Values without a unit are ratios (1.2 = 20% bigger)
or, for `jit_rot`, degrees.

## 编辑器里的控件 / Editor controls

点一个元素（标题、段落、要点、公式、图）后右边出现这些控件；没选元素时是"整张纸"的控件。每个控件
对应 `edits.json` 里的一种修改（见 [edits.md](edits.md)），也可以直接用一句话告诉 AI。

Click an element (heading, paragraph, bullet, formula, figure) for these controls; with nothing selected the
panel shows the whole-sheet controls. Each control is one op of `edits.json` ([edits.md](edits.md)); you can
also just say it to the agent.

| 控件 Control | 作用 What it does | 例子 Example | 修改 op |
|---|---|---|---|
| 字号：锁定 / 重新适配<br>Size: lock / fit again | 锁定后改一处不会让整张纸变大变小；"重新适配"按页数重新找最大字号。<br>Locked, one change does not resize the sheet; "fit again" searches the biggest size for the pages again. | 删了几段想让字变大：点"重新适配"。<br>Deleted a few paragraphs and want bigger writing: "fit again". | `--unlock` |
| 按类型上色<br>Colour by kind | 选一种类型（如小标题）再点颜色，全篇这一类都换色。<br>Pick a kind, then a colour: every element of that kind. | 所有小标题改成深蓝。<br>All subsections dark blue. | `color` + `kind` |
| 全篇换字形<br>Glyph variant everywhere | 输入一个字符，从字库里它的几种写法里挑一种，全篇都用它。<br>Type a character, pick one of its variants in the library, used everywhere. | 不喜欢某个 a 的写法。<br>One way of writing a looks wrong. | `variant` |
| 书写习惯（全篇）<br>Writing habits | 九个滑块，见下一节。<br>Nine sliders, see below. | 字写松一点。<br>Write a bit airier. | `hand` |
| 颜色<br>Colour | 这一块的墨水颜色。<br>Ink colour of this element. | #12 改成红色。<br>#12 in red. | `color` |
| 大小<br>Size | 这一块相对整张纸的字号：1.20 = 大 20%，0.80 = 小 20%，行距跟着变（0.3–3）。<br>Size of this element relative to the sheet: 1.20 = 20% bigger; its line height follows (0.3-3). | 这条公式写大一点：1.2。<br>This formula a bit bigger: 1.2. | `size` |
| 间距：上方 / 下方<br>Space: before / after | 在这一块上方或下方额外加空白，单位 x 高；负数收紧。<br>Extra space above / below, in x-heights; negative tightens. | 标题下面多空半行：下方 0.5。<br>Half a line more under a heading: after 0.5. | `space` |
| 位置：新的一栏 / 新的一页 / 上移 / 下移<br>Position | 从下一栏或下一页开始（后面的内容跟着走）；上移、下移和相邻块换位置。<br>Start the next column or page (what follows moves too); up / down swap with the neighbour. | 让"Bayes"这节从新的一栏开始。<br>Start the "Bayes" section in a new column. | `break`, `move` |
| 重写：整块 / 一个词 / 公式第 n 行<br>Draw anew | 随机重写：换一组字形和抖动，内容和位置不变。可以反复点。<br>Draw again at random: other variants and jitter, same text and place. Repeatable. | 某个词写得难看，点它重写。<br>One word looks off: click it. | `reroll` |
| 换字形（只这一块）<br>Glyph variant (this block) | 同"全篇换字形"，只用在这一块。<br>As above, in this block only. | | `variant` + `id` |
| 文字<br>Text | 改这一块的内容（markup，公式行以 `$$` 开头，见 [markup.md](markup.md)）。<br>Change the text (markup; formula lines start with `$$`). | 改错字。<br>Fix a typo. | `text` |
| 图宽<br>Figure width | 图占这一栏宽度的比例：0.6 = 栏宽的 60%。<br>Share of the column width: 0.6 = 60%. | | `figure` |
| 删除 / 在后面插入<br>Delete / insert after | 删掉这一块；在它后面插入新的 markup。<br>Remove this element; insert new markup after it. | | `delete`, `insert` |

底部"待提交的修改"列出还没应用的修改。离线时点"生成修改代码"，把代码发给 AI；在自己电脑上用
`hwcs.py editor --serve` 打开时点"应用并重排"直接重画。颜色能当场预览，其他修改要重排后才看得到。

"Changes to apply" lists what is not applied yet. Offline, "Make the code" and send it to the agent; opened with
`hwcs.py editor --serve` on your computer, "Apply and re-render" redraws directly. Colours preview at once, other
changes show after re-rendering.

## 九个滑块，带示例图 / The nine sliders, with pictures

每张图写同一段话三遍：参数调低、默认、调高，随机抽样完全相同，所以三行之间只有这个参数不同。图里的字是
DejaVu Sans 字体（不是谁的手写），只用来看参数的效果。编辑器里滑块的起点是**这张纸现在用的值**
（你的字库校准值 `style.json`，加上 `config.json` 和已有修改），所以可能和这里的默认值不一样。

Each picture writes the same text three times: the habit low, at its default and high, with the same random
draws, so only the habit differs between the rows. The glyphs are the DejaVu Sans font, only to show the effect.
In the editor a slider starts at **the value the sheet uses now** (your library's calibration in `style.json`,
plus `config.json` and earlier edits), which can differ from the default here.

### 词间距 · word space · `word_space`

默认 0.58，滑块 0.2–1.6。两个词之间空多宽（x 高）。调大更松散，调小更紧凑、字也能写大一点。整张纸太挤、词和词连成一片时调大；想让字整体写大一点（未锁定字号时）就调小。

Default 0.58, slider 0.2-1.6. Space between two words (x-heights). Larger is airier; smaller is tighter and lets the writing be bigger. Raise it when words run together; lower it to win room so the fit can write bigger (when the size is not locked).

![word_space: low, default, high](images/habits/word_space.png)

### 字间距 · letter space · `letter_space`

默认 0.09，滑块 0–0.4。每个字母后面额外多空的宽度（x 高）。调大字母分得更开。字母挤在一起、互相碰到时调大一点；一般 0.05–0.15 之间。

Default 0.09, slider 0-0.4. Extra space after every letter (x-heights). Larger spreads the letters apart. Raise it a little when letters touch; usually 0.05-0.15.

![letter_space: low, default, high](images/habits/letter_space.png)

### 整体倾斜 · slant · `slant`

默认 0，滑块 -0.3–0.3。所有字额外向右（正）或向左（负）倾斜，数值是倾斜角的正切：0.1 约 6 度。字整体往右倒就调成负数把它扶正，想更斜就调成正数。

Default 0, slider -0.3-0.3. Extra lean of every glyph, right (+) or left (-), as the tangent of the angle: 0.1 is about 6 degrees. Make it negative to stand right-leaning writing up, positive to lean it more.

![slant: low, default, high](images/habits/slant.png)

### 行的倾斜 · line tilt · `line_tilt`

默认 0.004，滑块 0–0.02。每一行随机向上或向下斜的坡度：0.005 表示每写 1 个 x 高宽度，升降 0.005 个 x 高。调大行会明显歪。这是每一行随机的坡度，不是整页一起歪。效果很细，0.02 已经是滑块最大值。

Default 0.004, slider 0-0.02. Random slope of each line: 0.005 rises or falls 0.005 x-height per x-height of writing. Larger makes lines visibly crooked. A random slope per line, not the whole page. The effect is subtle; 0.02 is the slider maximum.

![line_tilt: low, default, high](images/habits/line_tilt.png)

### 字的随机转角 · letter rotation · `jit_rot`

默认 1，滑块 0–3。每个字随机转一点的角度（度）。调大字会东倒西歪。0 表示每个字都端端正正；调大更像随手写，太大像喝醉。

Default 1, slider 0-3. How much each letter is randomly turned (degrees). Larger looks more tipsy. 0 keeps every letter upright; more looks casual, too much looks drunk.

![jit_rot: low, default, high](images/habits/jit_rot.png)

### 字的大小起伏 · letter size wobble · `jit_size`

默认 0.045，滑块 0–0.12。每个字随机变大变小的幅度（相对大小）。0.05 约 ±5%。0 表示同一个字每次一样大；默认约 ±4.5%。

Default 0.045, slider 0-0.12. How much each letter randomly grows or shrinks (relative). 0.05 is about ±5%. 0 writes every letter the same size; the default is about ±4.5%.

![jit_size: low, default, high](images/habits/jit_size.png)

### 词的上下起伏 · word bounce · `word_dy`

默认 0.05，滑块 0–0.15。每个词整体随机高一点或低一点的幅度（x 高）。其中一部分是整行的平滑漂移（见 drift_share）。一行里的词高低不齐的程度。默认一半是整行慢慢漂（drift_share），一半是每个词自己跳。

Default 0.05, slider 0-0.15. How far each word as a whole sits higher or lower (x-heights). Part of it is a smooth drift of the line (see drift_share). How uneven the words of a line sit. By default half of it is a slow drift of the line (drift_share), half each word on its own.

![word_dy: low, default, high](images/habits/word_dy.png)

### 上下标大小 · script size · `script_scale`

默认 0.74，滑块 0.5–1。上标、下标相对正文的大小。0.7 是正文的 70%。上下标看着太大就调小。数字另外乘 script_digit。

Default 0.74, slider 0.5-1. Size of sub- and superscripts relative to the body. 0.7 is 70% of the body size. Lower it when sub- and superscripts look too big. Digits are scaled again by script_digit.

![script_scale: low, default, high](images/habits/script_scale.png)

### 关系符号两边的空 · space around relations · `rel_space`

默认 0.42，滑块 0.1–1。= ≤ → ∈ 这类符号两边各空多宽（x 高）。调大公式更舒展。等号、小于等于、箭头两边的空。公式太挤调大，太散调小。加减号两边的空是 bin_space。

Default 0.42, slider 0.1-1. Space on each side of = ≤ → ∈ and similar (x-heights). Larger spreads formulas out. Space around =, ≤, →. Raise it when formulas look cramped. Space around + − is bin_space.

![rel_space: low, default, high](images/habits/rel_space.png)

## 全部书写习惯 / All writing habits

编辑器只放了最常用的九个；其余的可以用一句话让 AI 改，或写进 `config.json` 的 `"hand"`。
The editor has sliders for the nine most used; set the rest by asking the agent or in `config.json` `"hand"`.

**文字间距和大小 / Text spacing and size**

| 参数 Key | 名称 Name | 默认 Default | 说明 Meaning |
|---|---|---|---|
| `word_space` | 词间距<br>word space | 0.58 | 两个词之间空多宽（x 高）。调大更松散，调小更紧凑、字也能写大一点。<br>Space between two words (x-heights). Larger is airier; smaller is tighter and lets the writing be bigger. |
| `letter_space` | 字间距<br>letter space | 0.09 | 每个字母后面额外多空的宽度（x 高）。调大字母分得更开。<br>Extra space after every letter (x-heights). Larger spreads the letters apart. |
| `word_space_jitter` | 词间距的随机变化<br>word space jitter | 0.07 | 每个词间距随机多一点或少一点的幅度（x 高）。0 表示所有词间距一样。<br>How much each word space varies at random (x-heights). 0 makes every word space the same. |
| `width_scale` | 字宽<br>glyph width | 1 | 所有字横向拉宽或压窄的比例。1 是原样，0.9 是窄 10%。<br>Horizontal scale of every glyph. 1 is as written, 0.9 is 10% narrower. |
| `slant` | 整体倾斜<br>slant | 0 | 所有字额外向右（正）或向左（负）倾斜，数值是倾斜角的正切：0.1 约 6 度。<br>Extra lean of every glyph, right (+) or left (-), as the tangent of the angle: 0.1 is about 6 degrees. |

**随机起伏（每个字、每个词、每一行） / Randomness (per letter, word, line)**

| 参数 Key | 名称 Name | 默认 Default | 说明 Meaning |
|---|---|---|---|
| `jit_size` | 字的大小起伏<br>letter size wobble | 0.045 | 每个字随机变大变小的幅度（相对大小）。0.05 约 ±5%。<br>How much each letter randomly grows or shrinks (relative). 0.05 is about ±5%. |
| `jit_width` | 字的宽窄起伏<br>letter width wobble | 0.05 | 每个字随机变宽变窄的幅度（相对宽度）。<br>How much each letter randomly gets wider or narrower (relative). |
| `jit_y` | 字的上下跳动<br>letter bounce | 0.05 | 每个字随机偏离基线上下的幅度（x 高）。调大字会高低不齐。<br>How far each letter randomly sits above or below the baseline (x-heights). Larger looks bumpier. |
| `jit_rot` | 字的随机转角<br>letter rotation | 1 | 每个字随机转一点的角度（度）。调大字会东倒西歪。<br>How much each letter is randomly turned (degrees). Larger looks more tipsy. |
| `jit_shear` | 字的随机斜度<br>letter slant wobble | 0.02 | 每个字在整体倾斜之外随机多斜或少斜的幅度（正切）。<br>How much each letter randomly leans more or less than the overall slant (tangent). |
| `jit_space` | 字间距的随机变化<br>letter space wobble | 0.03 | 每个字母后面的空隙随机多一点或少一点的幅度（x 高）。<br>How much the gap after each letter varies at random (x-heights). |
| `word_dy` | 词的上下起伏<br>word bounce | 0.05 | 每个词整体随机高一点或低一点的幅度（x 高）。其中一部分是整行的平滑漂移（见 drift_share）。<br>How far each word as a whole sits higher or lower (x-heights). Part of it is a smooth drift of the line (see drift_share). |
| `word_shear` | 词的斜度变化<br>word slant wobble | 0.035 | 每个词整体随机多斜或少斜的幅度（正切）。<br>How much each word as a whole leans more or less (tangent). |
| `word_size` | 词的大小起伏<br>word size wobble | 0.025 | 每个词整体随机变大变小的幅度（相对大小）。<br>How much each word as a whole grows or shrinks (relative). |
| `line_tilt` | 行的倾斜<br>line tilt | 0.004 | 每一行随机向上或向下斜的坡度：0.005 表示每写 1 个 x 高宽度，升降 0.005 个 x 高。调大行会明显歪。<br>Random slope of each line: 0.005 rises or falls 0.005 x-height per x-height of writing. Larger makes lines visibly crooked. |
| `letter_gap_lo` | 字间空隙下限<br>letter gap, low end | 0 | 书写者字母之间最窄的空隙比通常窄多少（x 高，负数）；更窄的会被拉回。0 表示没量过。<br>How much narrower than usual the writer's tightest letter gap is (x-heights, negative); tighter gaps are pulled back. 0 = not measured. |
| `letter_gap_hi` | 字间空隙上限<br>letter gap, high end | 0 | 书写者字母之间最宽的空隙比通常宽多少（x 高）；更宽的会被拉回。0 表示没量过。<br>How much wider than usual the writer's widest letter gap is (x-heights); wider gaps are pulled back. 0 = not measured. |
| `word_gap_lo` | 词间空隙下限<br>word gap, low end | 0 | 同上，词与词之间（x 高，负数）。<br>The same for the gaps between words (x-heights, negative). |
| `word_gap_hi` | 词间空隙上限<br>word gap, high end | 0 | 同上，词与词之间（x 高）。<br>The same for the gaps between words (x-heights). |

**行的漂移和画的线 / Drift of lines, and drawn lines**

| 参数 Key | 名称 Name | 默认 Default | 说明 Meaning |
|---|---|---|---|
| `drift_share` | 基线漂移占比<br>baseline drift share | 0.5 | 词的上下起伏（word_dy）里有多少是整行慢慢漂离横线再回来的平滑漂移（0 到 1）。0 表示各词各跳各的。<br>How much of the word bounce (word_dy) is a smooth drift of the whole line away from the rule and back (0 to 1). 0 = every word bounces on its own. |
| `drift_len` | 漂移的长度<br>drift length | 12 | 漂移要写多长（x 高）才"忘掉"原来的位置。调大漂得更慢、弧更长。<br>How long (x-heights) the drift takes to forget where it was. Larger drifts more slowly, in longer arcs. |
| `line_slide` | 画线的起伏<br>drawn line slide | 0.14 | 画出来的线（分割线、分数线、上横线）沿着长度上下滑动的幅度（x 高）。0 是直线。<br>How far drawn lines (rules, fraction bars, overlines) slide up and down along their length (x-heights). 0 = straight. |
| `math_play` | 公式的随机变化<br>math play | 0.05 | 公式里每个排版数值（上标抬高、下标下沉、大小、间隙）每次随机变一点的幅度（相对）。0 表示同一个公式写两遍完全一样。<br>Relative noise on every math layout value (raises, drops, sizes, gaps) each time it is used. 0 = a formula written twice looks exactly the same. |

**公式：字本身 / Formulas: the glyphs themselves**

| 参数 Key | 名称 Name | 默认 Default | 说明 Meaning |
|---|---|---|---|
| `math_size` | 公式的大小<br>formula size | 1 | 公式相对周围文字的大小。1 一样大，0.9 小 10%。<br>Size of formulas relative to the text around them. 1 is the same, 0.9 is 10% smaller. |
| `math_width_scale` | 公式的字宽<br>formula glyph width | - | 公式里的字横向拉宽或压窄的比例。空着：和文字一样。<br>Horizontal scale of the glyphs in formulas. Empty: as in the text. |
| `math_slant` | 公式的倾斜<br>formula slant | - | 公式里的字额外倾斜多少（倾斜角的正切）。很多人写公式比写句子更直。空着：和文字一样。<br>Extra lean of the glyphs in formulas (tangent of the angle). Many people write formulas more upright than sentences. Empty: as in the text. |
| `math_letter_space` | 公式的字间距<br>formula letter space | - | 公式里每个字后面额外多空的宽度（x 高）。空着：和文字一样。<br>Extra space after every glyph in formulas (x-heights). Empty: as in the text. |
| `math_jit_size` | 公式的大小起伏<br>formula size wobble | - | 公式里每个字随机变大变小的幅度。空着：和文字一样。<br>How much each glyph in a formula randomly grows or shrinks. Empty: as in the text. |
| `math_jit_width` | 公式的宽窄起伏<br>formula width wobble | - | 公式里每个字随机变宽变窄的幅度。空着：和文字一样。<br>How much each glyph in a formula randomly gets wider or narrower. Empty: as in the text. |
| `math_jit_y` | 公式的上下跳动<br>formula bounce | - | 公式里每个字随机偏离基线上下的幅度（x 高）。空着：和文字一样。<br>How far each glyph in a formula randomly sits above or below the baseline (x-heights). Empty: as in the text. |
| `math_jit_rot` | 公式的随机转角<br>formula rotation | - | 公式里每个字随机转一点的角度（度）。空着：和文字一样。<br>How much each glyph in a formula is randomly turned (degrees). Empty: as in the text. |
| `math_jit_shear` | 公式的随机斜度<br>formula slant wobble | - | 公式里每个字随机多斜或少斜的幅度（正切）。空着：和文字一样。<br>How much each glyph in a formula randomly leans more or less (tangent). Empty: as in the text. |
| `math_jit_space` | 公式字间距的随机变化<br>formula letter space wobble | - | 公式里每个字后面的空隙随机多一点或少一点的幅度（x 高）。空着：和文字一样。<br>How much the gap after each glyph in a formula varies at random (x-heights). Empty: as in the text. |

**公式：上下标 / Formulas: sub- and superscripts**

| 参数 Key | 名称 Name | 默认 Default | 说明 Meaning |
|---|---|---|---|
| `axis` | 数学轴高度<br>math axis | 0.55 | 分数线、求和号中心和大括号中心的高度（x 高）。<br>Height of fraction bars and of the centre of big operators and tall brackets (x-heights). |
| `script_scale` | 上下标大小<br>script size | 0.74 | 上标、下标相对正文的大小。0.7 是正文的 70%。<br>Size of sub- and superscripts relative to the body. 0.7 is 70% of the body size. |
| `script_scale2` | 二级上下标大小<br>second-level script size | 0.82 | 上下标里面再套上下标时，相对上一级的大小。<br>Size of a script inside a script, relative to the level above. |
| `sub_factor` | 下标相对上标<br>subscript factor | 1 | 下标比上标再大或再小的比例。1 表示一样大。<br>Subscripts relative to superscripts. 1 = the same size. |
| `script_digit` | 上下标里的数字<br>digits in scripts | 0.84 | 上下标里的数字额外放大或缩小的比例。<br>Extra factor for digits in scripts. |
| `script_star` | 上下标里的星号<br>star in scripts | 1.55 | 上下标里的 * 额外放大的比例（* 本身很小）。只有一个 * 的上标（如 `C^*`）不用它，按墨迹大小贴在右上角。<br>Extra factor for '*' in scripts (the star itself is small). A superscript that is only a star (`C^*`) does not use it: it is sized by its ink and sits at the top-right corner. |
| `limit_scale` | 上下限大小<br>limit size | 0.74 | 写在求和号、max 上下方的上下限相对正文的大小。<br>Size of the limits written above and below sums and max, relative to the body. |
| `sup_min` | 上标抬高（最少）<br>superscript raise | 0.62 | 上标的基线至少抬高多少（x 高）。调大上标更高。校准时如果只量到几个数字指数，只采纳量出变化的一部分（最多 ±0.3）。只有一个 * ′ † ° 的上标不用它，直接贴在右上角。<br>How far a superscript is raised at least (x-heights). Larger puts superscripts higher. Measured on only a few digit exponents, calibration keeps part of the change (at most ±0.3). A superscript that is only * ′ † ° does not use it: it sits at the top-right corner. |
| `sup_max` | 上标抬高（最多）<br>superscript raise cap | 1 | 矮的字母后面，上标最多抬高多少（x 高）。<br>The most a superscript is raised after a short letter (x-heights). |
| `sub_drop` | 下标下沉<br>subscript drop | 0.38 | 字母后面的下标往下沉多少（x 高）。<br>How far a subscript drops after a letter (x-heights). |
| `sub_drop_op` | 算子下标下沉<br>subscript drop after operators | 0.55 | 求和号这类算子后面的下标往下沉多少（x 高）。<br>How far a subscript drops after an operator such as a sum (x-heights). |
| `supsub_up` | 上下标同时出现时的上标<br>superscript with subscript | 0.72 | 一个字同时有上标和下标时，上标抬高多少（x 高）。<br>Raise of the superscript when a base has both scripts (x-heights). |
| `supsub_dn` | 上下标同时出现时的下标<br>subscript with superscript | 0.4 | 一个字同时有上标和下标时，下标下沉多少（x 高）。<br>Drop of the subscript when a base has both scripts (x-heights). |
| `prime_scale` | 撇号大小<br>prime size | 0.95 | f′ 里撇号 ′ 的大小。<br>Size of the prime in f′. |

**公式：符号间距 / Formulas: spacing around symbols**

| 参数 Key | 名称 Name | 默认 Default | 说明 Meaning |
|---|---|---|---|
| `rel_space` | 关系符号两边的空<br>space around relations | 0.42 | = ≤ → ∈ 这类符号两边各空多宽（x 高）。调大公式更舒展。<br>Space on each side of = ≤ → ∈ and similar (x-heights). Larger spreads formulas out. |
| `bin_space` | 运算符两边的空<br>space around operators | 0.32 | + − × 这类符号两边各空多宽（x 高）。<br>Space on each side of + − × and similar (x-heights). |
| `inline_rel_space` | 行内公式：关系符号两边的空<br>inline: space around relations | - | 写在文字行里的公式，等号、不等号两边空多宽（x 高）。空着：和单独成行的公式一样。<br>Space around = and other relations of a formula in a line of text (x-heights). Empty: as in displays. |
| `inline_bin_space` | 行内公式：运算符两边的空<br>inline: space around operators | - | 写在文字行里的公式，加号、减号两边空多宽（x 高）。空着：和单独成行的公式一样。<br>Space around + and - of a formula in a line of text (x-heights). Empty: as in displays. |
| `punct_space` | 公式里标点后的空<br>space after punctuation | 0.3 | 公式里逗号、分号后面空多宽（x 高）。<br>Space after commas and semicolons in formulas (x-heights). |
| `op_space` | 函数名旁的空<br>space around function names | 0.22 | sin、max、log 这类函数名和旁边的字之间空多宽（x 高）。<br>Space between function names such as sin, max, log and their neighbours (x-heights). |

**公式：括号和范数 / Formulas: brackets and norms**

| 参数 Key | 名称 Name | 默认 Default | 说明 Meaning |
|---|---|---|---|
| `paren_min` | 圆括号最小高度<br>parenthesis height | 1.9 | ( ) 至少多高（x 高）。太矮的括号容易看成 l。<br>Minimum height of ( ) (x-heights). Short parentheses read as l. |
| `paren_drop` | 圆括号下伸<br>parenthesis drop | 0.38 | ( ) 伸到基线下面多少（x 高）。<br>How far ( ) reach below the baseline (x-heights). |
| `bracket_min` | 方括号最小高度<br>bracket height | 0 | [ ] 至少多高（x 高）。0 表示按原来写的高度。<br>Minimum height of [ ] (x-heights). 0 = as written. |
| `bracket_drop` | 方括号下伸<br>bracket drop | 0.38 | [ ] 伸到基线下面多少（x 高）。<br>How far [ ] reach below the baseline (x-heights). |
| `norm_top` | 范数竖线顶端<br>norm bar top | 1.6 | ‖ 两条竖线的顶端有多高（x 高）。<br>Top of the two strokes of ‖ (x-heights). |
| `norm_bot` | 范数竖线底端<br>norm bar bottom | 0.36 | ‖ 两条竖线伸到基线下面多少（x 高）。<br>How far the strokes of ‖ reach below the baseline (x-heights). |
| `norm_gap` | 范数竖线间距<br>norm bar gap | 0.3 | ‖ 两条竖线之间的距离（x 高）。<br>Distance between the two strokes of ‖ (x-heights). |

**公式：分数、求和、极限 / Formulas: fractions, sums, limits**

| 参数 Key | 名称 Name | 默认 Default | 说明 Meaning |
|---|---|---|---|
| `frac_scale` | 分数里字的大小<br>fraction size | 0.72 | 分子分母相对正文的大小。<br>Size of numerator and denominator relative to the body. |
| `frac_scale2` | 套在里面的分数大小<br>nested fraction size | 0.85 | 分数里面再套分数时，相对上一级的大小。<br>Size of a fraction inside a fraction, relative to the level above. |
| `frac_gap` | 分数线上下的空隙<br>fraction gap | 0.16 | 分数线和分子、分母之间空多少（x 高）。<br>Gap between the fraction bar and the numerator and denominator (x-heights). |
| `frac_over` | 分数线多出的长度<br>fraction bar overhang | 0.25 | 分数线比分子分母中较宽的那个多出多少（x 高）。<br>How much longer the bar is than the wider of numerator and denominator (x-heights). |
| `bigop_display` | 独立公式里求和号的高度<br>big operator height (display) | 2.1 | 单独成行的公式里 ∑ ∏ 有多高（x 高）。<br>Height of ∑ ∏ in formulas on their own line (x-heights). |
| `bigop_inline` | 行内求和号的高度<br>big operator height (inline) | 1.55 | 写在句子里的 ∑ ∏ 有多高（x 高）。<br>Height of ∑ ∏ inside a sentence (x-heights). |
| `limits` | 求和号上下限的位置<br>sum limits | `"auto"` | ∑ ∏ 的上下限写在哪："auto" 单独成行的公式写在上下、句子里写在右边；"below" 总是上下；"side" 总是右边。<br>Where the limits of ∑ ∏ go: "auto" above and below in displayed formulas, at the side in sentences; "below" always; "side" always at the side. |
| `op_limits` | max、lim 下标的位置<br>max/lim limits | `"auto"` | max、argmax、lim 下面的条件写在哪，取值同上。<br>Where the conditions under max, argmax and lim go; the same choices. |

## 整张纸的笔迹设置 / Sheet-wide pen settings

这三个不是书写习惯，写在 `config.json` 的最外层（和 `"hand"` 并列），不在编辑器的滑块里，也可以对 AI 说。
These three are not writing habits: they go at the top level of `config.json` (next to `"hand"`), not on the
editor's sliders; you can also ask the agent.

| 设置 Key | 默认 Default | 取值 Values | 说明 Meaning |
|---|---|---|---|
| `neat` | 0 | 0–1 | 收小字的大小和上下起伏：0 按量出来的，0.5 减半，1 完全不起伏（`jit_size`、`jit_y`、`word_size`、`word_dy`、`line_tilt` 这五个一起缩，`"hand"` 里写明的值仍然优先）。自己写的句子本来就忽大忽小时用。<br>Tames size and height wobble: 0 as measured, 0.5 halves it, 1 none (`jit_size`, `jit_y`, `word_size`, `word_dy`, `line_tilt` shrink together; values set in `"hand"` still win). For writers whose own lines wobble a lot. |
| `pen` | `"even"` | `"even"`, `"scaled"` | `"even"`：每个字都用书写者同一支笔的粗细画，不管字放大还是缩小；`"scaled"`：笔画跟着字一起放大缩小（旧效果，小字变细、大字变粗）。<br>`"even"`: every glyph in the writer's one pen width whatever its size; `"scaled"`: strokes grow and shrink with the glyph (the old look: small writing thinner, big writing bolder). |
| `bold` | `"highlight"` | `"highlight"`, `"heavy"`, `"plain"` | 正文里的 `**加粗**`：`"highlight"` 正常笔迹加黄色荧光笔划底（颜色 `colors.highlight`，黑白打印是浅灰）；`"heavy"` 把笔画加粗；`"plain"` 不做标记。标题和公式里的 `\mathbf` 照样加粗。<br>`**bold**` in text: `"highlight"` normal writing over a yellow highlighter stroke (`colors.highlight`; light grey in black-and-white print); `"heavy"` thicker strokes; `"plain"` no mark. Headings and `\mathbf` stay bold. |

例如 / e.g. `{"neat": 0.5, "pen": "even", "bold": "highlight", "hand": {"word_space": 0.7}}`

## 在哪里改 / Where to set them

后面的覆盖前面的 / later ones override earlier ones:

1. 引擎默认值（上表"默认"列）/ the engine defaults (the table's Default column);
2. 字库校准：`calibrate.py` 从你写的句子和公式量出来，存在 `LIB/style.json` / your library's calibration
   (`LIB/style.json`, measured by `calibrate.py`);
3. 以中文为主的纸：`config.json` 的 `"mixed"` 给英文和行内公式的词间距、起伏设上限 / on a sheet mainly in
   Chinese, `"mixed"` in `config.json` limits the word space and wobble of English and inline formulas
   ([markup.md](markup.md));
4. `config.json` 的 `"hand"`，例如 / in `config.json`: `"hand": {"word_space": 0.8, "script_scale": 0.7}`；公式也可以
   写进 / formulas also in `"math"`: `{"slant": 0, "size": 0.95}`;
5. 编辑器滑块、或者对 AI 说"字写紧一点"，都会变成 `edits.json` 里的一条 / the editor's sliders, or telling
   the agent "write a bit tighter", become one op in `edits.json`:
   `{"op": "hand", "set": {"word_space": 0.5}}`。

字号锁定时（第一次修改后默认锁定），调小间距不会自动把字变大；想要更大的字，再点"重新适配字号"
（`hwcs.py edit --unlock`）。
While the size is locked (after the first edit), tighter spacing does not make the writing bigger by itself;
"fit size again" (`hwcs.py edit --unlock`) does.

示例图和表格由脚本生成 / the pictures and the table are generated:
`python3 docs/tools/habit_examples.py`（图 / pictures），`python3 ultrapen/scripts/hwcs_habits.py`（表 / table）。
