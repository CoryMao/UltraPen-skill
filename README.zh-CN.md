<div align="center">

# UltraPen

**把打字版文档变成你自己笔迹的手写稿。**

一个 [Agent Skill](https://agentskills.io)（智能体技能），适用于 Claude Code、Codex、Claude App、ChatGPT、WorkBuddy，
以及任何能运行 Python 的 agent。小抄、作业、笔记都可以：交给它 LaTeX 或 PDF 文件，填一份专门为它
生成的模板，就能得到可直接打印的手写版。

[![License: PolyForm Noncommercial](https://img.shields.io/badge/license-PolyForm%20Noncommercial%201.0.0-blue.svg)](LICENSE)
![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue.svg)
![Agent Skill](https://img.shields.io/badge/Agent%20Skill-SKILL.md-8A2BE2.svg)
![No GPU, no API key](https://img.shields.io/badge/no%20GPU-no%20API%20key-2ea44f.svg)

[English](README.md) · 简体中文

<img src="docs/images/hero.png" alt="同一份小抄：左边是打字版，右边是 UltraPen 写出的手写版" width="100%">

<sub>左：打字版小抄。右：UltraPen 写出的同一份小抄。图里是作者本人的笔迹，
来自作者填的一份模板；用你自己填的模板，每个字都是你写的。</sub>

</div>

## 🤖 让你的 agent 来装

把下面这段话发给 Claude Code、Codex、Cursor、Gemini CLI 或其他编程 agent：

```text
按照 https://raw.githubusercontent.com/CoryMao/UltraPen-skill/main/AGENTS.md 安装 UltraPen 技能，
然后用它把我的文档（小抄、作业或笔记）变成我自己笔迹的手写版。
```

agent 会装好技能，跑一个约 20 秒的自检，然后问你纸张大小（A4 还是 US Letter）并要你的文档。
之后每一步它都会边做边说明。

## 为什么用 UltraPen

- ✍️ **是你的笔迹，不是字体。** 字形来自你填的格子；字与字之间的习惯（间距、倾斜、抖动、上下标大小、
  分数、括号）从你抄写的句子和公式里测出来。
- 📄 **模板为你的文档量身生成。** 只要你的文档用到的字符，外加从文档里挑的约十句话和几条公式。
  第一次大约写 25 分钟；保存好字库后，下一份文档只补新出现的字，通常几分钟。
- ∑ **真正的数学排版。** LaTeX 公式按手写排版：分数、带上下限的求和、根号、矩阵、分段函数、重音符号、
  可伸缩括号。
- 📐 **自动排版。** 不管是密密麻麻的双面四栏小抄，还是正常字号的单栏作业，都会自动找出能放进指定页数
  和栏数的最大字号，保留原图和颜色（也可以用你的笔把图重画一遍，标注用你的字），输出 A4 或 US Letter 的 600 dpi 无损 PDF。
- 🔍 **自动检查。** 字库检查会找出像别的字符的字形；渲染检查会找出溢出、行与行相碰、墨迹越过栏边，
  并截出最容易出错的几处给你看。
- 🖱️ **说一句或点一下就能改。** “这条公式改成蓝色”“统计部分从第 2 页开始”，或者在离线编辑页面里直接点选。
  每次修改都能撤销，其余部分保持不变。
- 🔒 **隐私。** 纯 Python：不需要 API key，不下载模型，脚本不向任何地方发送数据。用跑在你自己电脑上的 agent
  （Claude Code、Codex、WorkBuddy）时，你的笔迹不会离开这台电脑。

## 工作原理

<img src="docs/images/how-it-works.png" alt="打字版小抄，然后是为它生成的模板（格子和要抄写的行），最后是手写版" width="100%">

1. **发来打字版文档。** 最好是 `.tex` 源文件（公式能精确转换）；PDF 也可以。
2. **填写为它生成的模板。** 平板（GoodNotes、Notability 等）或纸上写都行（扫描或拍照）。
   格子教它你的字形，抄写的句子和公式教它你的书写习惯。
3. **拿到手写版。** PNG 页面和无损 PDF，已经自动检查过。想改什么直接说，或者用编辑页面。
   把字库 zip 留好，下次用。

更多细节见 [docs/how-it-works.md](docs/how-it-works.md)（英文）。

### 不只是小抄

能用 LaTeX 排版或导出成 PDF 的都行：作业、习题、实验报告、学习笔记、信件。正常字号的单栏页面和
密密麻麻的四栏小抄流程完全一样，版式沿用你的原文件。

<img src="docs/images/homework.png" alt="一页作业：证明、矩阵和概率题，由 UltraPen 手写" width="60%">

## 安装

> [!TIP]
> 最快的方法是上面那段发给 agent 的话。下面是同样步骤的手动版。

**Claude Code**（插件，推荐）

```text
/plugin marketplace add CoryMao/UltraPen-skill
/plugin install ultrapen@ultrapen
```

**Codex**

```text
$skill-installer install https://github.com/CoryMao/UltraPen-skill/tree/main/ultrapen
```

**任何有技能文件夹的 agent**

```bash
git clone --depth 1 https://github.com/CoryMao/UltraPen-skill.git
cp -r UltraPen-skill/ultrapen ~/.claude/skills/      # 或下表里对应的文件夹
python3 -m pip install -r UltraPen-skill/ultrapen/requirements.txt
python3 UltraPen-skill/ultrapen/scripts/selftest.py  # 输出 PASS 即可
```

<details>
<summary><b>各个应用里技能放在哪</b></summary>

| 应用 | 方法 |
|---|---|
| Claude Code | 用上面的插件命令，或把 `ultrapen/` 复制到 `~/.claude/skills/`（所有项目）或 `<repo>/.claude/skills/` |
| Claude App（网页版、桌面版） | 先在 Settings → Capabilities 打开代码执行。把 `ultrapen/` 文件夹打成 zip，然后 **Customize → Skills → + → Create skill → Upload a skill** |
| Codex（CLI、IDE、App） | 用上面的 `$skill-installer`，或把文件夹复制到 `~/.agents/skills/` 或 `<repo>/.agents/skills/`；用 `$ultrapen` 调用，或直接描述任务 |
| ChatGPT（Skills） | Business、Enterprise、Edu、Healthcare 工作区：**Plugins → Skills → Create → Upload from your computer**，上传整个文件夹。Plus/Pro 用户，或者脚本在那里跑不起来时，请用 Codex |
| WorkBuddy | 把文件夹复制到 `~/.workbuddy/skills/`（所有项目）或 `<project>/.workbuddy/skills/`，重启 WorkBuddy，在技能管理里确认已开启 |
| Cursor、Gemini CLI、OpenCode、Copilot 等 | `npx skills add CoryMao/UltraPen-skill`，或放进该应用自己的技能文件夹。不支持技能的话，在 `AGENTS.md` 里加一句：*"For handwritten cheat sheets, homework or notes, read `/path/to/ultrapen/SKILL.md` and follow it."* |

运行环境：Python 3.9+，以及 `numpy`、`opencv-python-headless`、`pillow`、`pymupdf`（上面的命令会装好）。
不需要 GPU，不用下载模型。

</details>

## 使用

和你的 agent 开个对话，附上文档：

```text
把我的小抄变成我自己的笔迹。纸张：A4。附上 .tex 和图片。
```

```text
用我的笔迹写这份作业（hw3.tex），US Letter，单栏，蓝色墨水。附上我之前保存的字库。
```

agent 会先问齐还缺的信息（纸张、文档、之前保存的 `*_library.zip`、颜色，以及插图保留原图还是用你的笔手画），把模板发给你，然后一路做下去。
之后你可以这样说：

| 你说 | 会发生什么 |
|---|---|
| “这是我填好的模板”（PDF 或照片） | 切出你的字形，测出你的书写习惯，给你看一张检查图 |
| “把方差那条公式改成蓝色” | 找到那个元素，只改它，给你看修改前后的对比 |
| “统计部分从第 2 页开始” | 加一个分页，字号保持不变 |
| “gradient 这个词看着别扭” | 用你其他的字形变体重写这个词 |
| “把图改成手画的” | 按一段简短的描述或一张描摹的图片，用你的笔重画每张图，标注用你的字 |
| “打开编辑器” | 发给你一个离线网页：点选元素、选修改，把一段短代码贴回来 |
| “定稿” | 600 dpi 的 PNG 页面、无损 PDF，以及你的字库 zip |

每个阶段也都是一条命令（`hwcs.py start / ingest / supplement / render / edit / editor / sketch`），见
[SKILL.md](ultrapen/SKILL.md)。

## 示例

- **小抄：** 2 页数学与统计，A4 横向四栏，在
  [`examples/math-stats/`](ultrapen/examples/math-stats/)。用作者本人笔迹渲染的结果：
  [第 1 页](docs/images/example-page1.png) · [第 2 页](docs/images/example-page2.png) ·
  [局部放大](docs/images/zoom.png)。
- **作业：** 一页 A4 竖版，有证明、矩阵和概率题，在
  [`examples/homework/`](ultrapen/examples/homework/)。渲染结果：
  [homework.png](docs/images/homework.png)。

## 常见问题

<details>
<summary><b>需要我把整份文档都手写一遍吗？</b></summary>

不需要。你只写一份为这份文档生成的模板（第一次约 25 分钟），其余由 UltraPen 来写。
有了保存的字库，新的文档通常只要补几分钟的格子，甚至什么都不用写。
</details>

<details>
<summary><b>平板还是纸？</b></summary>

都可以。平板上，把模板 PDF 导入任意笔记 App，写完导出 300 dpi 以上的 PDF 或 PNG。
纸上，按 100% 比例打印在模板对应的纸张上，然后扫描，或者平铺拍照，四个角的黑色方块都要拍进去。
</details>

<details>
<summary><b>格子里的字母该写到哪条线？</b></summary>

所有字都坐在实线上。小写字母（a、c、e、m、n、o 等）顶到虚线；大写字母、数字和往上伸的字母
（b、d、f、h、k、l、t）写到上面那条点线附近；g、j、p、q、y 的尾巴写到实线下面，往下面那条点线伸。
每页格子顶部都有一个小示例。这些线只是参考，UltraPen 会保留你自己的比例，照平时的写法写就好。
</details>

<details>
<summary><b>我的笔迹会被上传吗？</b></summary>

UltraPen 不会上传。脚本在你的 agent 所在的环境里运行，不向任何地方发送数据。用跑在你自己电脑上的 agent
（Claude Code、Codex、WorkBuddy）时，所有文件都留在本机；用云端聊天应用（Claude App、ChatGPT）时，
你发过去的文件和其他上传一样会到那个服务上。字库 zip、编辑页面和渲染结果里都有你笔迹的图片，
请像对待签名一样保管好。只有你主动要求时，才会用图像生成补缺失的字符。
</details>

<details>
<summary><b>填不了模板怎么办？</b></summary>

手写字体文件，或者你自己笔记的照片加上文字转写，也可以用。见
[references/by-hand.md](ultrapen/references/by-hand.md)（英文）。
</details>

<details>
<summary><b>支持哪些字符？</b></summary>

拉丁字母、数字、标点、希腊字母、数学符号，还有中文。模板会要你的文档里用到的所有字符。

中文会逐字断行，标点不会跑到行首，字距也和英文、公式分开算。一份中文文档要用到几百个不同的字，
不用全写：写一部分，剩下的可以用开源手写字体顶上，也可以让 SDT 模型照你的字迹写（模型要自己下载，
权重只限学术用途）。见 [references/chinese.md](ultrapen/references/chinese.md)（英文）。
</details>

<details>
<summary><b>考试或要交的作业能用吗？</b></summary>

请遵守课程和考试的规定。如果要求必须亲手写，那就亲手写。
</details>

## 给 agent 看的

- [`AGENTS.md`](AGENTS.md)：在各种 agent 环境里怎么安装、自检、开始使用。
- [`ultrapen/SKILL.md`](ultrapen/SKILL.md)：agent 要遵循的完整流程。
- [`llms.txt`](llms.txt)：给大语言模型看的仓库索引。

## 仓库结构

```
ultrapen/                 技能本体：SKILL.md、scripts/、references/、assets/、examples/
.claude-plugin/           Claude Code 插件市场清单
docs/                     原理说明、README 图片
tests/                    用模拟书写者的开发测试
AGENTS.md, llms.txt       给 AI agent 的说明和索引
```

## 开发

```bash
python3 -m pip install -r ultrapen/requirements.txt
python3 ultrapen/scripts/selftest.py   # 约 20 秒
python3 tests/test_sheet_first.py                    # 约 1 分钟，加 --paper Letter 测 US Letter
python3 tests/test_hwcs.py && python3 tests/test_editing.py && python3 tests/test_realism.py
python3 tests/test_align.py                         # 约 30 秒
python3 tests/test_pen.py                           # 约 5 秒
python3 tests/test_sketch.py                        # 约 25 秒
python3 tests/test_import.py                        # 约 20 秒
python3 tests/test_roots.py                         # 约 2 秒
```

测试用字体字形模拟一位书写者并预设书写习惯，检查整个流程能把这些习惯测回来。问题和想法欢迎提 Issue；
PR 只对协作者开放。请不要提交任何真实的手写样本或字库。

## 许可证

[PolyForm Noncommercial 1.0.0](LICENSE)：个人使用、学习、研究、业余项目以及学校等非营利机构都可以免费使用。
不包括商业用途；如需商用，请在 GitHub 上联系作者。附带的 DejaVu Sans 字体有自己的许可证：
[DejaVuSans-LICENSE.txt](ultrapen/assets/DejaVuSans-LICENSE.txt)。

`docs/images/` 里的图片是作者本人的真实笔迹，不适用代码的许可证，详见 [docs/images/LICENSE.md](docs/images/LICENSE.md)。
