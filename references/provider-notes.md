# Provider Notes

## Gemini

Use Gemini first when editing consistency matters. `gemini-3.1-flash-image-preview` accepts text plus images in one request and is suited to repeated edits from a base image.

- Set `provider: gemini`.
- Put `base_image` in `mode: edit`; the script sends it as the first inline image part.
- Use `assets[].usage: direct` for extra subject/style/background inputs.
- Use `resolution` as a prompt hint; Gemini REST does not require `size`.

## OpenAI

Use OpenAI GPT Image when text rendering and poster fidelity are more important. The current public OpenAI guide documents `gpt-image-1.5`, `gpt-image-1`, and `gpt-image-1-mini` for GPT Image. If an account exposes a newer model, set it explicitly in `model`.

- `openai_api: image` uses `/v1/images/generations` for pure text generation.
- `openai_api: image` uses `/v1/images/edits` when `mode: edit` or when direct reference assets are supplied.
- `openai_api: responses` uses `/v1/responses` with the `image_generation` tool. In `mode: edit`, the script sets `action: edit` and includes `base_image` as an input image.
- Set `size` for the Image API when a specific pixel size is needed.

## Chinese text rendering

Keep exact visible text short. Put the requested Chinese text in `text.title`, `text.subtitle`, and `text.small_text`. The final prompt instructs the model to render these strings exactly and avoid garbled or extra text.

## Asset roles

- `subject`: preserve person, face, pose, outfit, object, or mascot.
- `style`: borrow mood, composition, texture, or graphic system.
- `background`: use scene or environment as a base cue.
- `logo`: place as a design element.
- `texture`: use as overlay inspiration.
- `mask`: reserve for future inpainting workflows; validation accepts it, but rendering treats it as a direct input only when `usage: direct`.

## Failure handling

- If the output starts over in edit mode, check that `mode: edit` and `base_image` are both set.
- If text is messy, shorten text fields and use OpenAI GPT Image or Gemini Pro-style models where available.
- If composition drifts, add direct `subject` and `style` assets and make the brief more concrete.
