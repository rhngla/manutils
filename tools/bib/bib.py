# /// script
# requires-python = ">=3.10"
# dependencies = [
#   "bibtexparser==2.1.0",
#   "rebiber @ git+https://github.com/yuchenlin/rebiber.git@b917e36ec94084a84025eb06781b5aac96d1cedd",
#   "tomli>=2; python_version < '3.11'",
# ]
# ///
"""Preview and apply reviewable BibTeX transformations with ReBiber."""

import argparse
import difflib
import json
import os
import sys
from pathlib import Path
from tempfile import NamedTemporaryFile

import bibtexparser
from bibtexparser.model import Entry
from rebiber import normalize as rebiber

if sys.version_info >= (3, 11):
    import tomllib
else:
    import tomli as tomllib

POLICY = tomllib.loads(Path(__file__).with_name("policy.toml").read_text(encoding="utf-8"))
Records = dict[str, Entry]


def _parse(text: str) -> Records:
    library = bibtexparser.parse_string(text)
    records = {}
    for block in library.blocks:
        if not isinstance(block, Entry):
            reason = str(getattr(block, "error", "")) or type(block).__name__
            raise ValueError(
                f"Cannot safely rewrite block near line {block.start_line + 1}: {reason}"
            )
        if not block.key or any(c.isspace() for c in block.key):
            raise ValueError(f"Invalid citation key {block.key!r} near line {block.start_line + 1}")
        if not block.fields:
            raise ValueError(f"{block.key}: empty record")
        for field in block.fields:
            if not field.key or "%" in field.key or any(c.isspace() for c in field.key):
                raise ValueError(f"{block.key}: invalid field or embedded comment {field.key!r}")
            field.key = field.key.lower()
        if len({f.key for f in block.fields}) != len(block.fields):
            raise ValueError(f"{block.key}: duplicate field names")
        if block.key in records:
            raise ValueError(f"Duplicate entry key {block.key}")
        records[block.key] = block
    if not records and text.strip():
        raise ValueError("No valid BibTeX entries")
    return records


def _values(entry: Entry) -> dict[str, str]:
    return {f.key: f.value for f in entry.fields}


def _policy(entry: Entry) -> tuple[set[str], set[str]]:
    fields = set(_values(entry))
    kept = set(POLICY["keep"]).union(POLICY["extra"].get(entry.entry_type, []))
    dropped = set(POLICY["drop"]).union(POLICY["remove"].get(entry.entry_type, []))
    return (fields & dropped) - kept, fields - dropped - kept


def _render(records: Records, remove: set[str] | None = None) -> str:
    # ReBiber filters standalone month/macro lines. Feed each complete entry
    # as a single chunk, bypassing its lossy file loader and deduplication.
    return rebiber.post_processing(
        [[entry.raw] for entry in records.values()], sorted(remove or ()), [], sort=True
    )


def _check_keys(before: Records, after: Records) -> None:
    if before.keys() != after.keys():
        raise ValueError(
            f"Citation keys changed: missing {sorted(before.keys() - after.keys())}, "
            f"added {sorted(after.keys() - before.keys())}. "
            "Review any renames and matching TeX citations separately."
        )


def _verify(before: Records, after: Records, *, clean: bool) -> None:
    _check_keys(before, after)
    for key, old in before.items():
        new = after[key]
        remove = _policy(old)[0] if clean else set()
        expected = {k: v for k, v in _values(old).items() if k not in remove}
        if new.entry_type != old.entry_type or _values(new) != expected:
            raise ValueError(f"{key}: unexpected change in entry type or field values")
        for field in new.fields:
            if field.enclosing != old.fields_dict[field.key].enclosing:
                raise ValueError(f"{key}: changed macro or literal in {field.key}")


def _replace_entries(text: str, records: Records, replacements: dict[str, str]) -> str:
    """Splice only changed entries, preserving whitespace around other records."""
    chunks = []
    cursor = 0
    for key, entry in records.items():
        start = text.index(entry.raw, cursor)
        replacement = replacements.get(key, entry.raw)
        if key in replacements and "\r\n" in text:
            replacement = replacement.replace("\r\n", "\n").replace("\n", "\r\n")
        chunks.extend([text[cursor:start], replacement])
        cursor = start + len(entry.raw)
    return "".join(chunks) + text[cursor:]


def _prepare(text: str, records: Records, action: str) -> str:
    replacements = {}
    if action in {"check", "clean"}:
        for key, record in records.items():
            remove, unknown = _policy(record)
            if unknown:
                print(
                    f"{key}: review unrecognized fields (preserved): {', '.join(sorted(unknown))}"
                )
            if remove:
                print(f"{key}: removable: {', '.join(sorted(remove))}")
                if action == "clean":
                    replacements[key] = _render({key: record}, remove).rstrip()
    if action == "clean":
        result = _replace_entries(text, records, replacements)
    else:
        result = _render(records)
    parsed = _parse(result)
    _verify(records, parsed, clean=action == "clean")
    if action != "clean":
        if _render(parsed) != result:
            raise ValueError("Formatting is unstable on a second pass")
        # BibTeX crossref parents must come after their children.
        seen = set()
        for key, entry in parsed.items():
            if _values(entry).get("crossref") in seen:
                raise ValueError(f"{key}: sorted order would put a crossref parent first")
            seen.add(key)
    return result


def _index_candidates(entries: list[Entry]) -> dict[str, list[list[str]]]:
    """Scan one bundled venue at a time instead of retaining the entire database."""
    wanted = {title for entry in entries for title in _title_keys(entry)}
    root = Path(rebiber.__file__).parent
    hits = {title: [] for title in wanted}
    if wanted:
        for line in (root / "bib_list.txt").read_text(encoding="utf-8").splitlines():
            name = line.strip()
            if not name or name.startswith(("#", "%", "//")):
                continue
            with (root / name).open(encoding="utf-8") as file:
                venue = json.load(file)
            for title in wanted.intersection(venue):
                hits[title].append(venue[title])
    return hits


def _title_keys(entry: Entry) -> list[str]:
    title = _values(entry)["title"]
    return list(dict.fromkeys(rebiber.normalize_title(title, keep_digits=d) for d in (True, False)))


def _preprint(entry: Entry) -> bool:
    fields = _values(entry)
    return bool(
        fields.get("title")
        and fields.get("author")
        and not rebiber.looks_published(fields)
        and len(rebiber.extract_arxiv_ids(fields)) == 1
        and fields.get("archiveprefix", "arxiv").lower() == "arxiv"
    )


def _publication(old: Entry, lines: list[str]) -> str | None:
    """Import published details while keeping the local key and preprint identifier."""
    fields = _values(old)
    arxiv_id = next(iter(rebiber.extract_arxiv_ids(fields)))
    candidate = _parse("".join(rebiber.replace_citation_key(lines, old.key)))
    _check_keys({old.key: old}, candidate)
    new = candidate[old.key]
    published = _values(new)
    if not rebiber.looks_published(published) or not published.get("year"):
        return None
    if rebiber.extract_arxiv_ids(published) - {arxiv_id}:
        print(f"{old.key}: conflicting arXiv identifiers, skipped")
        return None
    if "doi" in fields and fields["doi"].lower() != published.get("doi", "").lower():
        print(f"{old.key}: existing DOI would change or disappear, review separately")
        return None
    # Remove hard wraps introduced by the provider in long author and venue fields.
    for field in new.fields:
        if field.key in {"author", "booktitle", "journal", "title"}:
            field.value = " ".join(part.strip() for part in field.value.splitlines())
    new["eprint"] = fields.get("eprint", arxiv_id)
    new["archiveprefix"] = "arXiv"
    # Filter source-only fields before restoring the user's local annotations.
    remove, unknown = _policy(new)
    local = _policy(old)[1] | {"primaryclass", "note", "pmid", "pmcid", "crossref", "howpublished"}
    if not published.get("url"):
        local.add("url")
    for field in old.fields:
        if field.key in local:
            new.set_field(field)
            unknown.discard(field.key)
    rendered = bibtexparser.write_string(bibtexparser.Library([new]))
    result = _render(_parse(rendered), remove | unknown).rstrip()
    final = _parse(result)
    _check_keys({old.key: old}, final)
    if _values(final[old.key]) != {
        k: v for k, v in _values(new).items() if k not in remove | unknown
    }:
        raise ValueError(f"{old.key}: publication fields changed during rendering")
    print(
        f"{old.key}: arXiv {arxiv_id} -> {rebiber.entry_venue(_values(new))} ({published['year']})"
    )
    year = fields.get("year", "")
    if year and year in old.key and year != published["year"]:
        print(
            f"{old.key}: key kept. Optional separate rename to "
            f"{old.key.replace(year, published['year'], 1)} after checking all TeX citations."
        )
    return result


def _update(text: str, records: Records, keys: list[str]) -> str:
    missing = set(keys) - records.keys()
    if missing:
        raise ValueError(f"Unknown citation keys: {sorted(missing)}")
    entries = [e for k, e in records.items() if (not keys or k in keys) and _preprint(e)]
    index = _index_candidates(entries)
    replacements = {}
    for entry in entries:
        candidates = []
        for title in _title_keys(entry):
            for item in index[title]:
                if item not in candidates:
                    candidates.append(item)
        hit = rebiber.select_dblp_hit(_values(entry), candidates)
        if not hit:
            print(f"{entry.key}: no unique matching publication in the bundled index")
        else:
            result = _publication(entry, hit)
            if result:
                replacements[entry.key] = result
    print(f"{len(entries)} eligible arXiv entries, {len(replacements)} publication proposals")
    result = _replace_entries(text, records, replacements)
    _check_keys(records, _parse(result))
    return result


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


def main(argv: list[str] | None = None) -> int:
    """Run one operation. Return 1 for check findings and 2 for unsafe input."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["check", "format", "clean", "update"])
    parser.add_argument("path", type=Path, help="UTF-8 BibTeX file")
    parser.add_argument("--apply", action="store_true", help="write the proposed changes")
    parser.add_argument(
        "--key", action="append", default=[], help="limit update to a key (repeatable)"
    )
    args = parser.parse_args(argv)
    if args.key and args.action != "update":
        parser.error("--key requires update")
    if args.apply and args.action == "check":
        parser.error("check is read-only")
    path = args.path
    try:
        if path.suffix.lower() != ".bib" or not path.is_file() or path.is_symlink():
            raise ValueError("Expected a regular .bib file, not a symlink")
        original = path.read_bytes()
        text = original.decode("utf-8")
        records = _parse(text)
        if args.action == "update":
            result = _update(text, records, args.key)
        else:
            result = _prepare(text, records, args.action)
        if result != text:
            diff = difflib.unified_diff(
                text.splitlines(keepends=True),
                result.splitlines(keepends=True),
                fromfile=str(path),
                tofile=f"{path} (proposed)",
            )
            for line in diff:
                print(line, end="" if line.endswith("\n") else "\n\\ No newline at end of file\n")
            if args.apply:
                _write(path, original, result)
        state = "unchanged" if result == text else "written" if args.apply else "preview only"
        print(f"{path}: {len(records)} entries, {state}")
        if args.action == "check" and (
            result != text or any(_policy(e)[0] for e in records.values())
        ):
            return 1
        return 0
    except (OSError, ValueError) as error:
        print(f"bib: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
