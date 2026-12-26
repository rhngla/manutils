# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""Check local TeX dependencies and build manuscripts with latexmk."""

import argparse
import hashlib
import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from tempfile import TemporaryDirectory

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
    if project.engine in missing:
        if sys.platform == "darwin":
            print(
                "Check /Library/TeX/texbin on PATH. For a small TeX Live installation, "
                "consider BasicTeX (brew install --cask basictex)."
            )
        elif sys.platform == "win32":
            print("Check TeX Live or MiKTeX on PATH.")
        else:
            print("Check your distribution's TeX Live packages and PATH.")
    if missing:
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


def _cache_home() -> Path:
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Caches"
    if sys.platform == "win32":
        return Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
    xdg = Path(os.environ.get("XDG_CACHE_HOME", ""))
    return xdg if xdg.is_absolute() else Path.home() / ".cache"


def _digest(text: str) -> str:
    return hashlib.sha256(os.fsencode(text)).hexdigest()[:16]


def _cache(root: Path) -> Path:
    """Reject overlapping trees, redirected paths and directories we don't own."""
    base = _cache_home().resolve() / "manutils" / "tex"
    slug = re.sub(r"[^a-zA-Z0-9_-]", "-", root.name)[:40]
    cache = base / f"{slug}-{_digest(str(root))}"
    if cache.resolve() != cache or cache.is_relative_to(root) or root.is_relative_to(base):
        raise ValueError("Unsafe or overlapping cache and manuscript paths.")
    owner = cache / ".manutils"
    if cache.exists() and (
        owner.is_symlink() or not owner.is_file() or owner.read_bytes() != os.fsencode(root)
    ):
        raise ValueError(f"Unrecognized cache directory: {cache}")
    return cache


def _clean(target: Path) -> int:
    root = target if target.is_dir() else _entry(target).parent
    cache = _cache(root)
    if cache.exists():
        shutil.rmtree(cache)
        print(f"Removed build cache: {cache}")
    else:
        print(f"No build cache for {root}")
    return 0


def _ignore(directory: str, names: list[str]) -> set[str]:
    skip = {".git", ".venv", "node_modules", "__pycache__"}
    for name in set(names) - skip:
        path = Path(directory) / name
        if path.is_symlink() or not (path.is_file() or path.is_dir()):
            raise ValueError(f"Cannot stage symlinks or special files: {path}")
    return skip


def _report(log: Path) -> None:
    text = _read(log) if log.is_file() else ""
    pages = re.search(r"Output written on .*?\((\d+) pages?[,)]", text.replace("\n", ""))
    if pages:
        print(f"Pages: {pages[1]}")
    print(f"Boxes: {text.count('Overfull ')} overfull, {text.count('Underfull ')} underfull")
    warnings = [line for line in text.splitlines() if "Warning:" in line]
    blg = log.with_suffix(".blg")
    if blg.is_file():
        warnings.extend(
            line for line in _read(blg).splitlines() if re.search("Warning--|WARN -", line)
        )
    warnings.sort(
        key=lambda line: not re.search("undefined|multiply defined|multiply-defined", line, re.I)
    )
    for line in warnings[:12]:
        print(line)
    if len(warnings) > 12:
        print(f"{len(warnings) - 12} additional warnings. See logs in {log.parent}")


def _compile(project: _Project, work: Path, out: Path) -> Path:
    args = [
        "latexmk",
        "-norc",
        ENGINES[project.engine],
        "-no-shell-escape",
        "-file-line-error",
        "-interaction=nonstopmode",
        "-halt-on-error",
        f"-outdir={out}",
        project.main.name,
    ]
    log = out / project.main.with_suffix(".log").name
    pdf = log.with_suffix(".pdf")
    transcript = out / "latexmk.txt"
    with transcript.open("wb") as stream:
        result = subprocess.run(
            args,
            cwd=work,
            stdin=subprocess.DEVNULL,
            stdout=stream,
            stderr=subprocess.STDOUT,
            env={**os.environ, "openout_any": "p"},
            check=False,
        )
    if result.returncode or pdf.is_symlink() or not pdf.is_file():
        lines = _read(transcript).splitlines()
        errors = [line for line in lines if re.search(r"^!|:\d+:|Error:|^Latexmk: .*issing", line)]
        print("\n".join(errors[:8] or lines[-14:]), file=sys.stderr)
        raise ValueError(f"Build failed. See {transcript}")
    with pdf.open("rb") as stream:
        if stream.read(5) != b"%PDF-":
            raise ValueError(f"Invalid PDF. See {transcript}")
    _report(log)
    return pdf


def _build(project: _Project, rebuild: bool, output: Path | None) -> int:
    main = project.main
    if not re.fullmatch(r"[\w][\w .-]*\.tex", main.name):
        raise ValueError("Use a simple TeX filename starting with a letter, number or underscore.")
    if any(not shutil.which(tool) for tool in project.required):
        return _doctor(project)
    cache = _cache(main.parent)
    if output:
        output = output.expanduser().absolute()
        if output.suffix.lower() != ".pdf" or output.resolve().is_relative_to(cache.parent):
            raise ValueError("Choose a .pdf destination outside the build cache.")
        if output.exists() or output.is_symlink() or not output.parent.is_dir():
            raise ValueError("Choose a new PDF filename in an existing directory.")
    if not cache.exists():
        cache.mkdir(parents=True, mode=0o700)
        (cache / ".manutils").write_bytes(os.fsencode(main.parent))
    out = cache / f"{project.engine}-{_digest(main.name)}"
    if out.is_symlink() or (out.exists() and any(p.is_symlink() for p in out.rglob("*"))):
        raise ValueError("Refusing redirected build directory.")
    with TemporaryDirectory(dir=cache) as tmp:
        work = Path(tmp) / "src"
        shutil.copytree(main.parent, work, ignore=_ignore)
        # latexmk tracks edits, but may reuse a cached bibliography if its source vanishes.
        names = sorted(str(p.relative_to(work)) for p in work.rglob("*"))
        signature = _digest("\0".join(names))
        inputs = out / ".inputs"
        if out.exists() and (rebuild or not inputs.is_file() or _read(inputs) != signature):
            shutil.rmtree(out)
        out.mkdir(exist_ok=True)
        inputs.write_text(signature, encoding="utf-8")
        pdf = _compile(project, work, out)
    if output:
        with pdf.open("rb") as source, output.open("xb") as dest:
            shutil.copyfileobj(source, dest)
    print(f"PDF: {output or pdf}")
    return 0


def main(argv: list[str] | None = None) -> int:
    """Run a manuscript operation and return its exit status."""
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    doctor = commands.add_parser("doctor", help="check local tools and manuscript dependencies")
    pdf = commands.add_parser("pdf", help="build a PDF in the project cache")
    clean = commands.add_parser("clean", help="remove all cached builds for one manuscript")
    for command in (doctor, pdf, clean):
        command.add_argument("target", type=Path, help="manuscript directory or main .tex file")
    for command in (doctor, pdf):
        command.add_argument("--engine", choices=ENGINES)
    pdf.add_argument("--rebuild", action="store_true", help="start with fresh build files")
    pdf.add_argument("--output", type=Path, help="also export to a new .pdf file")
    args = parser.parse_args(argv)
    try:
        target = args.target.expanduser()
        if target.is_symlink() and not target.is_dir():
            raise ValueError("Specify a regular .tex file.")
        target = target.resolve()
        if args.command == "clean":
            return _clean(target)
        project = _inspect(_entry(target), args.engine)
        if args.command == "doctor":
            return _doctor(project)
        return _build(project, args.rebuild, args.output)
    except (OSError, ValueError, subprocess.TimeoutExpired) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
