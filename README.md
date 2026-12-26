# manutils

Portable agent skills for editing LaTeX manuscripts locally. If you use Overleaf,
keep syncing your manuscript through its GitHub integration.

## Skills

| Skill | What it does |
| --- | --- |
| [bib](skills/bib/SKILL.md) | Checks, formats, and cleans BibTeX files per the [field policy](tools/bib/policy.toml), and suggests published versions of arXiv preprints using [ReBiber](https://github.com/yuchenlin/rebiber). |
| [build](skills/build/SKILL.md) | Checks local TeX dependencies, compiles PDFs with `latexmk` outside your manuscript directory, and cleans its build cache. |
| [texfmt](skills/texfmt/SKILL.md) | Formats LaTeX `.tex` files to one sentence per line per the [bundled settings](tools/texfmt/latexindent.yaml) with normalized whitespace using `latexindent`. |

Try asking your agent to do any of the following.

- “Format my bibliography.”
- “Show me which fields you’d remove from `refs.bib`.”
- “Check whether any of my arXiv references have been published.”
- “Format `main.tex` to one sentence per line.”
- “Can I compile this manuscript locally?”
- “Build a PDF and flag unresolved citations.”
- “Export a fresh PDF to `draft.pdf`.”

## What to expect

- **Previewed, non-destructive edits:** `bib` and `texfmt` show diffs before
  applying and never commit changes. `bib` keeps citation keys intact and
  preserves unrecognized fields; `texfmt` enforces LF line endings, 4-space
  tabs, and a final newline while verifying that only whitespace changes and
  `%` comment boundaries survive (without leaving `.bak` or log files behind).
- **Isolated local builds:** Supports `pdflatex`, `xelatex`, and `lualatex`
  (auto-detected when possible) on an incremental temporary copy that includes
  uncommitted edits, keeping build files out of your repository. Shell escape,
  custom `.latexmkrc` configs, and symlinks inside the project are unsupported.
- **Offline bibliography matching:** arXiv updates match against ReBiber’s
  bundled DBLP/ACL venue index (best for CS/ML) rather than live web lookups.
  `bib` expects standard UTF-8 BibTeX entries without `@string`, `@preamble`,
  or top-level comments.

## Install

Install Git and [uv](https://docs.astral.sh/uv/getting-started/installation/).
For `build`, you also need a local TeX installation with `latexmk`; for
`texfmt`, `latexindent` (or `latexindent.pl`) on `PATH`. Clone manutils outside
your manuscript, then run the commands for your agent.

```sh
git clone https://github.com/rhngla/manutils.git
cd manutils
```

<details>
<summary>Codex</summary>

```sh
codex plugin marketplace add "$PWD"
codex plugin add manutils@manutils-plugins
```

</details>

<details>
<summary>Claude Code</summary>

```sh
claude plugin marketplace add "$PWD"
claude plugin install manutils@manutils-plugins
```

</details>

<details>
<summary>Antigravity</summary>

```sh
agy plugin install "$PWD"
```

</details>

Start a new agent session in your manuscript directory. The bibliography skill
downloads ReBiber and its data into an isolated uv environment on first use.

## Contributing

All changes go through pull requests. See [CONTRIBUTING.md](CONTRIBUTING.md) for
the PR workflow and local checks, and [AGENTS.md](AGENTS.md) for design
principles and agent development conventions.
