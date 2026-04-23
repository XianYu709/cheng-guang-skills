#!/usr/bin/env python3
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPT_DIR))

from job_core import (  # noqa: E402
    JobError,
    build_payload_summary,
    build_prompt,
    ensure_valid,
    load_job,
    parse_markdown_job,
)
from export_prompt import format_prompt_packet, main as export_prompt_main  # noqa: E402


class JobCoreTests(unittest.TestCase):
    def test_parse_frontmatter_with_nested_blocks(self) -> None:
        config, brief = parse_markdown_job(
            """---
version: 1
mode: generate
provider: gemini
output: outputs/v001.png
text:
  title: "主标题"
  small_text: ["A", "B"]
assets:
  - path: refs/person.png
    role: subject
    usage: direct
---
# Brief
生成中文海报。
"""
        )
        self.assertEqual(config["text"]["title"], "主标题")
        self.assertEqual(config["text"]["small_text"], ["A", "B"])
        self.assertEqual(config["assets"][0]["role"], "subject")
        self.assertIn("生成中文海报", brief)

    def test_generate_gemini_job_is_valid_and_builds_prompt(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            (root / "refs").mkdir()
            (root / "refs" / "person.png").write_bytes(b"fake")
            job_path = root / "job.md"
            job_path.write_text(
                """---
version: 1
mode: generate
provider: gemini
output: outputs/v001.png
style_preset: cinematic-banner
aspect_ratio: "16:9"
subject: "冷感角色"
text:
  title: "夜色"
layout:
  density: balanced
  orientation: horizontal
assets:
  - path: refs/person.png
    role: subject
    usage: direct
---
# Brief
做成电影感横幅。
""",
                encoding="utf-8",
            )

            job = load_job(job_path)
            ensure_valid(job)
            prompt = build_prompt(job)
            payload = build_payload_summary(job, prompt)

            self.assertIn('Title: "夜色"', prompt)
            self.assertEqual(payload["provider"], "gemini")
            self.assertEqual(len(payload["input_images"]), 1)

    def test_edit_requires_base_image(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            job_path = Path(temp_dir) / "job.md"
            job_path.write_text(
                """---
version: 1
mode: edit
provider: gemini
output: outputs/v002.png
style_preset: cinematic-banner
subject: "继续修改"
---
# Brief
在上一版基础上加标题。
""",
                encoding="utf-8",
            )

            job = load_job(job_path)
            with self.assertRaises(JobError) as ctx:
                ensure_valid(job)
            self.assertIn("mode=edit requires base_image", str(ctx.exception))

    def test_missing_asset_path_fails(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            job_path = Path(temp_dir) / "job.md"
            job_path.write_text(
                """---
version: 1
mode: generate
provider: gemini
output: outputs/v001.png
style_preset: profile-collage
subject: "档案卡"
assets:
  - path: refs/missing.png
    role: subject
    usage: direct
---
# Brief
做档案拼贴。
""",
                encoding="utf-8",
            )

            job = load_job(job_path)
            with self.assertRaises(JobError) as ctx:
                ensure_valid(job)
            self.assertIn("assets[0].path not found", str(ctx.exception))

    def test_openai_edit_payload_uses_edit_endpoint(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            (root / "base.png").write_bytes(b"fake")
            job_path = root / "job.md"
            job_path.write_text(
                """---
version: 1
mode: edit
provider: openai
model: gpt-image-1.5
output: outputs/v002.png
base_image: base.png
style_preset: dark-editorial
subject: "黑红杂志封面"
---
# Brief
只改标题和色调，不重画人物。
""",
                encoding="utf-8",
            )

            job = load_job(job_path)
            ensure_valid(job)
            payload = build_payload_summary(job, build_prompt(job))

            self.assertEqual(payload["endpoint"], "/v1/images/edits")
            self.assertEqual(payload["input_images"][0], str((root / "base.png").resolve()))

    def test_export_prompt_packet_contains_settings_assets_and_prompt(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            (root / "refs").mkdir()
            (root / "refs" / "person.png").write_bytes(b"fake")
            job_path = root / "job.md"
            job_path.write_text(
                """---
version: 1
mode: generate
provider: gemini
output: outputs/v001.png
style_preset: character-poster
subject: "角色封面"
assets:
  - path: refs/person.png
    role: subject
    usage: direct
---
# Brief
生成角色封面。
""",
                encoding="utf-8",
            )

            job = load_job(job_path)
            ensure_valid(job)
            prompt = build_prompt(job)
            packet = format_prompt_packet(job, prompt)

            self.assertIn("# Chengguang Prompt Packet", packet)
            self.assertIn("- Provider: `gemini`", packet)
            self.assertIn("- Model: `gemini-3.1-flash-image-preview`", packet)
            self.assertIn("- Style preset: `character-poster`", packet)
            self.assertIn("Asset annotations from job", packet)
            self.assertIn("Copyable Prompt", packet)

    def test_export_prompt_plain_writes_only_prompt(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            job_path = root / "job.md"
            out_path = root / "plain.txt"
            job_path.write_text(
                """---
version: 1
mode: generate
provider: gemini
output: outputs/v001.png
style_preset: cinematic-banner
subject: "电影感横幅"
---
# Brief
生成横幅。
""",
                encoding="utf-8",
            )

            code = export_prompt_main([str(job_path), "--plain", "--out", str(out_path)])
            text = out_path.read_text(encoding="utf-8")

            self.assertEqual(code, 0)
            self.assertIn("Create a Chengguang-style Chinese visual design", text)
            self.assertNotIn("# Chengguang Prompt Packet", text)

    def test_export_prompt_edit_missing_base_image_fails(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            job_path = Path(temp_dir) / "job.md"
            out_path = Path(temp_dir) / "packet.md"
            job_path.write_text(
                """---
version: 1
mode: edit
provider: gemini
output: outputs/v002.png
style_preset: cinematic-banner
subject: "继续编辑"
---
# Brief
继续修改。
""",
                encoding="utf-8",
            )

            code = export_prompt_main([str(job_path), "--out", str(out_path)])

            self.assertEqual(code, 1)
            self.assertFalse(out_path.exists())


if __name__ == "__main__":
    unittest.main()
