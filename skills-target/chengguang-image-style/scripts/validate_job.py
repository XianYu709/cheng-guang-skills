#!/usr/bin/env python3
"""Validate a Chengguang image-style Markdown job."""

from __future__ import annotations

import argparse
import sys

from job_core import JobError, build_payload_summary, build_prompt, ensure_valid, json_dumps, load_job


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate a Chengguang image-style job.md file.")
    parser.add_argument("job", help="Path to the Markdown job file")
    parser.add_argument("--print-prompt", action="store_true", help="Print the assembled final prompt")
    parser.add_argument("--print-payload", action="store_true", help="Print provider payload summary")
    args = parser.parse_args(argv)

    try:
        job = load_job(args.job)
        ensure_valid(job)
        prompt = build_prompt(job)
    except JobError as exc:
        print(f"Invalid job:\n{exc}", file=sys.stderr)
        return 1

    print("Job is valid.")
    if args.print_prompt:
        print("\n--- Final Prompt ---")
        print(prompt)
    if args.print_payload:
        print("\n--- Payload Summary ---")
        print(json_dumps(build_payload_summary(job, prompt)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
