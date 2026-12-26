import pytest

from tools.tex import tex


def test_doctor_follows_local_files_and_skips_optional_packages(tmp_path, monkeypatch, capsys):
    (tmp_path / "paper.tex").write_text(
        r"""\documentclass[submit]{journal}
        % \usepackage{fontspec}
        \input{chapter}
        \bibliographystyle{local}
        \bibliography{refs}
        """
    )
    (tmp_path / "journal.cls").write_text(
        r"""\RequirePackage{first, second}
        \IfFileExists{optional.sty}{\RequirePackage{optional}}{}
        """
    )
    (tmp_path / "chapter.tex").write_text(r"\input{paper}\usepackage{nested}")
    (tmp_path / "nested.sty").write_text(r"\RequirePackage{third}")
    (tmp_path / "local.bst").touch()
    (tmp_path / "refs.bib").touch()
    monkeypatch.setattr(tex.shutil, "which", lambda tool: "/bin/" + tool)

    def lookup(root, *args):
        if args == ("-var-value=TEXMFROOT",):
            return "/texlive"
        assert args == ("first.sty", "second.sty", "third.sty")
        return "/dist/first.sty\n/dist/second.sty\n/dist/third.sty"

    monkeypatch.setattr(tex, "_kpsewhich", lookup)
    assert tex.main(["doctor", str(tmp_path)]) == 0
    out = capsys.readouterr().out
    assert "bibtex:" in out and "pdflatex:" in out and "biber:" not in out


@pytest.mark.parametrize(
    ("source", "engine", "backend"),
    [
        (r"\usepackage{fontspec,biblatex}", "xelatex", "biber"),
        (
            "% !TeX program = LuaLaTeX\n" + r"\usepackage[backend = bibtex]{biblatex}"
            r"\addbibresource{refs.bib}",
            "lualatex",
            "bibtex",
        ),
        (r"\usepackage{natbib}", "pdflatex", None),
    ],
)
def test_engine_and_backend(tmp_path, source, engine, backend):
    main = tmp_path / "main.tex"
    main.write_text(source)
    project = tex._inspect(main, None)
    assert (project.engine, project.backend) == (engine, backend)
    assert tex._inspect(main, "pdflatex").engine == "pdflatex"


def test_missing_tools_and_ambiguous_roots(tmp_path, monkeypatch, capsys):
    for name in ("first.tex", "second.tex"):
        (tmp_path / name).write_text(r"\documentclass{article}")
    assert tex.main(["doctor", str(tmp_path)]) == 2
    assert "explicitly" in capsys.readouterr().err
    monkeypatch.setattr(tex.shutil, "which", lambda tool: None)
    monkeypatch.setattr(tex.sys, "platform", "darwin")
    assert tex.main(["doctor", str(tmp_path / "second.tex")]) == 1
    out = capsys.readouterr().out
    assert "BasicTeX" in out and "latexmk" in out and "biber" not in out


def test_unresolved_files(tmp_path, monkeypatch, capsys):
    (tmp_path / "main.tex").write_text(r"\usepackage{missing}\bibliography{gone}")
    monkeypatch.setattr(tex.shutil, "which", lambda tool: "/bin/" + tool)
    monkeypatch.setattr(tex, "_kpsewhich", lambda *args: "")
    assert tex.main(["doctor", str(tmp_path)]) == 1
    out = capsys.readouterr().out
    assert "missing.sty" in out and "gone.bib" in out and "tlmgr search" in out
