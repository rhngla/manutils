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
        "@article{,title={Missing key}}",
        "@article{bad key,title={Space in key}}",
        "@article{A,}",
        "@article{A,title={One},% comment\n author={Someone}}",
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


PREPRINT = """@article{doe2020example,
 author={Jane Doe},title={A tiny example},year={2020},
 journal={arXiv preprint arXiv:2001.00001},
 note={local annotation}, custom={keep}
}"""
HIT = """@inproceedings{providerKey,
 author={Jane Doe},
 title={A tiny example},
 booktitle={Example Meeting},
 year={2021},
 url={https://example.org/paper},
 doi={10.0000/example},
 month={May},
 timestamp={today},
 abstract={lots of text}
}"""


def _fake_index(monkeypatch, *hits):
    def index(entries):
        return {
            key: [h.splitlines(keepends=True) for h in hits]
            for entry in entries
            for key in bib._title_keys(entry)
        }

    monkeypatch.setattr(bib, "_index_candidates", index)


def test_publication_update_only_selected_key(path, monkeypatch, capsys):
    other = PREPRINT.replace("doe2020example", "another")
    original = PREPRINT + "\n\n" + other
    path.write_text(original)
    _fake_index(monkeypatch, HIT)
    args = ["update", str(path), "--key", "doe2020example"]
    assert bib.main(args) == 0
    assert path.read_text() == original
    assert "doe2021example" in capsys.readouterr().out
    assert bib.main([*args, "--apply"]) == 0
    result = path.read_text()
    assert result.startswith("@inproceedings{doe2020example,")
    assert result.endswith(other)
    assert "eprint = {2001.00001}" in result
    assert "10.0000/example" in result and "https://example.org/paper" in result
    assert "local annotation" in result and "custom = {keep}" in result
    assert all(s not in result for s in ["timestamp", "abstract", "month", "providerKey"])
    assert bib.main([*args, "--apply"]) == 0
    assert path.read_text() == result


@pytest.mark.parametrize(
    ("entry", "hits"),
    [
        (PREPRINT, []),
        (PREPRINT, [HIT, HIT.replace("Meeting", "Symposium")]),
        (PREPRINT, [HIT.replace("Jane Doe", "John Smith")]),
        (PREPRINT.replace("note=", "doi={10.0000/different}, note="), [HIT]),
        (PREPRINT, [HIT.replace("month=", "eprint={2101.98765}, month=")]),
        (PREPRINT.replace("arXiv preprint arXiv:2001.00001", "Some Journal"), [HIT]),
    ],
)
def test_unmatched_or_conflicting_records_are_skipped(path, monkeypatch, entry, hits):
    _fake_index(monkeypatch, *hits)
    path.write_text(entry)
    assert bib.main(["update", str(path), "--apply"]) == 0
    assert path.read_text() == entry


def test_clean_preserves_crlf_and_refuses_empty_results(path):
    path.write_bytes(b"@article{A,title={X},month=jan}\r\n")
    assert bib.main(["clean", str(path), "--apply"]) == 0
    assert path.read_bytes() == b"@article{A,\r\n title = {X}\r\n}\r\n"
    path.write_text("@article{A,month=jan}")
    assert bib.main(["clean", str(path), "--apply"]) == 2
    assert path.read_text() == "@article{A,month=jan}"
