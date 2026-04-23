# Chengguang Image Style / 晨光美工图风格 Skill

`chengguang-image-style` is a Codex skill for generating or editing Chinese aesthetic poster visuals from a single Markdown job file. It focuses on fan/character covers, game event banners, cinematic Chinese posters, profile collages, scrapbook cards, and controlled second-pass edits based on an explicit base image.

`chengguang-image-style` 是一个 Codex 技能，用一个 Markdown 任务文件生成或编辑中文美工图。它适合饭圈/乙游/角色封面、游戏活动横幅、电影感中文海报、档案拼贴、手帐风卡片，以及基于指定底图继续修改的二次编辑流程。

## Repository Layout / 仓库结构

- `SKILL.md`：Codex skill entrypoint and workflow instructions / Codex 技能入口和使用流程。
- `assets/job-template.md`：starter job file / 任务文件模板。
- `references/`：job schema, provider notes, and style presets / 参数结构、模型说明和风格预设。
- `scripts/validate_job.py`：validate a job and inspect prompt/payload / 校验任务并查看提示词或载荷摘要。
- `scripts/export_prompt.py`：export a copyable prompt packet without calling any image API / 不调用图片 API，导出可复制给其他 agent 的提示词包。
- `scripts/render_image.py`：render through Gemini or OpenAI / 通过 Gemini 或 OpenAI 出图。
- `jobs/`：optional working job files / 可选任务文件工作区。

## Quick Start / 快速开始

Copy or create a job file:

复制或创建任务文件：

```powershell
Copy-Item .\assets\job-template.md .\jobs\my-poster.md
```

Edit `jobs/my-poster.md`, then validate it:

编辑 `jobs/my-poster.md` 后先校验：

```powershell
py -B .\scripts\validate_job.py .\jobs\my-poster.md --print-payload
```

Export a prompt packet for another agent or image tool:

导出一份可复制到其他 agent 或图片工具里的提示词包：

```powershell
py -B .\scripts\export_prompt.py .\jobs\my-poster.md
```

Export only the final prompt text:

只导出最终提示词文本：

```powershell
py -B .\scripts\export_prompt.py .\jobs\my-poster.md --plain
```

Render with an API provider:

使用 API 模型生成图片：

```powershell
$env:GEMINI_API_KEY="your-key"
py -B .\scripts\render_image.py .\jobs\my-poster.md
```

For OpenAI, set `OPENAI_API_KEY` and use `provider: openai` in the job file.

如果使用 OpenAI，在任务文件里设置 `provider: openai`，并配置 `OPENAI_API_KEY`。

## Job File / 任务文件

Each job is a Markdown file with YAML frontmatter:

每个任务都是一个带 YAML frontmatter 的 Markdown 文件：

```markdown
---
version: 1
mode: generate
provider: gemini
model: gemini-3.1-flash-image-preview
output: outputs/v001.png
base_image: null
style_preset: cinematic-banner
aspect_ratio: "16:9"
resolution: "2K"
subject: "角色/人物/场景说明"
text:
  title: "主标题"
  subtitle: "副标题"
  small_text: ["DESIGNER NIL", "SERIES POSTER"]
layout:
  density: balanced
  orientation: horizontal
palette: dark-red
assets: []
negative_prompt: "blurry text, distorted text, low quality"
---
# Brief
写清楚画面需求、角色设定、需要保留或修改的地方。
```

See `references/job-schema.md` for all supported fields.

完整字段见 `references/job-schema.md`。

## Edit Safety / 二次编辑保护

`mode: edit` always requires `base_image`. The scripts will fail if `base_image` is missing, because edit mode must continue from the specified previous output instead of starting from a fresh generation.

`mode: edit` 必须填写 `base_image`。如果缺少底图，脚本会直接失败，因为二次编辑必须基于指定的上一版产物继续修改，不能让模型重新生成。

The output path cannot equal `base_image` unless `overwrite: true` is explicitly set.

除非显式设置 `overwrite: true`，否则输出路径不能和 `base_image` 相同。

## Style Presets / 风格预设

Supported presets:

支持的风格预设：

- `cinematic-banner`：dark cinematic Chinese banners / 暗黑电影感中文横幅。
- `character-poster`：vertical character or fan posters / 竖版角色封面和饭圈海报。
- `profile-collage`：profile cards and dossier collages / 档案卡和资料拼贴。
- `pastel-scrapbook`：soft Korean-style scrapbook cards / 韩系淡彩手帐卡。
- `dark-editorial`：black-red gothic/editorial layouts / 黑红哥特杂志感排版。
- `game-event-cover`：game story and event covers / 游戏剧情或活动封面。

See `references/style-presets.md` for details.

详细说明见 `references/style-presets.md`。

## Codex App Link / Codex App 链接

This repository root is linked into the local Codex App user skills directory:

当前仓库根目录已链接到本机 Codex App 用户技能目录：

```text
C:\Users\gaobh\.agents\skills\chengguang-image-style -> D:\cheng-guang-skills
```

Restart or refresh Codex App if the skill does not appear immediately.

如果技能没有立即出现，重启或刷新 Codex App。

## Tests / 测试

Run the no-network tests:

运行不依赖网络的测试：

```powershell
py -B .\scripts\tests\test_job_core.py
```

Run a dry render check:

运行一次 dry-run 检查：

```powershell
py -B .\scripts\render_image.py .\assets\job-template.md --dry-run
```
