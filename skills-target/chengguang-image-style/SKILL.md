---
name: chengguang-image-style
description: Generate and edit Chengguang-style Chinese image posters, fan/character covers, game event banners, profile collages, scrapbook cards, and text-heavy visual edits from a Markdown job file. Use when the user wants Chinese aesthetic poster generation, 指定素材生成美工图, 饭圈/乙游/角色封面, 横幅封面, 拼贴档案卡, 手帐风图片, or controlled second-pass image editing based on an explicit base image.
---

# Chengguang Image Style

Create or edit images matching the local `imageStyle` examples: Chinese fan/character design, cinematic banners, text-heavy posters, profile collages, dark editorial covers, game-event covers, and pastel scrapbook cards.

## Core workflow

1. Start from a single Markdown job file. Copy `assets/job-template.md` when the user has not provided one.
2. Read `references/job-schema.md` before changing fields or explaining the interface.
3. Read `references/style-presets.md` when choosing a look or translating a user request into `style_preset`.
4. Read `references/provider-notes.md` when selecting Gemini/OpenAI behavior, using reference assets, or handling edit mode.
5. Validate before rendering:

```bash
py scripts/validate_job.py path/to/job.md --print-prompt
```

6. Render only after validation passes:

```bash
py scripts/render_image.py path/to/job.md
```

Use `--dry-run` with `render_image.py` to show the provider payload summary without calling an API.

## Prompt-only workflow

Export a copyable prompt packet when the user wants to use another agent or image tool:

```bash
py scripts/export_prompt.py path/to/job.md
```

This does not call an API and does not require `GEMINI_API_KEY` or `OPENAI_API_KEY`. Use `--plain` to print only the final prompt text, or `--out prompt.md` to save the packet to a file.

Use `validate_job.py --print-prompt` for validation/debugging. Use `export_prompt.py` when the output is meant to be pasted into another agent.

## Non-negotiable edit rule

For `mode: edit`, require `base_image`. Do not infer "latest" automatically. This prevents the model from starting over when the user wants to continue from the previous output.

The scripts enforce this:

- `mode: edit` without `base_image` fails.
- `mode: edit` sends `base_image` as the first input image.
- `output` cannot equal `base_image` unless `overwrite: true`.
- Each render writes `outputs/runs/<timestamp>.json` with the base image, assets, output, provider, model, and prompt hash.

## Job file expectations

Use Markdown with YAML frontmatter:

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
  small_text: ["小字1", "小字2"]
layout:
  density: balanced
  orientation: horizontal
palette: dark-red
assets:
  - path: refs/person.png
    role: subject
    usage: direct
negative_prompt: "blurry text, distorted face, low quality"
---
# Brief
这里写需求、剧情、人物设定、要改哪里、不能改哪里。
```

## Provider defaults

- Prefer `gemini` for iterative editing and multi-image reference consistency.
- Use OpenAI GPT Image when the user prioritizes text rendering or high-quality poster fidelity. The script defaults to the current documented GPT Image model family and accepts a user-specified `model`.
- Require `GEMINI_API_KEY` for Gemini and `OPENAI_API_KEY` for OpenAI.

## Output discipline

Keep prompts reproducible. When a user asks for changes, update the Markdown job first, especially `mode`, `base_image`, `assets`, and brief text. Then rerun validation and render.
