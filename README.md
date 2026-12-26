# manutils

Portable agent skills for editing LaTeX manuscripts locally. If you use Overleaf,
keep syncing your manuscript through its GitHub integration.

## Skills

| Skill | What it does |
| --- | --- |
| [bib](skills/bib/SKILL.md) | Formats and cleans BibTeX files and suggests published versions of arXiv preprints using [ReBiber](https://github.com/yuchenlin/rebiber). |
| [build](skills/build/SKILL.md) | Checks local TeX dependencies and builds PDFs outside your manuscript directory. |

Try asking your agent to do any of the following.

- “Format my bibliography.”
- “Show me which fields you’d remove from `refs.bib`.”
- “Check whether any of my arXiv references have been published.”
- “Can I compile this manuscript locally?”
- “Build a PDF and flag unresolved citations.”

Bibliography edits are previewed and citation keys stay intact.

## Install

Install Git and [uv](https://docs.astral.sh/uv/getting-started/installation/).
Clone manutils outside your manuscript, then run the commands for your agent.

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
PDF builds use your local TeX installation and `latexmk`.

## Contributing

See [AGENTS.md](AGENTS.md) for development conventions.
