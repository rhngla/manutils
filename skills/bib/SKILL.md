---
name: bib
description: Check, format, or clean a local BibTeX bibliography, or preview published versions of arXiv references with ReBiber. Use for .bib cleanup, sorting, and publication updates in LaTeX manuscripts.
---

# Review a bibliography

Identify the requested UTF-8 .bib file. If none is named, inspect the main TeX
file for its bibliography declaration. Ask when multiple targets are plausible.
Respect manuscript instructions and preserve uncommitted edits.

Resolve `../../tools/bib/bib.py` **relative to the directory containing this
SKILL.md**. Use its absolute path and the manuscript's absolute bibliography
path. Do not assume the current directory contains the plugin. Require uv
and Git. The first run downloads dependencies into uv's cache. Never install
packages into a manuscript environment or copy the plugin into a manuscript.

Run the relevant command with the two paths substituted and quoted.

```sh
uv run --locked --script "$TOOL" check "$BIB"
uv run --locked --script "$TOOL" format "$BIB"
uv run --locked --script "$TOOL" clean "$BIB"
uv run --locked --script "$TOOL" update "$BIB"
```

- `check` reports formatting drift and removable fields. Exit 1 means findings.
  Exit 2 means stop and explain the error. Never bypass a failed safety check.
- `format` sorts entries and fields and preserves metadata.
- `clean` removes policy-listed fields including month, abstract and DBLP
  bookkeeping. Report unrecognized fields. If both cleanup and formatting
  are requested, handle them in separate steps and regenerate each preview.
- `update` runs only on explicit request. It uses the bundled publication
  index. Describe the candidate venue, year and link for each match.
  These matches are suggestions. Never infer missing metadata or treat an
  unmatched entry as fabricated. Use repeated `--key KEY` for a subset.

Show the preview diff and summarize proposed changes. All commands default
to read-only. For approved edits, repeat the reviewed command with `--apply`
and the approved keys. If the file has changed, preview it again first.
Check the resulting diff and run `check`. Distinguish outstanding cleanup
from formatting errors. Report suggested key changes separately. Never rename,
delete or merge citation keys, rewrite TeX, commit, push, or sync as part of
this workflow.
