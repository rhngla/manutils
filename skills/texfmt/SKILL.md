---
name: texfmt
description: Check or format local LaTeX .tex files to one sentence per line with normalized whitespace using latexindent. Use for .tex sentence wrapping, trailing-whitespace cleanup, and consistent line endings in LaTeX manuscripts.
---

# Format LaTeX source files

Identify the requested UTF-8 `.tex` file(s). If none are named, inspect the
main TeX file and its local `\input`/`\include` targets and confirm which files
to format. Respect manuscript instructions and preserve uncommitted edits.

Resolve `../../tools/texfmt/texfmt.py` **relative to the directory containing
this SKILL.md**. Use its absolute path and each target file's absolute path. Do
not assume the current directory contains the plugin. Require `uv` and a local
`latexindent` (or `latexindent.pl`) installation on `PATH`. Never install
packages into a manuscript environment or copy the plugin into a manuscript.

Run the relevant command with paths substituted and quoted.

```sh
uv run --locked --script "$TOOL" check "$TEX"
uv run --locked --script "$TOOL" format "$TEX"
```

- `check` reports formatting or whitespace drift without modifying files. Exit 1
  means findings. Exit 2 means stop and explain the error (including a missing
  `latexindent` installation or a failed safety check). Never bypass a failed
  safety check.
- `format` enforces one sentence per line with the bundled `latexindent.yaml`
  rules (no indentation, no table/math delimiter alignment, abbreviation and
  comment guards), converts CRLF to LF, expands tabs to 4 spaces, strips
  trailing whitespace, and ensures a single trailing newline.
- Pass multiple explicit `.tex` paths to process several files in one run. Only
  add `--config "/absolute/custom.yaml"` when the user explicitly requests a
  custom `latexindent` config.

Show the preview diff and summarize proposed changes. Both commands default to
read-only. For approved edits, repeat the reviewed command with `--apply`. If a
file changed in the meantime, preview it again first. Check the resulting diff
and run `check`. Never rewrite prose meaning, modify `.bib` files, install git
hooks, commit, push, or sync as part of this workflow.
