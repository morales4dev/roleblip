"""Command-line entry point for RoleBlip."""

import argparse
import asyncio
import sys
from pathlib import Path
from typing import Sequence


class InputError(Exception):
    """Raised when a comparison input cannot be used."""


def _read_input(path: Path, expected_suffix: str, label: str) -> str:
    if path.suffix.lower() != expected_suffix:
        raise InputError(f"{label} file must use the {expected_suffix} extension")

    try:
        if not path.is_file():
            raise InputError(f"{label} file does not exist or is not a file: {path}")
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as error:
        raise InputError(f"Unable to read {label} file: {path}") from error

    if not text.strip():
        raise InputError(f"{label} file is empty: {path}")

    return text


def load_comparison_inputs(cv_path: Path, jd_path: Path) -> tuple[str, str]:
    """Read and validate the user's CV and job-description files."""
    cv_text = _read_input(cv_path, ".txt", "CV")
    jd_text = _read_input(jd_path, ".md", "Job description")
    return cv_text, jd_text


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="roleblip")
    subparsers = parser.add_subparsers(dest="command", required=True)
    compare_parser = subparsers.add_parser(
        "compare",
        help="Compare a CV with a saved Markdown job description",
    )
    compare_parser.add_argument("--cv", required=True, type=Path, help="Path to a CV .txt file")
    compare_parser.add_argument(
        "--jd",
        required=True,
        type=Path,
        help="Path to a job-description .md file",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run the RoleBlip CLI."""
    parser = _build_parser()
    args = parser.parse_args(argv)

    try:
        cv_text, jd_text = load_comparison_inputs(args.cv, args.jd)
    except InputError as error:
        print(f"Error: {error}", file=sys.stderr)
        return 2

    from roleblip.comparison import ComparisonError, compare_texts

    try:
        report = asyncio.run(compare_texts(cv_text, jd_text))
    except ComparisonError as error:
        raise
        # print(f"Error: {error}", file=sys.stderr)
        # return 1

    print(report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
