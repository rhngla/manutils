# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""Check local TeX dependencies and build manuscripts with latexmk."""

import argparse
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

ENGINES = {"pdflatex": "-pdf", "xelatex": "-xelatex", "lualatex": "-lualatex"}
COMMAND = re.compile(
    r"\\(documentclass|LoadClass|usepackage|RequirePackage|input|include|"
    r"bibliographystyle|bibliography|addbibresource)\s*(?:\[([^\]]*)\]\s*)?\{([^{}]+)\}"
)
SUFFIX = {
    "documentclass": ".cls",
    "LoadClass": ".cls",
    "usepackage": ".sty",
    "RequirePackage": ".sty",
    "bibliographystyle": ".bst",
    "bibliography": ".bib",
    "addbibresource": ".bib",
    "input": ".tex",
    "include": ".tex",
}


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


def _source(path: Path) -> str:
    text = re.sub(r"(?<!\\)%[^\n]*", "", _read(path)).split(r"\end{document}")[0]
    # A common optional dependency in journal classes.
    return re.sub(
        r"\\IfFileExists\s*\{([\w.-]+)\.sty\}\s*\{\s*"
        r"\\(?:RequirePackage|usepackage)\s*(?:\[[^\]]*\])?\s*\{\1\}\s*\}",
        "",
        text,
    )


def _entry(target: Path) -> Path:
    if target.is_dir() and (target / "main.tex").is_file():
        target = target / "main.tex"
    if target.is_dir():
        candidates = [
            p for p in target.glob("*.tex") if p.is_file() and r"\documentclass" in _source(p)
        ]
        if len(candidates) != 1:
            raise ValueError("Specify the main .tex file explicitly.")
        target = candidates[0]
    if not target.is_file() or target.suffix != ".tex" or target.is_symlink():
        raise ValueError("Expected a manuscript directory or a regular .tex file.")
    return target


@dataclass
class _Project:
    main: Path
    engine: str
    backend: str | None = None
    files: set[str] = field(default_factory=set)

    @property
    def required(self) -> list[str]:
        return ["latexmk", self.engine] + ([self.backend] if self.backend else [])


def _inspect(main: Path, engine: str | None) -> _Project:
    """Estimate requirements from literal declarations, following local inputs once."""
    directive = re.search(r"(?im)^\s*%\s*!tex\s+(?:ts-)?program\s*=\s*(\S+)", _read(main))
    engine = engine or (directive[1].lower() if directive else None)
    if engine and engine not in ENGINES:
        raise ValueError(f"Unsupported TeX program {engine!r}. Specify --engine.")
    project = _Project(main, engine or "pdflatex")
    pending = [main]
    seen = set()
    while pending:
        path = pending.pop()
        if path in seen:
            continue
        seen.add(path)
        for command, options, names in COMMAND.findall(_source(path)):
            suffix = SUFFIX[command]
            for name in map(str.strip, names.split(",")):
                if not re.fullmatch(r"[\w][\w. /-]*", name) or ".." in Path(name).parts:
                    continue
                if suffix == ".sty":
                    if not engine and name in {"fontspec", "unicode-math"}:
                        project.engine = "xelatex"
                    if name == "biblatex":
                        project.backend = (
                            "bibtex" if re.search(r"backend\s*=\s*bibtex", options) else "biber"
                        )
                if suffix == ".bib" and not project.backend:
                    project.backend = "biber" if command == "addbibresource" else "bibtex"
                filename = name if name.endswith(suffix) else name + suffix
                local = main.parent / filename
                if local.is_file() and local.resolve().is_relative_to(main.parent):
                    if suffix in {".tex", ".cls", ".sty"}:
                        pending.append(local)
                else:
                    project.files.add(filename)
    return project


def _kpsewhich(root: Path, *args: str) -> str:
    return subprocess.run(
        ["kpsewhich", *args],
        cwd=root,
        capture_output=True,
        text=True,
        errors="replace",
        timeout=30,
        check=False,
    ).stdout.strip()


def _doctor(project: _Project) -> int:
    print(f"Main file: {project.main}")
    missing = []
    for tool in project.required:
        path = shutil.which(tool)
        print(f"{tool}: {path or 'missing from PATH'}")
        if not path:
            missing.append(tool)
    if missing:
        if sys.platform == "darwin":
            print(
                "Check /Library/TeX/texbin on PATH. For a small TeX Live installation, "
                "consider BasicTeX (brew install --cask basictex)."
            )
        elif sys.platform == "win32":
            print("Check TeX Live or MiKTeX on PATH.")
        else:
            print("Check your distribution's TeX Live packages and PATH.")
        print("Use your existing package manager to add missing tools: " + ", ".join(missing))

    if not shutil.which("kpsewhich"):
        print("File checks skipped. Add kpsewhich to PATH to check TeX packages.")
        return int(bool(missing))
    root = project.main.parent
    print(f"TeX root: {_kpsewhich(root, '-var-value=TEXMFROOT') or 'unknown'}")
    files = sorted(project.files)
    found = _kpsewhich(root, *files).splitlines() if files else []
    unresolved = [f for f in files if not any(Path(p).match(f) for p in found)]
    if unresolved:
        print("Could not locate (some declarations may be conditional): " + ", ".join(unresolved))
        print(
            "Check local inputs. For TeX Live packages, look up the provider with "
            "tlmgr search --global --file '/FILENAME$' before installing."
        )
    else:
        print("Found all detected files. A build may reveal additional dependencies.")
    return int(bool(missing or unresolved))


def main(argv: list[str] | None = None) -> int:
    """Run a manuscript operation and return its exit status."""
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    doctor = commands.add_parser("doctor", help="check local tools and manuscript dependencies")
    doctor.add_argument("target", type=Path, help="manuscript directory or main .tex file")
    doctor.add_argument("--engine", choices=ENGINES)
    args = parser.parse_args(argv)
    try:
        entry = _entry(args.target.expanduser().resolve())
        return _doctor(_inspect(entry, args.engine))
    except (OSError, ValueError, subprocess.TimeoutExpired) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
