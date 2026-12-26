from pathlib import Path

import pytest

from tools.bib import bib


@pytest.fixture
def path(tmp_path):
    file = tmp_path / "with spaces.bib"
    file.write_bytes((Path(__file__).parent / "fixtures/sample.bib").read_bytes())
    return file


def test_format_preview_and_apply(path, capsys):
    original = path.read_bytes()
    assert bib.main(["check", str(path)]) == 1
    assert bib.main(["format", str(path)]) == 0
    assert "preview only" in capsys.readouterr().out
    assert path.read_bytes() == original
    assert bib.main(["format", str(path), "--apply"]) == 0
    formatted = path.read_text()
    assert formatted.index("Alpha") < formatted.index("Zulu2022")
    assert " month = mar," in formatted
    assert " title = {{DNA} and {RNA}}," in formatted
    assert " doi = {10.0000/example}," in formatted
    assert bib.main(["format", str(path), "--apply"]) == 0
    assert path.read_text() == formatted
    assert bib.main(["check", str(path)]) == 1  # Removable fields remain.
    assert bib.main(["clean", str(path), "--apply"]) == 0
    assert bib.main(["check", str(path)]) == 0


def test_cleanup_is_targeted_and_preserves_recovery_fields(path, capsys):
    untouched = "@book{Book,editor={A}, edition={2}, title={Book}}"
    original = (
        untouched + "\n\n@inproceedings{Talk,editor={B},month=jun,abstract={long}, "
        "title={Talk},url={https://example.org},privatefield={keep},doi={10.0000/test}}\n"
    )
    path.write_text(original)
    assert bib.main(["clean", str(path)]) == 0
    assert path.read_text() == original
    assert "privatefield" in capsys.readouterr().out
    assert bib.main(["clean", str(path), "--apply"]) == 0
    result = path.read_text()
    assert result.startswith(untouched)
    assert "privatefield = {keep}" in result
    assert "10.0000/test" in result and "https://example.org" in result
    assert all(token not in result for token in ["{B}", "month", "abstract"])
    assert bib.main(["clean", str(path), "--apply"]) == 0
    assert path.read_text() == result


@pytest.mark.parametrize(
    "text",
    [
        "@article{A,title={One}}\n@article{A,title={Two}}",
        "@article{A,title={One},TITLE={Two}}",
        "@comment{Retain me}\n@article{A,title={Hello}}",
        '@string{macro="A"}\n@article{A,title=macro}',
        "@article{A,title={Missing brace}",
        "@inproceedings{Z,crossref={A}}\n@proceedings{A,title={Book}}",
    ],
)
def test_unsafe_input_is_never_written(path, text):
    path.write_text(text)
    assert bib.main(["format", str(path), "--apply"]) == 2
    assert path.read_text() == text


@pytest.mark.parametrize("change", ["title", "key"])
def test_unexpected_rebiber_edits_are_blocked(path, monkeypatch, change, capsys):
    original = path.read_text()
    old = "DNA" if change == "title" else "Zulu2022"
    monkeypatch.setattr(
        bib.rebiber, "post_processing", lambda *a, **kw: original.replace(old, "bad")
    )
    assert bib.main(["format", str(path), "--apply"]) == 2
    if change == "key":
        assert "separately" in capsys.readouterr().err
    assert path.read_text() == original


def test_concurrent_edit_survives(path):
    original = path.read_bytes()
    path.write_text("collaborator edit")
    with pytest.raises(ValueError, match="changed"):
        bib._write(path, original, "overwrite")
    assert path.read_text() == "collaborator edit"
