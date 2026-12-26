# manutils

Review changes to a LaTeX manuscript's bibliography before they land in Git.
The `bib` skill works on a local checkout in Codex, Claude Code and Google
Antigravity. Keep using Overleaf's GitHub integration to sync the manuscript.

> Try “Use bib to preview formatting and cleanup of refs.bib separately.”
> For preprints, try “Show published candidates for the arXiv papers in refs.bib.”

## Install

Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and Git.
Clone this repository **outside** your manuscript. From the clone, run the
commands for your agent. Start a new agent session in the manuscript afterwards.

```sh
git clone https://github.com/rhngla/manutils.git
cd manutils
```

**Codex**

```sh
codex plugin marketplace add "$PWD"
codex plugin add manutils@manutils-plugins
```

**Claude Code**

```sh
claude plugin marketplace add "$PWD"
claude plugin install manutils@manutils-plugins
```

**Antigravity**

```sh
agy plugin install "$PWD"
```

On first use, uv downloads the locked dependencies and, if needed, a compatible
Python (3.10+). Allow space for several hundred MB of ReBiber data. The script
runs in uv's cache. Bibliography processing is local, including publication
matching. It needs no Overleaf credentials or manuscript-specific Python setup.

## Review a diff

The same [tool](tools/bib/bib.py) works without an agent. From this clone,
try a read-only preview with the synthetic sample.

```sh
uv run --locked --script tools/bib/bib.py format tests/bib/fixtures/sample.bib
```

Replace the example path with the path to your own UTF-8 bibliography. Each
operation takes one file. Review the diff before repeating a command with
`--apply`. The tool writes only the selected .bib file. It never edits TeX,
renames keys, commits changes or syncs with Overleaf.

| Operation | What to expect |
| --- | --- |
| `check` | Report formatting drift, removable fields and unknown fields. Always read-only. |
| `format` | Sort entries by key and fields by name. Check that field values survive and a second pass is identical. |
| `clean` | Remove fields such as `month`, `abstract`, DBLP bookkeeping and conference editors. Reformat only affected entries. Unknown local fields survive. |
| `update` | Suggest published records for identifiable arXiv preprints. Repeat `--key KEY` to select entries. Keep the citation key and arXiv ID. |

For example, to apply one reviewed publication change from the clone, substitute
your file path and key in both commands.

```sh
uv run --locked --script tools/bib/bib.py update /path/to/refs.bib --key smith2020
uv run --locked --script tools/bib/bib.py update /path/to/refs.bib --key smith2020 --apply
```

Exit status 0 means success, 1 means `check` found formatting or cleanup work,
and 2 means a usage, input or safety error. Unknown fields alone are advisory.

### Scope and limits

- [Field policy](tools/bib/policy.toml) governs cleanup and imported fields.
  Use separate diffs for formatting, cleanup and publication changes.
- [ReBiber](https://github.com/yuchenlin/rebiber) matches titles and authors
  against a pinned snapshot of DBLP and ACL Anthology records. Coverage is
  incomplete. Check the venue, authors, year and links before accepting a
  match. The tool skips ambiguous candidates and conflicting DOIs. It does
  not verify the paper's claims or look up bioRxiv publications.
- Use ordinary BibTeX entries. The tool refuses duplicate keys, standalone
  comments, string definitions and preambles it cannot safely rewrite. Sorting
  stops if it would put a cross-reference parent before its child.
- Keep local key renames separate. If a year changes, review the suggested key
  against the entire bibliography and update every affected citation together.

## Contributing

During initial development, maintainers can commit directly to `main`.
Keep one objective per commit, include relevant tests, and review the staged
diff. Use subjects such as `feat(bib): add publication previews`. External
contributors can open a pull request now. Once the basic workflows stabilize,
we plan to move all changes to pull requests.

Read [AGENTS.md](AGENTS.md) for the development conventions. The [skill](skills/bib/SKILL.md)
guides the agent, the Python script performs the transformations, and
[ruff.toml](ruff.toml) defines repository-wide linting and docstring rules.
Use synthetic fixtures and run these checks from the repository root.

```sh
uvx ruff format --check .
uvx ruff check .
uv run --no-project --with pytest --with-requirements tools/bib/bib.py python -m pytest -q
uv lock --check --script tools/bib/bib.py
```

After changing tool dependencies, regenerate the lock with
`uv lock --script tools/bib/bib.py`. For packaging changes, validate the
Claude manifests and run `agy plugin validate .`. Antigravity ignores
the contributor-only AGENTS.md file by design.
