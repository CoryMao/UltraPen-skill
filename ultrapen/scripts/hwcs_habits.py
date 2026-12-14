"""hwcs_habits - names and explanations of the handwriting habits (hwcs_engine.DEFAULT_HAND), in Chinese and English.

One place for what every habit means: the graphical editor shows these names and sentences next to its sliders,
references/habits.md explains them with pictures, and tests/test_editing.py checks that no habit is left out.
Units: "x-height" (x 高) is the height of a small letter such as x; most habits are measured in it.
"""

GROUPS = [
    ('text', '文字间距和大小', 'Text spacing and size'),
    ('wobble', '随机起伏（每个字、每个词、每一行）', 'Randomness (per letter, word, line)'),
    ('drift', '行的漂移和画的线', 'Drift of lines, and drawn lines'),
    ('scripts', '公式：上下标', 'Formulas: sub- and superscripts'),
    ('spacing', '公式：符号间距', 'Formulas: spacing around symbols'),
    ('delims', '公式：括号和范数', 'Formulas: brackets and norms'),
    ('fracs', '公式：分数、求和、极限', 'Formulas: fractions, sums, limits'),
]

# key: (group, 中文名, English name, 中文说明, English explanation)
HABITS = {
    'word_space': ('text', '词间距', 'word space',
                   '两个词之间空多宽（x 高）。调大更松散，调小更紧凑、字也能写大一点。',
                   'Space between two words (x-heights). Larger is airier; smaller is tighter and lets the writing be bigger.'),
    'letter_space': ('text', '字间距', 'letter space',
                     '每个字母后面额外多空的宽度（x 高）。调大字母分得更开。',
                     'Extra space after every letter (x-heights). Larger spreads the letters apart.'),
    'word_space_jitter': ('text', '词间距的随机变化', 'word space jitter',
                          '每个词间距随机多一点或少一点的幅度（x 高）。0 表示所有词间距一样。',
                          'How much each word space varies at random (x-heights). 0 makes every word space the same.'),
    'width_scale': ('text', '字宽', 'glyph width',
                    '所有字横向拉宽或压窄的比例。1 是原样，0.9 是窄 10%。',
                    'Horizontal scale of every glyph. 1 is as written, 0.9 is 10% narrower.'),
    'slant': ('text', '整体倾斜', 'slant',
              '所有字额外向右（正）或向左（负）倾斜，数值是倾斜角的正切：0.1 约 6 度。',
              'Extra lean of every glyph, right (+) or left (-), as the tangent of the angle: 0.1 is about 6 degrees.'),
    'jit_size': ('wobble', '字的大小起伏', 'letter size wobble',
                 '每个字随机变大变小的幅度（相对大小）。0.05 约 ±5%。',
                 'How much each letter randomly grows or shrinks (relative). 0.05 is about ±5%.'),
    'jit_width': ('wobble', '字的宽窄起伏', 'letter width wobble',
                  '每个字随机变宽变窄的幅度（相对宽度）。',
                  'How much each letter randomly gets wider or narrower (relative).'),
    'jit_y': ('wobble', '字的上下跳动', 'letter bounce',
              '每个字随机偏离基线上下的幅度（x 高）。调大字会高低不齐。',
              'How far each letter randomly sits above or below the baseline (x-heights). Larger looks bumpier.'),
    'jit_rot': ('wobble', '字的随机转角', 'letter rotation',
                '每个字随机转一点的角度（度）。调大字会东倒西歪。',
                'How much each letter is randomly turned (degrees). Larger looks more tipsy.'),
    'jit_shear': ('wobble', '字的随机斜度', 'letter slant wobble',
                  '每个字在整体倾斜之外随机多斜或少斜的幅度（正切）。',
                  'How much each letter randomly leans more or less than the overall slant (tangent).'),
    'jit_space': ('wobble', '字间距的随机变化', 'letter space wobble',
                  '每个字母后面的空隙随机多一点或少一点的幅度（x 高）。',
                  'How much the gap after each letter varies at random (x-heights).'),
    'word_dy': ('wobble', '词的上下起伏', 'word bounce',
                '每个词整体随机高一点或低一点的幅度（x 高）。其中一部分是整行的平滑漂移（见 drift_share）。',
                'How far each word as a whole sits higher or lower (x-heights). Part of it is a smooth drift of the line (see drift_share).'),
    'word_shear': ('wobble', '词的斜度变化', 'word slant wobble',
                   '每个词整体随机多斜或少斜的幅度（正切）。',
                   'How much each word as a whole leans more or less (tangent).'),
    'word_size': ('wobble', '词的大小起伏', 'word size wobble',
                  '每个词整体随机变大变小的幅度（相对大小）。',
                  'How much each word as a whole grows or shrinks (relative).'),
    'line_tilt': ('wobble', '行的倾斜', 'line tilt',
                  '每一行随机向上或向下斜的坡度：0.005 表示每写 1 个 x 高宽度，升降 0.005 个 x 高。调大行会明显歪。',
                  'Random slope of each line: 0.005 rises or falls 0.005 x-height per x-height of writing. Larger makes lines visibly crooked.'),
    'letter_gap_lo': ('wobble', '字间空隙下限', 'letter gap, low end',
                      '书写者字母之间最窄的空隙比通常窄多少（x 高，负数）；更窄的会被拉回。0 表示没量过。',
                      "How much narrower than usual the writer's tightest letter gap is (x-heights, negative); tighter gaps are pulled back. 0 = not measured."),
    'letter_gap_hi': ('wobble', '字间空隙上限', 'letter gap, high end',
                      '书写者字母之间最宽的空隙比通常宽多少（x 高）；更宽的会被拉回。0 表示没量过。',
                      "How much wider than usual the writer's widest letter gap is (x-heights); wider gaps are pulled back. 0 = not measured."),
    'word_gap_lo': ('wobble', '词间空隙下限', 'word gap, low end',
                    '同上，词与词之间（x 高，负数）。',
                    'The same for the gaps between words (x-heights, negative).'),
    'word_gap_hi': ('wobble', '词间空隙上限', 'word gap, high end',
                    '同上，词与词之间（x 高）。',
                    'The same for the gaps between words (x-heights).'),
    'drift_share': ('drift', '基线漂移占比', 'baseline drift share',
                    '词的上下起伏（word_dy）里有多少是整行慢慢漂离横线再回来的平滑漂移（0 到 1）。0 表示各词各跳各的。',
                    'How much of the word bounce (word_dy) is a smooth drift of the whole line away from the rule and back (0 to 1). 0 = every word bounces on its own.'),
    'drift_len': ('drift', '漂移的长度', 'drift length',
                  '漂移要写多长（x 高）才"忘掉"原来的位置。调大漂得更慢、弧更长。',
                  'How long (x-heights) the drift takes to forget where it was. Larger drifts more slowly, in longer arcs.'),
    'line_slide': ('drift', '画线的起伏', 'drawn line slide',
                   '画出来的线（分割线、分数线、上横线）沿着长度上下滑动的幅度（x 高）。0 是直线。',
                   'How far drawn lines (rules, fraction bars, overlines) slide up and down along their length (x-heights). 0 = straight.'),
    'math_play': ('drift', '公式的随机变化', 'math play',
                  '公式里每个排版数值（上标抬高、下标下沉、大小、间隙）每次随机变一点的幅度（相对）。0 表示同一个公式写两遍完全一样。',
                  'Relative noise on every math layout value (raises, drops, sizes, gaps) each time it is used. 0 = a formula written twice looks exactly the same.'),
    'axis': ('scripts', '数学轴高度', 'math axis',
             '分数线、求和号中心和大括号中心的高度（x 高）。',
             'Height of fraction bars and of the centre of big operators and tall brackets (x-heights).'),
    'script_scale': ('scripts', '上下标大小', 'script size',
                     '上标、下标相对正文的大小。0.7 是正文的 70%。',
                     'Size of sub- and superscripts relative to the body. 0.7 is 70% of the body size.'),
    'script_ink_max': ('scripts', '上下标字高上限', 'script ink height cap',
                       '按主字符实际笔迹高度限制普通上下标。0 关闭，0.74 表示最高 74%。独立的大运算符上下限另排。',
                       'Limit ordinary side scripts relative to the visible parent height. 0 disables the cap. 0.74 caps them at 74%. Stacked limits use separate sizing.'),
    'script_scale2': ('scripts', '二级上下标大小', 'second-level script size',
                      '上下标里面再套上下标时，相对上一级的大小。',
                      'Size of a script inside a script, relative to the level above.'),
    'sub_factor': ('scripts', '下标相对上标', 'subscript factor',
                   '下标比上标再大或再小的比例。1 表示一样大。',
                   'Subscripts relative to superscripts. 1 = the same size.'),
    'script_digit': ('scripts', '上下标里的数字', 'digits in scripts',
                     '上下标里的数字额外放大或缩小的比例。',
                     'Extra factor for digits in scripts.'),
    'script_star': ('scripts', '上下标里的星号', 'star in scripts',
                    '上下标里的 * 额外放大的比例（* 本身很小）。只有一个 * 的上标（如 `C^*`）不用它，按墨迹大小贴在右上角。',
                    "Extra factor for '*' in scripts (the star itself is small). A superscript that is only a star (`C^*`) does not "
                    "use it: it is sized by its ink and sits at the top-right corner."),
    'limit_scale': ('scripts', '上下限大小', 'limit size',
                    '写在求和号、max 上下方的上下限相对正文的大小。',
                    'Size of the limits written above and below sums and max, relative to the body.'),
    'sup_min': ('scripts', '上标抬高（最少）', 'superscript raise',
                '上标的基线至少抬高多少（x 高）。调大上标更高。校准时如果只量到几个数字指数，只采纳量出变化的一部分'
                '（最多 ±0.3）。只有一个 * ′ † ° 的上标不用它，直接贴在右上角。',
                'How far a superscript is raised at least (x-heights). Larger puts superscripts higher. Measured on only '
                'a few digit exponents, calibration keeps part of the change (at most ±0.3). A superscript that is '
                'only * ′ † ° does not use it: it sits at the top-right corner.'),
    'sup_max': ('scripts', '上标抬高（最多）', 'superscript raise cap',
                '矮的字母后面，上标最多抬高多少（x 高）。',
                'The most a superscript is raised after a short letter (x-heights).'),
    'sub_drop': ('scripts', '下标下沉', 'subscript drop',
                 '字母后面的下标往下沉多少（x 高）。',
                 'How far a subscript drops after a letter (x-heights).'),
    'sub_drop_op': ('scripts', '算子下标下沉', 'subscript drop after operators',
                    '求和号这类算子后面的下标往下沉多少（x 高）。',
                    'How far a subscript drops after an operator such as a sum (x-heights).'),
    'supsub_up': ('scripts', '上下标同时出现时的上标', 'superscript with subscript',
                  '一个字同时有上标和下标时，上标抬高多少（x 高）。',
                  'Raise of the superscript when a base has both scripts (x-heights).'),
    'supsub_dn': ('scripts', '上下标同时出现时的下标', 'subscript with superscript',
                  '一个字同时有上标和下标时，下标下沉多少（x 高）。',
                  'Drop of the subscript when a base has both scripts (x-heights).'),
    'prime_scale': ('scripts', '撇号大小', 'prime size',
                    "f′ 里撇号 ′ 的大小。",
                    "Size of the prime in f′."),
    'rel_space': ('spacing', '关系符号两边的空', 'space around relations',
                  '= ≤ → ∈ 这类符号两边各空多宽（x 高）。调大公式更舒展。',
                  'Space on each side of = ≤ → ∈ and similar (x-heights). Larger spreads formulas out.'),
    'bin_space': ('spacing', '运算符两边的空', 'space around operators',
                  '+ − × 这类符号两边各空多宽（x 高）。',
                  'Space on each side of + − × and similar (x-heights).'),
    'punct_space': ('spacing', '公式里标点后的空', 'space after punctuation',
                    '公式里逗号、分号后面空多宽（x 高）。',
                    'Space after commas and semicolons in formulas (x-heights).'),
    'op_space': ('spacing', '函数名旁的空', 'space around function names',
                 'sin、max、log 这类函数名和旁边的字之间空多宽（x 高）。',
                 'Space between function names such as sin, max, log and their neighbours (x-heights).'),
    'paren_min': ('delims', '圆括号最小高度', 'parenthesis height',
                  '( ) 至少多高（x 高）。太矮的括号容易看成 l。',
                  'Minimum height of ( ) (x-heights). Short parentheses read as l.'),
    'paren_drop': ('delims', '圆括号下伸', 'parenthesis drop',
                   '( ) 伸到基线下面多少（x 高）。',
                   'How far ( ) reach below the baseline (x-heights).'),
    'bracket_min': ('delims', '方括号最小高度', 'bracket height',
                    '[ ] 至少多高（x 高）。0 表示按原来写的高度。',
                    'Minimum height of [ ] (x-heights). 0 = as written.'),
    'bracket_drop': ('delims', '方括号下伸', 'bracket drop',
                     '[ ] 伸到基线下面多少（x 高）。',
                     'How far [ ] reach below the baseline (x-heights).'),
    'norm_top': ('delims', '范数竖线顶端', 'norm bar top',
                 '‖ 两条竖线的顶端有多高（x 高）。',
                 'Top of the two strokes of ‖ (x-heights).'),
    'norm_bot': ('delims', '范数竖线底端', 'norm bar bottom',
                 '‖ 两条竖线伸到基线下面多少（x 高）。',
                 'How far the strokes of ‖ reach below the baseline (x-heights).'),
    'norm_gap': ('delims', '范数竖线间距', 'norm bar gap',
                 '‖ 两条竖线之间的距离（x 高）。',
                 'Distance between the two strokes of ‖ (x-heights).'),
    'frac_scale': ('fracs', '分数里字的大小', 'fraction size',
                   '分子分母相对正文的大小。',
                   'Size of numerator and denominator relative to the body.'),
    'frac_scale2': ('fracs', '套在里面的分数大小', 'nested fraction size',
                    '分数里面再套分数时，相对上一级的大小。',
                    'Size of a fraction inside a fraction, relative to the level above.'),
    'frac_gap': ('fracs', '分数线上下的空隙', 'fraction gap',
                 '分数线和分子、分母之间空多少（x 高）。',
                 'Gap between the fraction bar and the numerator and denominator (x-heights).'),
    'frac_over': ('fracs', '分数线多出的长度', 'fraction bar overhang',
                  '分数线比分子分母中较宽的那个多出多少（x 高）。',
                  'How much longer the bar is than the wider of numerator and denominator (x-heights).'),
    'bigop_display': ('fracs', '独立公式里求和号的高度', 'big operator height (display)',
                      '单独成行的公式里 ∑ ∏ 有多高（x 高）。',
                      'Height of ∑ ∏ in formulas on their own line (x-heights).'),
    'bigop_inline': ('fracs', '行内求和号的高度', 'big operator height (inline)',
                     '写在句子里的 ∑ ∏ 有多高（x 高）。',
                     'Height of ∑ ∏ inside a sentence (x-heights).'),
    'limits': ('fracs', '求和号上下限的位置', 'sum limits',
               '∑ ∏ 的上下限写在哪："auto" 单独成行的公式写在上下、句子里写在右边；"below" 总是上下；"side" 总是右边。',
               'Where the limits of ∑ ∏ go: "auto" above and below in displayed formulas, at the side in sentences; "below" always; "side" always at the side.'),
    'op_limits': ('fracs', 'max、lim 下标的位置', 'max/lim limits',
                  'max、argmax、lim 下面的条件写在哪，取值同上。',
                  'Where the conditions under max, argmax and lim go; the same choices.'),
}


def name(key, lang='zh'):
    h = HABITS.get(key)
    return (h[1] if lang == 'zh' else h[2]) if h else key


def explain(key, lang='zh'):
    h = HABITS.get(key)
    return (h[3] if lang == 'zh' else h[4]) if h else ''


def table():
    """the table of all habits for references/habits.md, grouped (python3 hwcs_habits.py prints it)"""
    import hwcs_engine as E
    out = []
    for g, zh, en in GROUPS:
        out += ['', f'**{zh} / {en}**', '', '| 参数 Key | 名称 Name | 默认 Default | 说明 Meaning |', '|---|---|---|---|']
        for k, (gg, nzh, nen, dzh, den) in HABITS.items():
            if gg == g:
                d = E.DEFAULT_HAND[k]
                d = f'`"{d}"`' if isinstance(d, str) else f'{d:g}'
                out.append(f'| `{k}` | {nzh}<br>{nen} | {d} | {dzh}<br>{den} |')
    return '\n'.join(out[1:])


if __name__ == '__main__':
    print(table())
