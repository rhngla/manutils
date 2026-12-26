import shutil
import subprocess
from pathlib import Path

import pytest

from tools.tex import tex


@pytest.fixture
def manuscript(tmp_path, monkeypatch):
    monkeypatch.setattr(tex, "_cache_home", lambda: tmp_path / "build cache")
    root = tmp_path / "manuscript folder"
    root.mkdir()
    (root / "main.tex").write_text(r"\documentclass{article}\begin{document}Hello\end{document}")
    (root / ".git").mkdir()
    (root / ".gitignore").write_text("*.aux\n")
    (root / "main.aux").write_text("pre-existing file")
    (root / "figures").mkdir()
    (root / "figures" / "untracked.png").write_bytes(b"test")
    return root


def snapshot(root):
    return {
        p.relative_to(root): (p.stat().st_mtime_ns, p.read_bytes() if p.is_file() else None)
        for p in root.rglob("*")
    }


@pytest.fixture
def runs(monkeypatch):
    calls = []

    def run(args, *, cwd, stdout, **kwargs):
        assert args[:2] == ["latexmk", "-norc"] and "-no-shell-escape" in args
        assert not (cwd / ".git").exists()
        assert (cwd / "figures" / "untracked.png").read_bytes() == b"test"
        assert (cwd / args[-1]).is_file()
        out = Path(next(arg.removeprefix("-outdir=") for arg in args if arg.startswith("-outdir=")))
        pdf = out / Path(args[-1]).with_suffix(".pdf")
        calls.append((cwd, out, pdf.exists()))
        (cwd / "side-effect.txt").touch()
        if "bad input" in (cwd / args[-1]).read_text():
            stdout.write(b"main.tex:7: Undefined control sequence.\n")
            return subprocess.CompletedProcess(args, 1)
        stdout.write(b"Warning: transient\n")
        pdf.write_bytes(b"%PDF-1.5\n")
        pdf.with_suffix(".log").write_text(
            "LaTeX Warning: Reference 'foo' undefined\n"
            "Underfull \\hbox\nOutput written on main.pdf (12 p\nages, 100 bytes).\n"
        )
        pdf.with_suffix(".blg").write_text("Warning--missing author\n")
        return subprocess.CompletedProcess(args, 0)

    monkeypatch.setattr(tex.shutil, "which", lambda tool: "/bin/" + tool)
    monkeypatch.setattr(tex.subprocess, "run", run)
    return calls


def test_incremental_rebuild_and_final_diagnostics(manuscript, runs, capsys):
    before = snapshot(manuscript)
    args = ["pdf", str(manuscript)]
    assert tex.main(args) == 0
    output = capsys.readouterr().out
    assert "Pages: 12" in output and "1 underfull" in output
    assert "Reference 'foo' undefined" in output and "missing author" in output
    assert "transient" not in output
    assert tex.main(args) == 0
    assert tex.main([*args, "--rebuild"]) == 0
    assert [cached for _, _, cached in runs] == [False, True, False]
    assert all(not cwd.parent.exists() for cwd, _, _ in runs)
    assert snapshot(manuscript) == before
    (manuscript / "figures" / "new.png").touch()
    assert tex.main(args) == 0
    assert not runs[-1][2]


def test_failure_keeps_source_intact_and_never_exports_stale_pdf(manuscript, runs, capsys):
    args = ["pdf", str(manuscript / "main.tex")]
    assert tex.main(args) == 0
    capsys.readouterr()
    (manuscript / "main.tex").write_text("bad input")
    dest = manuscript / "export.pdf"
    before = snapshot(manuscript)
    assert tex.main([*args, "--output", str(dest)]) == 2
    output = capsys.readouterr()
    assert "PDF:" not in output.out and "main.tex:7:" in output.err
    assert runs[-1][2] and not runs[-1][0].exists()
    assert snapshot(manuscript) == before


def test_export_and_clean_are_project_scoped(manuscript, runs, tmp_path):
    sibling = tmp_path / "other" / manuscript.name
    shutil.copytree(manuscript, sibling)
    dest = tmp_path / "export.pdf"
    assert tex.main(["pdf", str(sibling)]) == 0
    assert tex.main(["pdf", str(manuscript), "--output", str(dest)]) == 0
    assert tex.main(["clean", str(manuscript)]) == 0
    assert tex.main(["clean", str(manuscript)]) == 0
    assert not runs[1][1].parent.exists()
    assert (runs[0][1] / "main.pdf").is_file()
    assert dest.read_bytes() == b"%PDF-1.5\n"
    assert tex.main(["pdf", str(sibling), "--output", str(dest)]) == 2
    assert len(runs) == 2


def test_refuse_unowned_or_redirected_cache(manuscript, runs, monkeypatch):
    cache = tex._cache(manuscript)
    cache.parent.mkdir(parents=True)
    cache.symlink_to(manuscript, target_is_directory=True)
    assert tex.main(["clean", str(manuscript)]) == 2
    cache.unlink()
    cache.mkdir()
    (cache / "precious").touch()
    assert tex.main(["clean", str(manuscript)]) == 2
    assert (cache / "precious").exists()
    monkeypatch.setattr(tex, "_cache_home", lambda: manuscript / "cache")
    before = snapshot(manuscript)
    assert tex.main(["pdf", str(manuscript)]) == 2
    assert not runs and snapshot(manuscript) == before


def test_staging_rejects_links(manuscript, runs):
    (manuscript / "link").symlink_to(manuscript / "main.tex")
    before = snapshot(manuscript)
    assert tex.main(["pdf", str(manuscript)]) == 2
    assert not runs and snapshot(manuscript) == before


@pytest.mark.skipif(
    not (shutil.which("latexmk") and shutil.which("pdflatex")), reason="requires local TeX"
)
def test_real_latexmk_success_incremental_and_failure(manuscript, capsys):
    (manuscript / ".latexmkrc").write_text('die "unexpected rc file";')
    source = manuscript / "main.tex"
    args = ["pdf", str(source)]
    before = snapshot(manuscript)
    assert tex.main(args) == 0
    pdf = next(tex._cache(manuscript).rglob("main.pdf"))
    assert pdf.read_bytes().startswith(b"%PDF-")
    modified = pdf.stat().st_mtime_ns
    assert tex.main(args) == 0
    assert pdf.stat().st_mtime_ns == modified
    assert snapshot(manuscript) == before
    capsys.readouterr()
    source.write_text(r"\documentclass{article}\begin{document}\badcommand\end{document}")
    before = snapshot(manuscript)
    assert tex.main(args) == 2
    assert "PDF:" not in capsys.readouterr().out
    assert snapshot(manuscript) == before


def test_missing_engine_skips_compilation(manuscript, runs, monkeypatch, capsys):
    monkeypatch.setattr(tex.shutil, "which", lambda name: None)
    assert tex.main(["pdf", str(manuscript), "--engine", "xelatex"]) == 1
    assert "xelatex: missing" in capsys.readouterr().out
    assert not runs and not tex._cache(manuscript).exists()


def test_redirected_output_is_never_written(manuscript, runs):
    args = ["pdf", str(manuscript)]
    assert tex.main(args) == 0
    transcript = runs[-1][1] / "latexmk.txt"
    transcript.unlink()
    transcript.symlink_to(manuscript / "main.tex")
    before = snapshot(manuscript)
    assert tex.main(args) == 2
    assert len(runs) == 1 and snapshot(manuscript) == before
