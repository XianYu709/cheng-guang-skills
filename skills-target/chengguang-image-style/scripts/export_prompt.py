#!/usr/bin/env python3
"""Export a copyable prompt packet from a Chengguang image-style job."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any

from job_core import JobError, build_payload_summary, build_prompt, direct_input_images, ensure_valid, load_job, resolve_job_path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Export a copyable prompt from a Chengguang image-style job.md file.")
    parser.add_argument("job", help="Path to the Markdown job file")
    parser.add_argument("--plain", action="store_true", help="Print only the final prompt text")
    parser.add_argument("--out", help="Write output to a file instead of stdout")
    args = parser.parse_args(argv)

    try:
        job = load_job(args.job)
        ensure_valid(job)
        prompt = build_prompt(job)
        output = prompt if args.plain else format_prompt_packet(job, prompt)
        if args.out:
            out_path = Path(args.out).expanduser().resolve()
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_text(output + "\n", encoding="utf-8")
            print(f"Prompt exported: {out_path}")
        else:
            print(output)
    except JobError as exc:
        print(f"Invalid job:\n{exc}", file=sys.stderr)
        return 1
    return 0


def format_prompt_packet(job: Any, prompt: str) -> str:
    config = job.config
    payload = build_payload_summary(job, prompt)
    input_images = direct_input_images(job)
    assets = config.get("assets") or []
    lines = [
        "# Chengguang Prompt Packet",
        "",
        "Copy this packet into another agent or image tool. Keep the image references attached or uploaded in the same order.",
        "",
        "## Generation Settings",
        "",
        f"- Mode: `{config.get('mode')}`",
        f"- Provider: `{config.get('provider')}`",
        f"- Model: `{config.get('model')}`",
        f"- Style preset: `{config.get('style_preset')}`",
        f"- Aspect ratio: `{config.get('aspect_ratio') or 'not specified'}`",
        f"- Resolution: `{config.get('resolution') or 'not specified'}`",
        f"- Size: `{config.get('size') or 'not specified'}`",
        f"- Palette: `{config.get('palette') or 'not specified'}`",
        f"- Output path from source job: `{resolve_job_path(job, config.get('output'))}`",
        f"- Prompt hash: `{payload.get('prompt_sha256')}`",
        "",
        "## Image Inputs",
        "",
    ]

    if config.get("mode") == "edit":
        base = resolve_job_path(job, config.get("base_image"))
        lines.extend(
            [
                f"- Base image, required first input: `{base}`",
                "- Edit instruction: use the base image as the previous version and modify it; do not regenerate from scratch.",
            ]
        )
    else:
        lines.append("- Base image: none; this is a fresh generation.")

    if input_images:
        lines.append("- Direct image upload order:")
        for index, image_path in enumerate(input_images, start=1):
            lines.append(f"  {index}. `{image_path}`")
    else:
        lines.append("- Direct image upload order: none")

    if assets:
        lines.append("- Asset annotations from job:")
        for asset in assets:
            if isinstance(asset, dict):
                path = asset.get("path", "")
                resolved = resolve_job_path(job, path) if path else ""
                lines.append(
                    f"  - `{path}` -> role `{asset.get('role', 'style')}`, "
                    f"usage `{asset.get('usage', 'style-reference')}`, resolved `{resolved}`"
                )
    else:
        lines.append("- Asset annotations from job: none")

    lines.extend(
        [
            "",
            "## Copyable Prompt",
            "",
            "```text",
            prompt,
            "```",
        ]
    )
    return "\n".join(lines)


if __name__ == "__main__":
    raise SystemExit(main())
