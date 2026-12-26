# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""Check and format LaTeX files to one sentence per line with normalized whitespace."""

import argparse
import difflib
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory

DEFAULT_CONFIG = Path(__file__).with_name("latexindent.yaml")
TAB_SPACES = "    "
UNESCAPED_PERCENT = re.compile(r"(?<!\\)(?:\\\\)*%")


def _find_latexindent() -> str:
    """Locate latexindent (TeX Live) or latexindent.pl (conda-forge) on PATH."""
    for name in ("latexindent", "latexindent.pl"):
        found = shutil.which(name)
        if found:
            return found
    hint = "Install latexindent via your TeX distribution (e.g. tlmgr install latexindent)"
    if sys.platform == "darwin":
        hint += ", check /Library/TeX/texbin on PATH,"
    hint += " or install conda-forge's latexindent.pl."
    raise ValueError(f"Neither latexindent nor latexindent.pl was found on PATH. {hint}")


def _normalize_whitespace(text: str) -> str:
    """Normalize line endings to LF, expand tabs, strip trailing spaces and fix EOF newline."""
    unix = text.replace("\r\n", "\n").replace("\r", "\n").replace("\t", TAB_SPACES)
    lines = [line.rstrip(" ") for line in unix.split("\n")]
    cleaned = "\n".join(lines).rstrip("\n")
    return cleaned + "\n" if cleaned else ""


def _split_code_and_comments(text: str) -> tuple[str, list[str]]:
    """Separate non-whitespace TeX code tokens from per-line comment payloads."""
    code_parts: list[str] = []
    comments: list[str] = []
    for line in text.splitlines():
        match = UNESCAPED_PERCENT.search(line)
        if match:
            index = match.end() - 1
            code_parts.append(line[:index])
            comments.append(line[index:])
        else:
            code_parts.append(line)
    return "".join("".join(code_parts).split()), comments


def _verify(before: str, after: str) -> None:
    """Verify formatting only changed whitespace and preserved comment boundaries."""
    before_code, before_comments = _split_code_and_comments(_normalize_whitespace(before))
    after_code, after_comments = _split_code_and_comments(after)
    if before_code != after_code:
        raise ValueError("Formatting altered non-whitespace TeX content.")
    if before_comments != after_comments:
        raise ValueError("Formatting altered or moved a TeX comment boundary.")


def _run_latexindent(binary: str, text: str, config: Path) -> str:
    """Run latexindent inside an isolated temporary directory without modifying the repo."""
    with TemporaryDirectory() as tmp_str:
        tmp = Path(tmp_str)
        src = tmp / "input.tex"
        dst = tmp / "output.tex"
        src.write_bytes(text.encode("utf-8"))
        args = [
            binary,
            "-m",
            "-s",
            f"-l={config}",
            f"-c={tmp}{os.sep}",
            f"-o={dst}",
            str(src),
        ]
        result = subprocess.run(
            args,
            cwd=tmp,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            errors="replace",
            timeout=60,
            check=False,
        )
        if result.returncode or not dst.is_file():
            detail = (result.stderr or result.stdout).strip()
            if not detail:
                log = tmp / "indent.log"
                if log.is_file():
                    lines = log.read_text(encoding="utf-8", errors="replace").splitlines()
                    detail = "\n".join(lines[-8:])
            raise ValueError(f"latexindent failed: {detail or f'exit {result.returncode}'}")
        return dst.read_text(encoding="utf-8")


def _format_once(binary: str, text: str, config: Path) -> str:
    prepared = _normalize_whitespace(text)
    if not prepared:
        return ""
    indented = _run_latexindent(binary, prepared, config)
    return _normalize_whitespace(indented)


def _prepare(binary: str, text: str, config: Path) -> str:
    first = _format_once(binary, text, config)
    _verify(text, first)
    second = _format_once(binary, first, config)
    if second != first:
        raise ValueError("Formatting is unstable on a second pass.")
    return first


def _write(path: Path, original: bytes, result: str) -> None:
    with NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        temp = Path(stream.name)
    try:
        temp.write_bytes(result.encode("utf-8"))
        temp.chmod(path.stat().st_mode)
        if path.is_symlink() or path.read_bytes() != original:
            raise ValueError("File changed while processing. Review the current file and retry.")
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def _resolve_config(config: Path | None) -> Path:
    if config is None:
        return DEFAULT_CONFIG.resolve()
    if (
        config.suffix.lower() not in {".yaml", ".yml"}
        or not config.is_file()
        or config.is_symlink()
    ):
        raise ValueError("Expected a regular .yaml or .yml config file, not a symlink.")
    return config.resolve()


def _validate_targets(paths: list[Path]) -> list[Path]:
    seen: set[Path] = set()
    validated: list[Path] = []
    for path in paths:
        if path.suffix.lower() != ".tex" or not path.is_file() or path.is_symlink():
            raise ValueError(f"Expected a regular .tex file, not a symlink: {path}")
        resolved = path.resolve()
        if resolved in seen:
            raise ValueError(f"Duplicate target file: {path}")
        seen.add(resolved)
        validated.append(path)
    return validated


def main(argv: list[str] | None = None) -> int:
    """Run one formatting operation. Return 1 for check findings and 2 for errors."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["check", "format"])
    parser.add_argument("paths", nargs="+", type=Path, help="UTF-8 LaTeX file(s)")
    parser.add_argument("--apply", action="store_true", help="write the proposed changes")
    parser.add_argument("--config", type=Path, help="custom latexindent YAML configuration")
    args = parser.parse_args(argv)
    if args.apply and args.action == "check":
        parser.error("check is read-only")
    try:
        config = _resolve_config(args.config)
        targets = _validate_targets(args.paths)
        binary = _find_latexindent()
        # Prepare and verify every file before writing any of them.
        planned: list[tuple[Path, bytes, str, str]] = []
        for path in targets:
            original = path.read_bytes()
            text = original.decode("utf-8")
            result = _prepare(binary, text, config)
            planned.append((path, original, text, result))

        changed = False
        for path, original, text, result in planned:
            if result != text:
                changed = True
                diff = difflib.unified_diff(
                    text.splitlines(keepends=True),
                    result.splitlines(keepends=True),
                    fromfile=str(path),
                    tofile=f"{path} (proposed)",
                )
                for line in diff:
                    print(
                        line,
                        end="" if line.endswith("\n") else "\n\\ No newline at end of file\n",
                    )
                if args.apply:
                    _write(path, original, result)
            state = "unchanged" if result == text else "written" if args.apply else "preview only"
            print(f"{path}: {state}")

        if args.action == "check" and changed:
            return 1
        return 0
    except (OSError, ValueError, subprocess.TimeoutExpired) as error:
        print(f"texfmt: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
