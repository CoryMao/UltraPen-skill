<div align="center">

# UltraPen

**把打字版文档变成你自己笔迹的手写稿。**

这是一个 [Agent Skill](https://agentskills.io)，Claude Code、Codex、Claude App、ChatGPT、WorkBuddy 和其他能跑 Python 的 agent 都能用。
给它一份 LaTeX 或 PDF（小抄、作业、笔记都行），再填一份手写模板，它就用你写的字把整份文档写出来，可以直接打印。

[![License: PolyForm Noncommercial](https://img.shields.io/badge/license-PolyForm%20Noncommercial%201.0.0-blue.svg)](LICENSE)
![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue.svg)
![Agent Skill](https://img.shields.io/badge/Agent%20Skill-SKILL.md-8A2BE2.svg)
![No GPU, no API key](https://img.shields.io/badge/no%20GPU-no%20API%20key-2ea44f.svg)

[English](README.md) · 简体中文

<img src="docs/images/hero.png" alt="同一份小抄：左边是打字版，右边是 UltraPen 写出的手写版" width="100%">

<sub>左边是打字版小抄，右边是 UltraPen 用我的笔迹写的同一份，字都来自我填的一份模板。</sub>

</div>

## 让 agent 帮你装

把下面这段话发给 Claude Code、Codex、Cursor、Gemini CLI 或其他编程 agent：

```text
按照 https://raw.githubusercontent.com/CoryMao/UltraPen-skill/main/AGENTS.md 安装 UltraPen 技能，
然后用它把我的文档（小抄、作业或笔记）变成我自己笔迹的手写版。
```

agent 会装好技能，跑一个约 20 秒的自检，再问你纸张大小（A4 还是 US Letter）和要转换的文档。
后面的步骤它会边做边说明。

## 功能

- 字形取自你填的格子。字距、倾斜、抖动，还有上下标、分数、括号写多大，是从你抄写的句子和公式里量出来的。
- LaTeX 公式也用你的笔迹排版，支持分数、带上下限的求和、根号、矩阵、分段函数、重音符号和可伸缩括号。
- 按你要的页数和栏数，自动选能放下的最大字号。
- 插图和颜色跟原文件一样。插图也可以换成用你的笔重画的，标注用你的字。
- 会找出字库里容易看成别的字符的字形。每次渲染后还会检查有没有溢出、行与行相碰、墨迹越过栏边，并截出最容易出错的几处给你看。
- 想改哪里，可以在对话里直接说，也可以在离线编辑页面里点。每次修改都能撤销，页面其他部分不变。

## 工作原理

<img src="docs/images/how-it-works.png" alt="打字版小抄，然后是为它生成的模板（格子和要抄写的行），最后是手写版" width="100%">

1. **发来打字版文档。** 最好是 `.tex` 源文件，公式能精确转换。PDF 也可以。
2. **填模板。** 模板是根据你的文档生成的，只要你写文档里用到的字符，再抄约十句原文和几条公式。第一次大约写 25 分钟。
3. **拿到手写版。** 你会收到 PNG 和 PDF，想改可以接着改。一起给你的字库 zip 要留着，下一份文档只用补字库里没有的字，通常几分钟，有时一个字都不用写。

每一步的细节见 [docs/how-it-works.md](docs/how-it-works.md)（英文）。

### 作业、笔记和其他文档

能用 LaTeX 排版或者能导出成 PDF 的都可以，习题、实验报告、信件也行。
版式沿用你的原文件，所以正常字号的单栏页面和密密麻麻的双面四栏小抄，走的是同一套流程。

<img src="docs/images/homework.png" alt="一页作业：证明、矩阵和概率题，由 UltraPen 手写" width="60%">

## 安装

把上面那段话发给 agent，它会做完这些步骤。想自己动手装的话，照下面做。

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

需要 Python 3.9+。上面的 `pip` 命令会装好 `numpy`、`opencv-python-headless`、`pillow` 和 `pymupdf`。
不需要 GPU 和 API key，也不用下载模型。

</details>

## 使用

跟 agent 开个对话，附上文档：

```text
把我的小抄变成我自己的笔迹。纸张：A4。附上 .tex 和图片。
```

```text
用我的笔迹写这份作业（hw3.tex），US Letter，单栏，蓝色墨水。附上我之前保存的字库。
```

agent 会问你还缺的信息（纸张、文档、颜色、之前保存的 `*_library.zip`，以及插图是保留原图还是用你的笔重画），然后把模板发给你。
之后你可以这样说：

| 你说 | 会发生什么 |
|---|---|
| “这是我填好的模板”（PDF 或照片） | 切出你的字形，量出你的书写习惯，给你看一张检查图 |
| “把方差那条公式改成蓝色” | 只改这条公式，给你看修改前后的对比 |
| “统计部分从第 2 页开始” | 加一个分页，字号保持不变 |
| “gradient 这个词看着别扭” | 用你其他的字形变体重写这个词 |
| “把图改成手画的” | 照着一段简短的描述或描摹原图，把每张图重画一遍 |
| “打开编辑器” | 发给你一个离线也能用的网页，你在上面点选要改的地方，再把一段短代码贴回对话里 |
| “定稿” | 发给你 600 dpi 的 PNG、无损 PDF 和字库 zip |

每个阶段也可以用一条命令来跑（`hwcs.py start / ingest / supplement / render / edit / editor / sketch`），见 [SKILL.md](ultrapen/SKILL.md)。

## 示例

- [`examples/math-stats/`](ultrapen/examples/math-stats/) 是一份两页的数学与统计小抄，A4 横向四栏。
  用我的笔迹写出来是这样：[第 1 页](docs/images/example-page1.png) · [第 2 页](docs/images/example-page2.png) ·
  [局部放大](docs/images/zoom.png)。
- [`examples/homework/`](ultrapen/examples/homework/) 就是上面那页 A4 竖版作业，有证明、矩阵和概率题。

## 常见问题

<details>
<summary><b>模板用平板填还是用纸填？</b></summary>

都可以。用平板的话，把模板 PDF 导入 GoodNotes、Notability 之类的笔记 App，写完导出 300 dpi 以上的 PDF 或 PNG。
用纸的话，按 100% 比例打印在模板对应的纸张上，写完扫描，或者平铺拍照，四个角的黑色方块都要拍进去。
</details>

<details>
<summary><b>格子里的字母该写到哪条线？</b></summary>

所有字都写在实线上。小写字母（a、c、e、m、n、o 等）顶到虚线，大写字母、数字和往上伸的字母（b、d、f、h、k、l、t）写到上面那条点线附近。
g、j、p、q、y 的尾巴写到实线下面，往下面那条点线伸。每页格子顶部都有一个小示例。
UltraPen 会保留你自己的比例，这些线当参考就行，照平时的写法写。
</details>

<details>
<summary><b>我的笔迹会被上传吗？</b></summary>

UltraPen 的脚本不会往外发送任何数据，除非你要求用图像生成来补缺失的字符。
agent 跑在你自己电脑上（Claude Code、Codex、WorkBuddy）时，文件都留在本机。
用云端聊天应用（Claude App、ChatGPT）时，文件和其他上传一样会传到那个服务上。
字库 zip、编辑页面和渲染结果里都有你笔迹的图片。
</details>

<details>
<summary><b>填不了模板怎么办？</b></summary>

可以用手写字体文件，也可以用你自己笔记的照片加上文字转写。见 [references/by-hand.md](ultrapen/references/by-hand.md)（英文）。
</details>

<details>
<summary><b>支持哪些字符？</b></summary>

拉丁字母、数字、标点、希腊字母、数学符号和中文。

中文会逐字断行，标点不会跑到行首，字距也和英文、公式分开算。一份中文文档要用到几百个不同的字，你可以只写一部分，剩下的用开源手写字体补上。
也可以让 SDT 模型照你的字迹写，不过模型要自己下载，权重只限学术用途。见 [references/chinese.md](ultrapen/references/chinese.md)（英文）。
</details>

## 给 agent 看的

- [`AGENTS.md`](AGENTS.md)：怎么安装、自检和开始使用。
- [`ultrapen/SKILL.md`](ultrapen/SKILL.md)：agent 要遵循的完整流程。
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

测试用字体字形模拟一个书写习惯已知的人，检查 UltraPen 能不能把这些习惯量回来。
有问题或想法请提 Issue，PR 只对协作者开放。不要提交真实的手写样本或字库。

## 许可证

UltraPen 用的是 [PolyForm Noncommercial 1.0.0](LICENSE) 许可证。
个人使用、学习、研究、业余项目和学校这类非营利机构都可以免费用。商业用途不包括在内，想商用请在 GitHub 上联系我。

附带的 DejaVu Sans 字体有[自己的许可证](ultrapen/assets/DejaVuSans-LICENSE.txt)。
`docs/images/` 里的图片是我的真实笔迹，[使用条款](docs/images/LICENSE.md)和代码不同。
