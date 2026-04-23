# Job Schema

Use one Markdown file as the source of truth. The YAML frontmatter controls parameters; the Markdown body is the creative brief.

## Required fields

| Field | Type | Notes |
| --- | --- | --- |
| `version` | number | Use `1`. |
| `mode` | `generate` or `edit` | `edit` requires `base_image`. |
| `provider` | `gemini` or `openai` | Defaults to `gemini` when omitted. |
| `output` | path | Resolved relative to the job file. |
| `style_preset` | string | See `style-presets.md`. |
| `subject` | string | Main character, object, or scene. |

## Common optional fields

| Field | Type | Notes |
| --- | --- | --- |
| `model` | string/null | Gemini default: `gemini-3.1-flash-image-preview`; OpenAI default follows the documented GPT Image model family. |
| `base_image` | path/null | Required in `mode: edit`; first image passed to the model. |
| `aspect_ratio` | string | Common values: `16:9`, `9:16`, `3:4`, `4:3`, `1:1`, `2.35:1`. |
| `size` | string/null | OpenAI Image API size such as `1024x1536`; omit for Gemini. |
| `resolution` | string | Gemini-oriented hint: `1K`, `2K`, or `4K`. |
| `palette` | string | Example: `dark-red`, `black-gold`, `pastel-pink`, `mint-cream`. |
| `negative_prompt` | string | Things to avoid; appended to the final prompt. |
| `overwrite` | boolean | Default `false`; required to write over an existing output or the base image. |
| `openai_api` | `image` or `responses` | Default `image`; use `responses` for multi-turn/action control. |
| `responses_model` | string | Default `gpt-5` when `openai_api: responses`. |

## Text block

```yaml
text:
  title: "主标题"
  subtitle: "副标题"
  small_text: ["小字1", "小字2"]
```

Write exact visible text in quotes. For Chinese poster work, keep title and subtitle short and place supporting copy in `small_text`.

## Layout block

```yaml
layout:
  density: balanced       # sparse | balanced | dense
  orientation: horizontal # horizontal | vertical | square
```

Use `horizontal` for banners and covers, `vertical` for character posters/cards, and `square` for collage cards.

## Assets

```yaml
assets:
  - path: refs/person.png
    role: subject
    usage: direct
```

Supported `role`: `subject`, `style`, `background`, `logo`, `texture`, `mask`.

Supported `usage`:

- `direct`: pass this image to the provider.
- `style-reference`: describe it in the prompt as a style reference.
- `palette-reference`: describe it in the prompt as a palette reference.

For `mode: edit`, `base_image` is always first; `direct` assets are appended after it.

## Prompt export

Use `scripts/export_prompt.py <job.md>` to create a copyable Markdown prompt packet for another agent or image tool. Prompt export does not call an API and does not change `mode` semantics.

For `mode: edit`, the exported packet must tell the target agent or tool to use `base_image` as the previous version and to modify it instead of regenerating from scratch. Jobs without `base_image` still fail validation during export.

## Path rules

All relative paths resolve from the job file directory, not from the current shell directory.
