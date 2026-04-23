#!/usr/bin/env python3
"""Render a Chengguang image-style job through Gemini or OpenAI."""

from __future__ import annotations

import argparse
import base64
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any
from uuid import uuid4

from job_core import (
    JobError,
    build_gemini_payload,
    build_openai_generation_payload,
    build_openai_responses_payload,
    build_payload_summary,
    build_prompt,
    direct_input_images,
    ensure_valid,
    image_mime_type,
    json_dumps,
    load_job,
    resolve_job_path,
    run_record,
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Render a Chengguang image-style job.md file.")
    parser.add_argument("job", help="Path to the Markdown job file")
    parser.add_argument("--dry-run", action="store_true", help="Validate and print payload summary without API calls")
    parser.add_argument("--print-prompt", action="store_true", help="Print the assembled final prompt")
    args = parser.parse_args(argv)

    try:
        job = load_job(args.job)
        ensure_valid(job)
        prompt = build_prompt(job)
        output_path = resolve_job_path(job, job.config["output"])
        _validate_output_path(job, output_path)
    except JobError as exc:
        print(f"Invalid job:\n{exc}", file=sys.stderr)
        return 1

    if args.print_prompt:
        print("--- Final Prompt ---")
        print(prompt)

    print("--- Payload Summary ---")
    print(json_dumps(build_payload_summary(job, prompt)))

    if args.dry_run:
        print("Dry run complete. No API call was made.")
        return 0

    try:
        if job.config["provider"] == "gemini":
            image_bytes = _render_gemini(job, prompt)
        else:
            image_bytes = _render_openai(job, prompt)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_bytes(image_bytes)
        record_path = _write_run_record(job, prompt, output_path)
    except JobError as exc:
        print(f"Render failed:\n{exc}", file=sys.stderr)
        return 1

    print(f"Saved image: {output_path}")
    print(f"Saved run record: {record_path}")
    return 0


def _validate_output_path(job, output_path: Path) -> None:
    overwrite = bool(job.config.get("overwrite"))
    if output_path.exists() and not overwrite:
        raise JobError(f"output already exists; set overwrite: true to replace it: {output_path}")
    if job.config.get("base_image"):
        base_path = resolve_job_path(job, job.config["base_image"])
        if output_path == base_path and not overwrite:
            raise JobError("output cannot equal base_image unless overwrite: true")


def _render_gemini(job, prompt: str) -> bytes:
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        raise JobError("GEMINI_API_KEY is not set. Use --dry-run to validate without rendering.")

    model = urllib.parse.quote(str(job.config["model"]), safe="")
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    body = json.dumps(build_gemini_payload(job, prompt)).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=body,
        method="POST",
        headers={
            "Content-Type": "application/json",
            "x-goog-api-key": api_key,
        },
    )
    response = _json_request(request)
    image_b64 = _extract_gemini_image(response)
    return base64.b64decode(image_b64)


def _render_openai(job, prompt: str) -> bytes:
    api_key = os.environ.get("OPENAI_API_KEY")
    if not api_key:
        raise JobError("OPENAI_API_KEY is not set. Use --dry-run to validate without rendering.")

    if job.config.get("openai_api", "image") == "responses":
        return _render_openai_responses(job, prompt, api_key)

    input_images = direct_input_images(job)
    if input_images:
        return _render_openai_edit(job, prompt, api_key, input_images)
    return _render_openai_generation(job, prompt, api_key)


def _render_openai_generation(job, prompt: str, api_key: str) -> bytes:
    body = json.dumps(build_openai_generation_payload(job, prompt)).encode("utf-8")
    request = urllib.request.Request(
        "https://api.openai.com/v1/images/generations",
        data=body,
        method="POST",
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
    )
    response = _json_request(request)
    return _extract_openai_image_api_bytes(response)


def _render_openai_edit(job, prompt: str, api_key: str, input_images: list[Path]) -> bytes:
    fields: dict[str, str] = {
        "model": str(job.config["model"]),
        "prompt": prompt,
        "n": "1",
        "response_format": "b64_json",
    }
    if job.config.get("size") not in (None, "null"):
        fields["size"] = str(job.config["size"])

    files = [("image[]", path) for path in input_images]
    body, content_type = _multipart_form_data(fields, files)
    request = urllib.request.Request(
        "https://api.openai.com/v1/images/edits",
        data=body,
        method="POST",
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": content_type,
        },
    )
    response = _json_request(request)
    return _extract_openai_image_api_bytes(response)


def _render_openai_responses(job, prompt: str, api_key: str) -> bytes:
    body = json.dumps(build_openai_responses_payload(job, prompt)).encode("utf-8")
    request = urllib.request.Request(
        "https://api.openai.com/v1/responses",
        data=body,
        method="POST",
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
    )
    response = _json_request(request)
    image_b64 = _extract_openai_responses_image(response)
    return base64.b64decode(image_b64)


def _json_request(request: urllib.request.Request) -> Any:
    try:
        with urllib.request.urlopen(request, timeout=180) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise JobError(f"HTTP {exc.code}: {detail}") from exc
    except urllib.error.URLError as exc:
        raise JobError(f"Network error: {exc}") from exc
    except json.JSONDecodeError as exc:
        raise JobError(f"Provider returned non-JSON response: {exc}") from exc


def _extract_gemini_image(response: Any) -> str:
    candidates = response.get("candidates") or []
    for candidate in candidates:
        content = candidate.get("content") or {}
        for part in content.get("parts") or []:
            inline_data = part.get("inlineData") or part.get("inline_data")
            if inline_data and inline_data.get("data"):
                return inline_data["data"]
    raise JobError(f"No image found in Gemini response: {json_dumps(response)[:1000]}")


def _extract_openai_image_api_bytes(response: Any) -> bytes:
    data = response.get("data") or []
    if not data:
        raise JobError(f"No image data in OpenAI response: {json_dumps(response)[:1000]}")
    first = data[0]
    if first.get("b64_json"):
        return base64.b64decode(first["b64_json"])
    if first.get("url"):
        with urllib.request.urlopen(first["url"], timeout=180) as image_response:
            return image_response.read()
    raise JobError(f"No b64_json or url in OpenAI response: {json_dumps(response)[:1000]}")


def _extract_openai_responses_image(response: Any) -> str:
    for item in response.get("output") or []:
        if item.get("type") == "image_generation_call" and item.get("result"):
            return item["result"]
    raise JobError(f"No image_generation_call result in OpenAI Responses output: {json_dumps(response)[:1000]}")


def _multipart_form_data(fields: dict[str, str], files: list[tuple[str, Path]]) -> tuple[bytes, str]:
    boundary = f"----chengguang-{uuid4().hex}"
    chunks: list[bytes] = []

    for name, value in fields.items():
        chunks.append(f"--{boundary}\r\n".encode("utf-8"))
        chunks.append(f'Content-Disposition: form-data; name="{name}"\r\n\r\n'.encode("utf-8"))
        chunks.append(str(value).encode("utf-8"))
        chunks.append(b"\r\n")

    for field_name, path in files:
        chunks.append(f"--{boundary}\r\n".encode("utf-8"))
        filename = path.name.replace('"', "")
        chunks.append(
            (
                f'Content-Disposition: form-data; name="{field_name}"; filename="{filename}"\r\n'
                f"Content-Type: {image_mime_type(path)}\r\n\r\n"
            ).encode("utf-8")
        )
        chunks.append(path.read_bytes())
        chunks.append(b"\r\n")

    chunks.append(f"--{boundary}--\r\n".encode("utf-8"))
    return b"".join(chunks), f"multipart/form-data; boundary={boundary}"


def _write_run_record(job, prompt: str, output_path: Path) -> Path:
    record = run_record(job, prompt, output_path)
    record["created_at_unix"] = int(time.time())
    run_dir = output_path.parent / "runs"
    run_dir.mkdir(parents=True, exist_ok=True)
    record_path = run_dir / f"{time.strftime('%Y%m%d-%H%M%S')}.json"
    record_path.write_text(json_dumps(record) + "\n", encoding="utf-8")
    return record_path


if __name__ == "__main__":
    raise SystemExit(main())
