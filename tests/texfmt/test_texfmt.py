import re
import shutil
import stat

import pytest

from tools.texfmt import texfmt

SENTENCE_SPLIT = re.compile(
    r"(?<!\b[A-Z])(?<!\be\.g)(?<!\bi\.e)(?<!\bal)(?<!\bvs)(?<!\bcf)"
    r"(?<!\bFig)(?<!\bFigs)(?<!\bEq)(?<!\bEqs)(?<!\bSec)(?<!\bRef)(?<!\bNo)(?<!\betc)"
    r"([.?!])[ \t]+(?=[A-Z\\])"
)


def _fake_indent(binary, text, config):
    """Simple sentence splitter matching the bundled latexindent.yaml for unit tests."""
    lines = []
    in_verbatim = False
    for line in text.splitlines():
        if r"\begin{verbatim}" in line:
            in_verbatim = True
            lines.append(line)
            continue
        if r"\end{verbatim}" in line:
            in_verbatim = False
            lines.append(line)
            continue
        match = texfmt.UNESCAPED_PERCENT.search(line)
        if in_verbatim or match:
            lines.append(line)
        else:
            lines.append(SENTENCE_SPLIT.sub(r"\1\n", line.lstrip()))
    return "\n".join(lines) + ("\n" if text.endswith("\n") else "")


@pytest.fixture
def fake_latexindent(monkeypatch):
    calls = []
    monkeypatch.setattr(texfmt, "_find_latexindent", lambda: "/usr/bin/latexindent")

    def run(binary, text, config):
        calls.append((binary, config))
        return _fake_indent(binary, text, config)

    monkeypatch.setattr(texfmt, "_run_latexindent", run)
    return calls


def test_check_and_format_preview_and_apply(tmp_path, fake_latexindent, capsys):
    folder = tmp_path / "manuscript folder"
    folder.mkdir()
    doc = folder / "with spaces.tex"
    original = (
        b"\\documentclass{article}\r\n"
        b"\\begin{document}\r\n"
        b"\tFirst sentence. Second sentence with e.g. P. G. Allen and Fig. 1.   \r\n"
        b"\\end{document}\r\n\r\n"
    )
    doc.write_bytes(original)
    doc.chmod(0o640)

    assert texfmt.main(["check", str(doc)]) == 1
    assert "preview only" in capsys.readouterr().out
    assert doc.read_bytes() == original

    assert texfmt.main(["format", str(doc)]) == 0
    out = capsys.readouterr().out
    assert "preview only" in out
    assert "-First sentence." not in out
    assert doc.read_bytes() == original

    assert texfmt.main(["format", str(doc), "--apply"]) == 0
    assert "written" in capsys.readouterr().out
    formatted = doc.read_bytes()
    assert b"\r" not in formatted
    assert b"\t" not in formatted
    assert formatted == (
        b"\\documentclass{article}\n"
        b"\\begin{document}\n"
        b"First sentence.\n"
        b"Second sentence with e.g. P. G. Allen and Fig. 1.\n"
        b"\\end{document}\n"
    )
    assert stat.S_IMODE(doc.stat().st_mode) == 0o640
    assert sorted(p.name for p in folder.iterdir()) == ["with spaces.tex"]

    assert texfmt.main(["check", str(doc)]) == 0
    assert "unchanged" in capsys.readouterr().out
    assert texfmt.main(["format", str(doc), "--apply"]) == 0
    assert "unchanged" in capsys.readouterr().out
    assert doc.read_bytes() == formatted


def test_whitespace_normalization_and_empty_files(tmp_path, fake_latexindent):
    empty = tmp_path / "empty.tex"
    empty.write_bytes(b" \t \r\n\r\n")
    assert texfmt.main(["format", str(empty), "--apply"]) == 0
    assert empty.read_bytes() == b""
    assert fake_latexindent == []

    tabbed = tmp_path / "tabs.tex"
    tabbed.write_bytes(b"\\begin{verbatim}\r\n\ta\t=\t1  \r\n\\end{verbatim}")
    assert texfmt.main(["format", str(tabbed), "--apply"]) == 0
    assert tabbed.read_bytes() == b"\\begin{verbatim}\n    a    =    1\n\\end{verbatim}\n"


def test_multiple_files_abort_atomically_on_error(tmp_path, monkeypatch, capsys):
    first = tmp_path / "a.tex"
    second = tmp_path / "b.tex"
    first.write_text("One. Two.\n", encoding="utf-8")
    second.write_text("Three. Four.\n", encoding="utf-8")
    monkeypatch.setattr(texfmt, "_find_latexindent", lambda: "/usr/bin/latexindent")

    def run(binary, text, config):
        if "Three." in text:
            return "Three.\nDeleted.\n"
        return _fake_indent(binary, text, config)

    monkeypatch.setattr(texfmt, "_run_latexindent", run)
    assert texfmt.main(["format", str(first), str(second), "--apply"]) == 2
    assert "altered non-whitespace" in capsys.readouterr().err
    assert first.read_text(encoding="utf-8") == "One. Two.\n"
    assert second.read_text(encoding="utf-8") == "Three. Four.\n"


def test_safety_rejects_comment_boundary_crossing(tmp_path, monkeypatch, capsys):
    doc = tmp_path / "comments.tex"
    doc.write_text("First sentence. % note\nSecond sentence.\n", encoding="utf-8")
    monkeypatch.setattr(texfmt, "_find_latexindent", lambda: "/usr/bin/latexindent")
    monkeypatch.setattr(
        texfmt,
        "_run_latexindent",
        lambda binary, text, config: "First sentence. % note Second sentence.\n",
    )

    assert texfmt.main(["format", str(doc), "--apply"]) == 2
    assert "altered non-whitespace" in capsys.readouterr().err

    # Also catch moving text between two comments with identical non-whitespace code.
    doc.write_text("Code. % one\n% two\n", encoding="utf-8")
    monkeypatch.setattr(
        texfmt,
        "_run_latexindent",
        lambda binary, text, config: "Code. % one % two\n",
    )
    assert texfmt.main(["format", str(doc), "--apply"]) == 2
    assert "comment boundary" in capsys.readouterr().err


def test_escaped_percent_and_newline_comment_splitting():
    text = "Gain is 50\\% here.\nLine break\\\\% real comment\nLiteral\\\\\\% still code % tail\n"
    code, comments = texfmt._split_code_and_comments(text)
    assert code == "Gainis50\\%here.Linebreak\\\\Literal\\\\\\%stillcode"
    assert comments == ["% real comment", "% tail"]


def test_safety_rejects_unstable_second_pass(tmp_path, monkeypatch, capsys):
    doc = tmp_path / "flip.tex"
    doc.write_text("First. Second.\n", encoding="utf-8")
    monkeypatch.setattr(texfmt, "_find_latexindent", lambda: "/usr/bin/latexindent")
    passes = iter(["First.\nSecond.\n", "First. Second.\n"])
    monkeypatch.setattr(texfmt, "_run_latexindent", lambda binary, text, config: next(passes))

    assert texfmt.main(["format", str(doc), "--apply"]) == 2
    assert "unstable on a second pass" in capsys.readouterr().err
    assert doc.read_text(encoding="utf-8") == "First. Second.\n"


def test_toctou_detects_concurrent_modification(tmp_path, monkeypatch, capsys):
    doc = tmp_path / "race.tex"
    doc.write_text("First. Second.\n", encoding="utf-8")
    monkeypatch.setattr(texfmt, "_find_latexindent", lambda: "/usr/bin/latexindent")

    def run(binary, text, config):
        if doc.read_text(encoding="utf-8") == "First. Second.\n":
            doc.write_text("Concurrent edit.\n", encoding="utf-8")
        return _fake_indent(binary, text, config)

    monkeypatch.setattr(texfmt, "_run_latexindent", run)
    assert texfmt.main(["format", str(doc), "--apply"]) == 2
    assert "changed while processing" in capsys.readouterr().err
    assert doc.read_text(encoding="utf-8") == "Concurrent edit.\n"


def test_binary_lookup_fallback_and_missing_error(tmp_path, monkeypatch, capsys):
    doc = tmp_path / "main.tex"
    doc.write_text("Hello.\n", encoding="utf-8")

    monkeypatch.setattr(
        texfmt.shutil,
        "which",
        lambda name: "/conda/bin/latexindent.pl" if name == "latexindent.pl" else None,
    )
    assert texfmt._find_latexindent() == "/conda/bin/latexindent.pl"

    monkeypatch.setattr(texfmt.shutil, "which", lambda name: None)
    assert texfmt.main(["check", str(doc)]) == 2
    err = capsys.readouterr().err
    assert "latexindent" in err and "latexindent.pl" in err


def test_input_validation_and_custom_config(tmp_path, fake_latexindent, capsys):
    doc = tmp_path / "paper.tex"
    doc.write_text("One. Two.\n", encoding="utf-8")
    other = tmp_path / "notes.txt"
    other.write_text("One. Two.\n", encoding="utf-8")
    link = tmp_path / "link.tex"
    link.symlink_to(doc)
    custom = tmp_path / "custom.yaml"
    custom.write_text('defaultIndent: "  "\n', encoding="utf-8")
    bad_cfg = tmp_path / "custom.toml"
    bad_cfg.write_text("", encoding="utf-8")

    with pytest.raises(SystemExit):
        texfmt.main(["check", str(doc), "--apply"])
    assert texfmt.main(["check", str(other)]) == 2
    assert texfmt.main(["check", str(link)]) == 2
    assert texfmt.main(["check", str(doc), str(doc)]) == 2
    assert texfmt.main(["check", str(doc), "--config", str(bad_cfg)]) == 2

    assert texfmt.main(["format", str(doc), "--config", str(custom)]) == 0
    assert fake_latexindent[-1][1] == custom.resolve()


@pytest.mark.skipif(
    not (shutil.which("latexindent") or shutil.which("latexindent.pl")),
    reason="latexindent not available on PATH",
)
def test_real_latexindent_integration(tmp_path):
    doc = tmp_path / "integration.tex"
    doc.write_bytes(
        b"\\documentclass{article}\r\n"
        b"\\begin{document}\r\n"
        b"\tWe tested e.g. P. G. Allen et al. \\cite{a2020} in Fig. 1. "
        b"Accuracy reached 50\\%. See Eq. 2 for details!   \r\n"
        b"Keep inline comments untouched. % do not merge\r\n"
        b"% standalone comment\r\n"
        b"Next paragraph after comment. Second sentence here.\r\n"
        b"\\begin{tabular}{ll}\r\n"
        b"a & b \\\\\r\n"
        b"long & c \\\\\r\n"
        b"\\end{tabular}\r\n"
        b"\\end{document}\r\n"
    )
    assert texfmt.main(["check", str(doc)]) == 1
    assert texfmt.main(["format", str(doc), "--apply"]) == 0
    result = doc.read_text(encoding="utf-8")
    assert result == (
        "\\documentclass{article}\n"
        "\\begin{document}\n"
        "We tested e.g. P. G. Allen et al. \\cite{a2020} in Fig. 1.\n"
        "Accuracy reached 50\\%.\n"
        "See Eq. 2 for details!\n"
        "Keep inline comments untouched. % do not merge\n"
        "% standalone comment\n"
        "Next paragraph after comment.\n"
        "Second sentence here.\n"
        "\\begin{tabular}{ll}\n"
        "a & b \\\\\n"
        "long & c \\\\\n"
        "\\end{tabular}\n"
        "\\end{document}\n"
    )
    assert texfmt.main(["check", str(doc)]) == 0
    assert sorted(p.name for p in tmp_path.iterdir()) == ["integration.tex"]
