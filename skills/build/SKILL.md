---
name: build
description: Check local TeX dependencies, compile a LaTeX manuscript to PDF with latexmk, diagnose build errors, or clean the manuscript's manutils build cache. Use for local previews of Overleaf projects.
---

# Build a local manuscript

Respect project instructions and use trusted manuscripts only. Identify the main
TeX file. A directory selects `main.tex` or, in its absence, the sole top-level
TeX file with a document class. Specify the file explicitly if needed. Its parent
is the project root. Ask if the intended document is ambiguous.

Resolve `../../tools/tex/tex.py` relative to the directory containing this
SKILL.md. Use absolute paths for the tool and target. Run the requested
operation with uv from outside the manuscript.

```sh
uv run --locked --script "$TOOL" doctor "$TARGET"
uv run --locked --script "$TOOL" pdf "$TARGET"
uv run --locked --script "$TOOL" clean "$TARGET"
```

- `doctor` checks PATH, bibliography tools and literal TeX dependencies. Exit 1
  indicates findings. Conditional packages and macros can make these estimates
  incomplete. Recommend missing tools or packages without installing them.
  Verify which package supplies a missing file before naming it.
- `pdf` builds incrementally with the local TeX installation. Use `--rebuild`
  for a fresh build. Only add `--output "/absolute/new.pdf"` for a requested
  export. The destination must be new and its parent must exist.
- Both commands accept `--engine pdflatex|xelatex|lualatex`. Match the project's
  compiler when known. Otherwise the tool honors a TeX program directive,
  infers XeLaTeX for fontspec or unicode-math, and defaults to pdfLaTeX.
- `clean` removes all cached builds for that root, including PDFs and logs.
  Run only when requested. Exports and TeX's own caches survive cleanup.

Builds use a temporary copy of the project tree, including uncommitted edits.
Keep inputs under the root. Symlinks and special files are unsupported.
Shell escape and automatic latexmk configuration are disabled. Explain any
incompatibility instead of changing the manuscript or bypassing these settings.

On success link to the reported PDF and summarize warnings, especially missing
citations and references. On failure report the first actionable error and log
path if available. Never present an earlier PDF as a successful build. Only write to
the source tree for an explicit PDF export. Never commit, push or sync.
