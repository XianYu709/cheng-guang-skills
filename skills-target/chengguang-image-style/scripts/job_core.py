#!/usr/bin/env python3
"""Core helpers for Chengguang image-style jobs.

This module intentionally uses only the Python standard library so the skill
can run in plain CLI environments without package installation.
"""

from __future__ import annotations

import base64
import hashlib
import json
import mimetypes
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any


DEFAULT_GEMINI_MODEL = "gemini-3.1-flash-image-preview"
DEFAULT_OPENAI_MODEL = "gpt-image-1.5"
DEFAULT_RESPONSES_MODEL = "gpt-5"

VALID_MODES = {"generate", "edit"}
VALID_PROVIDERS = {"gemini", "openai"}
VALID_DENSITIES = {"sparse", "balanced", "dense"}
VALID_ORIENTATIONS = {"horizontal", "vertical", "square"}
VALID_ASPECT_RATIOS = {"16:9", "9:16", "3:4", "4:3", "1:1", "2.35:1", "3:2", "2:3"}
VALID_ASSET_ROLES = {"subject", "style", "background", "logo", "texture", "mask"}
VALID_ASSET_USAGES = {"direct", "style-reference", "palette-reference"}
VALID_OPENAI_APIS = {"image", "responses"}

STYLE_PRESETS: dict[str, str] = {
    "cinematic-banner": (
        "dark cinematic Chinese banner, wide composition, strong subject silhouette, "
        "warm street or candle light against cool shadows, film grain, lens flare, "
        "large Chinese title, thin metadata lines, small English credits"
    ),
    "character-poster": (
        "vertical character poster, editorial portrait focus, layered frames, ornamental "
        "borders, inset images, serial numbers, controlled vignette, clear title area"
    ),
    "profile-collage": (
        "profile dossier collage, ID-card panels, photo strips, labels, stamps, tickets, "
        "paper texture, scan grain, many small metadata blocks"
    ),
    "pastel-scrapbook": (
        "soft Korean pastel scrapbook card, pale pink blue mint cream palette, stickers, "
        "handwritten labels, dreamy bloom, rounded image panels, light paper grain"
    ),
    "dark-editorial": (
        "black red gothic editorial graphic, cropped faces, split panels, halftone, "
        "photocopy noise, scratches, smoke, oversized Chinese keywords"
    ),
    "game-event-cover": (
        "game event cover, dramatic fantasy or urban game lighting, UI ornaments, "
        "particles, bottom metadata strip, bold Chinese chapter title"
    ),
}


class JobError(ValueError):
    """Raised when a job file is invalid."""


@dataclass(frozen=True)
class ParsedJob:
    path: Path
    root: Path
    config: dict[str, Any]
    brief: str


def load_job(job_path: str | Path) -> ParsedJob:
    path = Path(job_path).expanduser().resolve()
    if not path.exists():
        raise JobError(f"Job file not found: {path}")
    content = path.read_text(encoding="utf-8-sig")
    config, brief = parse_markdown_job(content, source=str(path))
    config = apply_defaults(config)
    return ParsedJob(path=path, root=path.parent, config=config, brief=brief.strip())


def parse_markdown_job(content: str, source: str = "<job>") -> tuple[dict[str, Any], str]:
    match = re.match(r"^---\s*\n(.*?)\n---\s*(.*)$", content, flags=re.DOTALL)
    if not match:
        raise JobError(f"{source}: missing YAML frontmatter delimited by ---")
    yaml_text = match.group(1)
    body = match.group(2)
    lines = yaml_text.splitlines()
    config, index = _parse_dict(lines, 0, 0, source)
    while index < len(lines):
        if _clean_yaml_line(lines[index]):
            raise JobError(f"{source}:{index + 1}: unexpected YAML content")
        index += 1
    return config, body


def apply_defaults(config: dict[str, Any]) -> dict[str, Any]:
    out = dict(config)
    out.setdefault("version", 1)
    out.setdefault("mode", "generate")
    out.setdefault("provider", "gemini")
    out.setdefault("style_preset", "cinematic-banner")
    out.setdefault("base_image", None)
    out.setdefault("assets", [])
    out.setdefault("layout", {})
    out.setdefault("text", {})
    out.setdefault("overwrite", False)
    out.setdefault("openai_api", "image")

    provider = str(out.get("provider") or "gemini").lower()
    out["provider"] = provider
    if not out.get("model"):
        out["model"] = DEFAULT_GEMINI_MODEL if provider == "gemini" else DEFAULT_OPENAI_MODEL
    if provider == "openai" and not out.get("responses_model"):
        out["responses_model"] = DEFAULT_RESPONSES_MODEL
    return out


def validate_job(job: ParsedJob) -> list[str]:
    config = job.config
    errors: list[str] = []

    if config.get("version") != 1:
        errors.append("version must be 1")

    mode = str(config.get("mode", "")).lower()
    provider = str(config.get("provider", "")).lower()
    if mode not in VALID_MODES:
        errors.append("mode must be generate or edit")
    if provider not in VALID_PROVIDERS:
        errors.append("provider must be gemini or openai")

    output = config.get("output")
    if not output:
        errors.append("output is required")
    elif _looks_like_directory(str(output)):
        errors.append("output must include a file name, not only a directory")

    style_preset = config.get("style_preset")
    if style_preset not in STYLE_PRESETS:
        errors.append(f"style_preset must be one of: {', '.join(sorted(STYLE_PRESETS))}")

    aspect_ratio = config.get("aspect_ratio")
    if aspect_ratio not in (None, "null") and str(aspect_ratio) not in VALID_ASPECT_RATIOS:
        errors.append(f"aspect_ratio should be one of: {', '.join(sorted(VALID_ASPECT_RATIOS))}")

    size = config.get("size")
    if size not in (None, "null") and not re.match(r"^\d{3,4}x\d{3,4}$", str(size)):
        errors.append("size must look like 1024x1536 when provided")

    layout = config.get("layout") or {}
    if not isinstance(layout, dict):
        errors.append("layout must be a mapping")
    else:
        density = layout.get("density")
        orientation = layout.get("orientation")
        if density not in (None, "null") and density not in VALID_DENSITIES:
            errors.append("layout.density must be sparse, balanced, or dense")
        if orientation not in (None, "null") and orientation not in VALID_ORIENTATIONS:
            errors.append("layout.orientation must be horizontal, vertical, or square")

    base_image = config.get("base_image")
    if mode == "edit":
        if not base_image:
            errors.append("mode=edit requires base_image; do not rely on latest output")
        else:
            base_path = resolve_job_path(job, base_image)
            if not base_path.exists():
                errors.append(f"base_image not found: {base_path}")

    if output and base_image and not bool(config.get("overwrite")):
        output_path = resolve_job_path(job, output)
        base_path = resolve_job_path(job, base_image)
        if output_path == base_path:
            errors.append("output cannot equal base_image unless overwrite: true")

    assets = config.get("assets") or []
    if not isinstance(assets, list):
        errors.append("assets must be a list")
    else:
        for index, asset in enumerate(assets):
            prefix = f"assets[{index}]"
            if not isinstance(asset, dict):
                errors.append(f"{prefix} must be a mapping")
                continue
            path = asset.get("path")
            role = asset.get("role", "style")
            usage = asset.get("usage", "style-reference")
            if not path:
                errors.append(f"{prefix}.path is required")
            else:
                asset_path = resolve_job_path(job, path)
                if not asset_path.exists():
                    errors.append(f"{prefix}.path not found: {asset_path}")
            if role not in VALID_ASSET_ROLES:
                errors.append(f"{prefix}.role must be one of: {', '.join(sorted(VALID_ASSET_ROLES))}")
            if usage not in VALID_ASSET_USAGES:
                errors.append(f"{prefix}.usage must be one of: {', '.join(sorted(VALID_ASSET_USAGES))}")

    if provider == "openai" and str(config.get("openai_api", "image")) not in VALID_OPENAI_APIS:
        errors.append("openai_api must be image or responses")

    return errors


def ensure_valid(job: ParsedJob) -> None:
    errors = validate_job(job)
    if errors:
        raise JobError("\n".join(f"- {error}" for error in errors))


def resolve_job_path(job: ParsedJob, value: str | Path) -> Path:
    path = Path(str(value)).expanduser()
    if path.is_absolute():
        return path.resolve()
    return (job.root / path).resolve()


def direct_input_images(job: ParsedJob) -> list[Path]:
    config = job.config
    paths: list[Path] = []
    if config.get("mode") == "edit" and config.get("base_image"):
        paths.append(resolve_job_path(job, config["base_image"]))
    for asset in config.get("assets") or []:
        if isinstance(asset, dict) and asset.get("usage") == "direct" and asset.get("path"):
            paths.append(resolve_job_path(job, asset["path"]))
    return paths


def build_prompt(job: ParsedJob) -> str:
    config = job.config
    style_key = config.get("style_preset", "cinematic-banner")
    style = STYLE_PRESETS.get(style_key, STYLE_PRESETS["cinematic-banner"])
    text = config.get("text") or {}
    layout = config.get("layout") or {}
    assets = config.get("assets") or []

    lines = [
        "Create a Chengguang-style Chinese visual design, not a generic AI image.",
        f"Mode: {config.get('mode')}. Provider target: {config.get('provider')}.",
        f"Style preset: {style_key}. Style details: {style}.",
        f"Subject: {config.get('subject', '')}.",
    ]

    if config.get("aspect_ratio"):
        lines.append(f"Canvas aspect ratio: {config['aspect_ratio']}.")
    if config.get("resolution"):
        lines.append(f"Resolution/detail target: {config['resolution']}.")
    if config.get("palette"):
        lines.append(f"Palette: {config['palette']}.")
    if layout:
        lines.append(
            "Layout: "
            f"density={layout.get('density', 'balanced')}, "
            f"orientation={layout.get('orientation', 'horizontal')}."
        )

    visible_text_lines = _visible_text_lines(text)
    if visible_text_lines:
        lines.append("Render the following visible text exactly; do not invent extra text:")
        lines.extend(f"- {item}" for item in visible_text_lines)
        lines.append("Chinese characters must be legible, correctly ordered, and not garbled.")

    style_refs = _asset_refs(assets, "style-reference")
    palette_refs = _asset_refs(assets, "palette-reference")
    direct_refs = _asset_refs(assets, "direct")
    if direct_refs:
        lines.append("Use direct input assets as concrete visual references:")
        lines.extend(f"- {item}" for item in direct_refs)
    if style_refs:
        lines.append("Borrow style traits from these non-direct references:")
        lines.extend(f"- {item}" for item in style_refs)
    if palette_refs:
        lines.append("Borrow palette traits from these non-direct references:")
        lines.extend(f"- {item}" for item in palette_refs)

    if job.brief:
        lines.append("Creative brief:")
        lines.append(job.brief)

    negative = config.get("negative_prompt")
    if negative:
        lines.append(f"Avoid: {negative}.")
    else:
        lines.append("Avoid blurry text, distorted faces, chaotic layout, low resolution, and generic stock-photo composition.")

    return "\n".join(str(line).strip() for line in lines if str(line).strip())


def build_payload_summary(job: ParsedJob, prompt: str) -> dict[str, Any]:
    config = job.config
    inputs = [str(path) for path in direct_input_images(job)]
    provider = config.get("provider")
    if provider == "gemini":
        return {
            "provider": "gemini",
            "endpoint": f"models/{config.get('model')}:generateContent",
            "model": config.get("model"),
            "mode": config.get("mode"),
            "input_images": inputs,
            "prompt_sha256": prompt_hash(prompt),
        }

    openai_api = config.get("openai_api", "image")
    if openai_api == "responses":
        return {
            "provider": "openai",
            "api": "responses",
            "endpoint": "/v1/responses",
            "responses_model": config.get("responses_model"),
            "tool_action": "edit" if config.get("mode") == "edit" else "auto",
            "input_images": inputs,
            "prompt_sha256": prompt_hash(prompt),
        }

    return {
        "provider": "openai",
        "api": "image",
        "endpoint": "/v1/images/edits" if inputs else "/v1/images/generations",
        "model": config.get("model"),
        "mode": config.get("mode"),
        "input_images": inputs,
        "size": config.get("size"),
        "prompt_sha256": prompt_hash(prompt),
    }


def build_gemini_payload(job: ParsedJob, prompt: str) -> dict[str, Any]:
    parts: list[dict[str, Any]] = [{"text": prompt}]
    for image_path in direct_input_images(job):
        parts.append(
            {
                "inlineData": {
                    "mimeType": image_mime_type(image_path),
                    "data": base64.b64encode(image_path.read_bytes()).decode("ascii"),
                }
            }
        )
    return {
        "contents": [{"parts": parts}],
        "generationConfig": {"responseModalities": ["TEXT", "IMAGE"]},
    }


def build_openai_generation_payload(job: ParsedJob, prompt: str) -> dict[str, Any]:
    config = job.config
    payload: dict[str, Any] = {
        "model": config.get("model") or DEFAULT_OPENAI_MODEL,
        "prompt": prompt,
        "n": 1,
        "response_format": "b64_json",
    }
    if config.get("size") not in (None, "null"):
        payload["size"] = str(config["size"])
    return payload


def build_openai_responses_payload(job: ParsedJob, prompt: str) -> dict[str, Any]:
    content: list[dict[str, Any]] = [{"type": "input_text", "text": prompt}]
    for image_path in direct_input_images(job):
        encoded = base64.b64encode(image_path.read_bytes()).decode("ascii")
        content.append(
            {
                "type": "input_image",
                "image_url": f"data:{image_mime_type(image_path)};base64,{encoded}",
            }
        )

    tool: dict[str, Any] = {"type": "image_generation"}
    if job.config.get("mode") == "edit":
        tool["action"] = "edit"

    return {
        "model": job.config.get("responses_model") or DEFAULT_RESPONSES_MODEL,
        "input": [{"role": "user", "content": content}],
        "tools": [tool],
    }


def prompt_hash(prompt: str) -> str:
    return hashlib.sha256(prompt.encode("utf-8")).hexdigest()


def image_mime_type(path: Path) -> str:
    guessed = mimetypes.guess_type(str(path))[0]
    return guessed or "image/png"


def run_record(job: ParsedJob, prompt: str, output_path: Path) -> dict[str, Any]:
    return {
        "job": str(job.path),
        "provider": job.config.get("provider"),
        "model": job.config.get("model"),
        "mode": job.config.get("mode"),
        "base_image": str(resolve_job_path(job, job.config["base_image"])) if job.config.get("base_image") else None,
        "assets": job.config.get("assets") or [],
        "output": str(output_path),
        "prompt_sha256": prompt_hash(prompt),
        "payload": build_payload_summary(job, prompt),
    }


def _visible_text_lines(text: Any) -> list[str]:
    if not isinstance(text, dict):
        return []
    out: list[str] = []
    if text.get("title"):
        out.append(f'Title: "{text["title"]}"')
    if text.get("subtitle"):
        out.append(f'Subtitle: "{text["subtitle"]}"')
    small_text = text.get("small_text") or []
    if isinstance(small_text, str):
        small_text = [small_text]
    if isinstance(small_text, list):
        for item in small_text:
            if item:
                out.append(f'Small text: "{item}"')
    return out


def _asset_refs(assets: Any, usage: str) -> list[str]:
    if not isinstance(assets, list):
        return []
    out: list[str] = []
    for asset in assets:
        if not isinstance(asset, dict) or asset.get("usage") != usage:
            continue
        role = asset.get("role", "style")
        path = asset.get("path", "")
        out.append(f"{role}: {path}")
    return out


def _looks_like_directory(value: str) -> bool:
    return value.endswith("/") or value.endswith("\\")


def _parse_dict(lines: list[str], index: int, indent: int, source: str) -> tuple[dict[str, Any], int]:
    result: dict[str, Any] = {}
    while index < len(lines):
        raw = lines[index]
        clean = _clean_yaml_line(raw)
        if not clean:
            index += 1
            continue
        current_indent = _indent_of(raw)
        if current_indent < indent:
            break
        if current_indent > indent:
            raise JobError(f"{source}:{index + 1}: unexpected indentation")
        if clean.startswith("- "):
            raise JobError(f"{source}:{index + 1}: list item is not under a key")
        key, value = _split_key_value(clean, source, index)
        if value == "":
            next_index = _next_content_index(lines, index + 1)
            if next_index is None or _indent_of(lines[next_index]) <= current_indent:
                result[key] = {}
                index += 1
                continue
            next_indent = _indent_of(lines[next_index])
            next_clean = _clean_yaml_line(lines[next_index])
            if next_clean.startswith("- "):
                parsed, index = _parse_list(lines, next_index, next_indent, source)
            else:
                parsed, index = _parse_dict(lines, next_index, next_indent, source)
            result[key] = parsed
        else:
            result[key] = _parse_scalar(value)
            index += 1
    return result, index


def _parse_list(lines: list[str], index: int, indent: int, source: str) -> tuple[list[Any], int]:
    result: list[Any] = []
    while index < len(lines):
        raw = lines[index]
        clean = _clean_yaml_line(raw)
        if not clean:
            index += 1
            continue
        current_indent = _indent_of(raw)
        if current_indent < indent:
            break
        if current_indent > indent:
            raise JobError(f"{source}:{index + 1}: unexpected indentation in list")
        if not clean.startswith("- "):
            break
        item_text = clean[2:].strip()
        if item_text == "":
            next_index = _next_content_index(lines, index + 1)
            if next_index is None:
                result.append(None)
                index += 1
            else:
                parsed, index = _parse_dict(lines, next_index, _indent_of(lines[next_index]), source)
                result.append(parsed)
            continue
        if ":" in item_text and not _is_quoted(item_text):
            key, value = _split_key_value(item_text, source, index)
            item: dict[str, Any] = {key: _parse_scalar(value)}
            index += 1
            while index < len(lines):
                nested_clean = _clean_yaml_line(lines[index])
                if not nested_clean:
                    index += 1
                    continue
                nested_indent = _indent_of(lines[index])
                if nested_indent <= current_indent:
                    break
                if nested_indent != current_indent + 2:
                    raise JobError(f"{source}:{index + 1}: list item mappings must use two-space indentation")
                nested_key, nested_value = _split_key_value(nested_clean, source, index)
                item[nested_key] = _parse_scalar(nested_value)
                index += 1
            result.append(item)
        else:
            result.append(_parse_scalar(item_text))
            index += 1
    return result, index


def _split_key_value(clean: str, source: str, index: int) -> tuple[str, str]:
    if ":" not in clean:
        raise JobError(f"{source}:{index + 1}: expected key: value")
    key, value = clean.split(":", 1)
    key = key.strip()
    if not key:
        raise JobError(f"{source}:{index + 1}: empty key")
    return key, value.strip()


def _parse_scalar(value: str) -> Any:
    value = value.strip()
    if value in {"", "null", "Null", "NULL", "~"}:
        return None
    if value in {"true", "True", "TRUE"}:
        return True
    if value in {"false", "False", "FALSE"}:
        return False
    if _is_quoted(value):
        return value[1:-1]
    if value.startswith("[") and value.endswith("]"):
        inner = value[1:-1].strip()
        if not inner:
            return []
        return [_parse_scalar(part.strip()) for part in _split_inline_csv(inner)]
    if re.match(r"^-?\d+$", value):
        return int(value)
    return value


def _split_inline_csv(value: str) -> list[str]:
    parts: list[str] = []
    current: list[str] = []
    quote: str | None = None
    escaped = False
    for char in value:
        if escaped:
            current.append(char)
            escaped = False
            continue
        if char == "\\":
            current.append(char)
            escaped = True
            continue
        if quote:
            current.append(char)
            if char == quote:
                quote = None
            continue
        if char in {'"', "'"}:
            quote = char
            current.append(char)
            continue
        if char == ",":
            parts.append("".join(current).strip())
            current = []
        else:
            current.append(char)
    parts.append("".join(current).strip())
    return parts


def _clean_yaml_line(raw: str) -> str:
    return _strip_yaml_comment(raw).strip()


def _strip_yaml_comment(raw: str) -> str:
    quote: str | None = None
    escaped = False
    for index, char in enumerate(raw):
        if escaped:
            escaped = False
            continue
        if char == "\\":
            escaped = True
            continue
        if quote:
            if char == quote:
                quote = None
            continue
        if char in {'"', "'"}:
            quote = char
            continue
        if char == "#":
            return raw[:index]
    return raw


def _indent_of(raw: str) -> int:
    return len(raw) - len(raw.lstrip(" "))


def _next_content_index(lines: list[str], index: int) -> int | None:
    while index < len(lines):
        if _clean_yaml_line(lines[index]):
            return index
        index += 1
    return None


def _is_quoted(value: str) -> bool:
    return len(value) >= 2 and value[0] == value[-1] and value[0] in {'"', "'"}


def json_dumps(data: Any) -> str:
    return json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True)
