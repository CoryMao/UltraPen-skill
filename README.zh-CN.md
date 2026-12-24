<div align="center">

# UltraPen

**把打字版文档变成你自己笔迹的手写稿。**

这是一个 [Agent Skill](https://agentskills.io)，Claude Code、Codex、Claude App、ChatGPT、WorkBuddy 和其他能运行 Python 的 Agent 都可以使用。
给它一份 LaTeX 或 PDF 文件（小抄、作业、笔记都可以），再填写一份手写模板，它就会用你写的字把整份文档写出来，可以直接打印。

[![License: PolyForm Noncommercial](https://img.shields.io/badge/license-PolyForm%20Noncommercial%201.0.0-blue.svg)](LICENSE)
![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue.svg)
![Agent Skill](https://img.shields.io/badge/Agent%20Skill-SKILL.md-8A2BE2.svg)
![No GPU, no API key](https://img.shields.io/badge/no%20GPU-no%20API%20key-2ea44f.svg)

[English](README.md) · 简体中文

<img src="docs/images/hero.png" alt="同一份小抄：左边是打字版，右边是 UltraPen 写出的手写版" width="100%">

<sub>左边是打字版小抄，右边是 UltraPen 用我的笔迹写出的同一份小抄，字都来自我填写的一份模板。</sub>

</div>

## 让 Agent 帮你安装

把下面这段话发给 Claude Code、Codex、Cursor、Gemini CLI 或其他编程 Agent：

```text
按照 https://raw.githubusercontent.com/CoryMao/UltraPen-skill/main/AGENTS.md 安装 UltraPen 技能，
然后用它把我的文档（小抄、作业或笔记）变成我自己笔迹的手写版。
```

Agent 会安装好技能，运行一次约 20 秒的自检，然后询问你的纸张大小（A4 或 US Letter）和要转换的文档。
后面的每一步，它会一边做一边向你说明。

## 功能

- 字形取自你在格子里写的字。间距、倾斜和抖动，以及上下标、分数和括号的大小，都是从你抄写的句子和公式里测量出来的。
- LaTeX 公式也用你的笔迹排版，支持分数、带上下限的求和、根号、矩阵、分段函数、重音符号和可伸缩括号。
- 根据你需要的页数和栏数，自动选择能放得下的最大字号。
- 插图和颜色默认与原文件相同。你也可以让它用你的笔触重新画一遍插图，图里的标注会用你的笔迹来写。
- 自动找出字库里容易被看成其他字符的字形。每次渲染之后，还会检查内容有没有超出页面、相邻两行有没有碰到一起、墨迹有没有越过分栏的边界，并把最容易出错的几个地方截图给你看。
- 需要修改时，可以直接在对话里告诉 Agent，也可以在离线编辑页面里点击要改的地方。每次修改都可以撤销，页面的其他部分保持不变。

## 工作原理

<img src="docs/images/how-it-works.png" alt="打字版小抄，然后是为它生成的模板（格子和要抄写的行），最后是手写版" width="100%">

1. **发送打字版文档。** 最好是 `.tex` 源文件，因为里面的公式可以精确转换。PDF 文件也可以。
2. **填写模板。** 模板是根据你的文档生成的，你只需要写文档里用到的字符，再抄写大约十句原文和几条公式。第一次填写大约需要 25 分钟。
3. **拿到手写版。** 你会收到 PNG 图片和 PDF 文件，之后还可以继续修改。请保存好一起发给你的字库 zip 文件，下一份文档只需要补写字库里没有的字符，通常只要几分钟，有时一个字都不用写。

每一步的详细说明见 [docs/how-it-works.md](docs/how-it-works.md)（英文）。

### 作业、笔记和其他文档

只要能用 LaTeX 排版，或者能导出成 PDF，就可以使用，比如习题、实验报告和信件。
版式沿用你的原文件，所以正常字号的单栏页面和密密麻麻的双面四栏小抄，使用的是同一套流程。

<img src="docs/images/homework.png" alt="一页作业：证明、矩阵和概率题，由 UltraPen 手写" width="60%">

## 安装

把上面那段话发给 Agent，它就会完成这些步骤。如果你想自己手动安装，请按照下面的方法操作。

**Claude Code**（插件，推荐）

```text
/plugin marketplace add CoryMao/UltraPen-skill
/plugin install ultrapen@ultrapen
```

**Codex**

```text
$skill-installer install https://github.com/CoryMao/UltraPen-skill/tree/main/ultrapen
```

**任何有技能文件夹的 Agent**

```bash
git clone --depth 1 https://github.com/CoryMao/UltraPen-skill.git
cp -r UltraPen-skill/ultrapen ~/.claude/skills/      # 或下表里对应的文件夹
python3 -m pip install -r UltraPen-skill/ultrapen/requirements.txt
python3 UltraPen-skill/ultrapen/scripts/selftest.py  # 输出 PASS 即可
```

<details>
<summary><b>各个应用的技能文件夹在哪里</b></summary>

| 应用 | 方法 |
|---|---|
| Claude Code | 使用上面的插件命令，或者把 `ultrapen/` 复制到 `~/.claude/skills/`（所有项目）或 `<repo>/.claude/skills/` |
| Claude App（网页版、桌面版） | 先在 Settings → Capabilities 打开代码执行。把 `ultrapen/` 文件夹压缩成 zip 文件，然后 **Customize → Skills → + → Create skill → Upload a skill** |
| Codex（CLI、IDE、App） | 使用上面的 `$skill-installer`，或者把文件夹复制到 `~/.agents/skills/` 或 `<repo>/.agents/skills/`。使用时输入 `$ultrapen`，或者直接描述任务 |
| ChatGPT（Skills） | Business、Enterprise、Edu、Healthcare 工作区：**Plugins → Skills → Create → Upload from your computer**，上传整个文件夹。如果你是 Plus/Pro 用户，或者脚本在那里无法运行，请使用 Codex |
| WorkBuddy | 把文件夹复制到 `~/.workbuddy/skills/`（所有项目）或 `<project>/.workbuddy/skills/`，重启 WorkBuddy，然后在技能管理里确认这个技能已经开启 |
| Cursor、Gemini CLI、OpenCode、Copilot 等 | 运行 `npx skills add CoryMao/UltraPen-skill`，或者把文件夹放进该应用自己的技能文件夹。如果应用不支持技能，就在 `AGENTS.md` 里加上这句话：*"For handwritten cheat sheets, homework or notes, read `/path/to/ultrapen/SKILL.md` and follow it."* |

需要 Python 3.9 或更高版本。上面的 `pip` 命令会安装 `numpy`、`opencv-python-headless`、`pillow` 和 `pymupdf`。
不需要 GPU 和 API key，也不需要下载模型。

</details>

## 使用

和 Agent 新建一个对话，并附上你的文档：

```text
把我的小抄变成我自己的笔迹。纸张：A4。附上 .tex 和图片。
```

```text
用我的笔迹写这份作业（hw3.tex），US Letter，单栏，蓝色墨水。附上我之前保存的字库。
```

Agent 会询问还缺少的信息（纸张、文档、颜色、之前保存的 `*_library.zip` 字库文件，以及插图是保留原图还是用你的笔触重新画），然后把模板发给你。
之后你可以这样告诉它：

| 你说 | 会发生什么 |
|---|---|
| “这是我填好的模板”（PDF 或照片） | 裁剪出你的字形，测量你的书写习惯，然后发一张图片让你检查 |
| “把方差那条公式改成蓝色” | 只修改这条公式，并给你看修改前后的对比 |
| “统计部分从第 2 页开始” | 在这里添加一个分页，字号保持不变 |
| “gradient 这个词看着别扭” | 换用你写过的其他字形，重新写这个词 |
| “把图改成手画的” | 根据一段简短的描述，或者通过描摹原图，把每张图重新画一遍 |
| “打开编辑器” | 发给你一个可以离线使用的网页。你在上面点击元素、选择修改方式，然后把生成的一小段代码粘贴回对话里 |
| “定稿” | 发给你 600 dpi 的 PNG 图片、无损 PDF 文件和字库 zip 文件 |

每个阶段也可以用一条命令来运行（`hwcs.py start / ingest / supplement / render / edit / editor / sketch`），详细说明见 [SKILL.md](ultrapen/SKILL.md)。

## 示例

- [`examples/math-stats/`](ultrapen/examples/math-stats/) 是一份两页的数学与统计小抄，A4 横向四栏。
  用我的笔迹渲染的结果：[第 1 页](docs/images/example-page1.png) · [第 2 页](docs/images/example-page2.png) ·
  [局部放大](docs/images/zoom.png)。
- [`examples/homework/`](ultrapen/examples/homework/) 就是上面展示的那页 A4 竖版作业，内容有证明题、矩阵题和概率题。

## 常见问题

<details>
<summary><b>应该用平板填写模板，还是打印出来在纸上填写？</b></summary>

两种方式都可以。如果使用平板，请把模板 PDF 导入 GoodNotes、Notability 等笔记应用，写完后导出成 300 dpi 或更高的 PDF 或 PNG。
如果使用纸张，请按 100% 的比例打印在模板对应的纸张上，写完后扫描，或者把纸放平拍照，并确保四个角的黑色方块都在画面里。
</details>

<details>
<summary><b>格子里的字母该写到哪条线？</b></summary>

所有字符的底部都落在实线上。小写字母（a、c、e、m、n、o 等）的顶部到虚线，大写字母、数字和比较高的字母（b、d、f、h、k、l、t）的顶部大约到上面那条点线。
g、j、p、q、y 的尾巴要写到实线下面，朝下面那条点线延伸。每一页格子的顶部都有一个小示例。
UltraPen 会保留你自己的字形比例，所以这些线只是参考，按照你平时的习惯书写就可以。
</details>

<details>
<summary><b>我的笔迹会被上传吗？</b></summary>

UltraPen 的脚本不会向外发送任何数据，除非你要求用图像生成来补上缺少的字符。
如果 Agent 在你自己的电脑上运行（Claude Code、Codex、WorkBuddy），文件都会留在你的电脑上。
如果使用云端聊天应用（Claude App、ChatGPT），文件会和你发送的其他内容一样，上传到对应的服务。
字库 zip 文件、编辑页面和渲染结果里都有你笔迹的图片。
</details>

<details>
<summary><b>没办法填写模板怎么办？</b></summary>

可以使用手写字体文件，也可以使用你自己的笔记照片，并附上照片里的文字内容。详细说明见 [references/by-hand.md](ultrapen/references/by-hand.md)（英文）。
</details>

<details>
<summary><b>支持哪些字符？</b></summary>

拉丁字母、数字、标点、希腊字母、数学符号和中文。

中文可以在任意两个字之间换行，标点不会出现在行首，字与字的间距也和英文、公式分开设置。
一份中文文档会用到几百个不同的汉字，你可以只写其中一部分，剩下的用开源手写字体补上。
也可以让 SDT 模型模仿你的笔迹来写，不过模型需要你自己下载，而且模型权重只能用于学术用途。详细说明见 [references/chinese.md](ultrapen/references/chinese.md)（英文）。
</details>

## 给 Agent 看的

- [`AGENTS.md`](AGENTS.md)：说明如何安装、自检和开始使用。
- [`ultrapen/SKILL.md`](ultrapen/SKILL.md)：Agent 要遵循的完整流程。
- [`llms.txt`](llms.txt)：给大语言模型看的仓库索引。

## 仓库结构

```
ultrapen/                 技能本体：SKILL.md、scripts/、references/、assets/、examples/
.claude-plugin/           Claude Code 插件市场清单
docs/                     原理说明、README 图片
tests/                    开发测试
```

## 开发

```bash
python3 -m pip install -r ultrapen/requirements.txt
python3 ultrapen/scripts/selftest.py
for t in tests/test_*.py; do python3 "$t" || break; done   # 约 4 分钟
```

测试会用字体的字形模拟一位书写习惯已知的书写者，然后检查 UltraPen 能不能正确测量出这些习惯。
如果你发现了问题或者有想法，请提交 Issue。PR 只对协作者开放。不要提交真实的手写样本或字库。

## 许可证

UltraPen 使用 [PolyForm Noncommercial 1.0.0](LICENSE) 许可证。
个人使用、学习、研究、业余项目，以及学校等非营利机构，都可以免费使用。许可证不包括商业用途，如果需要商用，请在 GitHub 上联系我。

附带的 DejaVu Sans 字体有[自己的许可证](ultrapen/assets/DejaVuSans-LICENSE.txt)。
`docs/images/` 里的图片是我的真实笔迹，[使用条款](docs/images/LICENSE.md)与代码的许可证不同。
