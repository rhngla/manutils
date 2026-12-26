# Developing manutils

manutils helps authors review, format and build LaTeX manuscripts while
maintaining consistent conventions. Authors decide which changes to apply.

Before adding a feature, explain an example request, the proposed changes,
dependencies and how to verify the result. Agree on the design before coding.

## Design principles

- **User-initiated** — Run operations only when requested.
- **Reviewable** — Make proposed changes easy to inspect and understand.
- **Deterministic** — Identical inputs and configuration should produce
  identical results.
- **Minimal changes** — Avoid touching unrelated content.
- **Convention-driven** — Help users establish and maintain consistent
  conventions.
- **Stateless** — Avoid maintaining additional project state wherever possible.
- **Portable** — Keep implementations independent of the agent and manuscript
  environment.
- **Composable** — Each operation should have a clear, independent purpose.
- **Conservative** — Flag ambiguous situations for human judgment.

## Portability

- Share one implementation per skill. Use standard `SKILL.md` files and keep
  host-specific configuration in manifests. Avoid host APIs, hooks and variables.
- Resolve bundled resources relative to the skill and pass manuscript paths
  explicitly. Keep private manuscripts and credentials out of the repository.
- Declare Python dependencies inline with PEP 723. Run tools in isolated uv
  environments and commit each script’s lockfile.
- Prefer standard local TeX tools resolved from `PATH` (such as `latexmk` and
  `latexindent`) over hardcoded environment paths, and report clear guidance
  when a required tool is missing.

## Checks

- Enable the repository pre-commit hook once per clone with
  `git config core.hooksPath .githooks` to run ruff, lockfile and manifest
  checks automatically on commit.
- For Python changes, follow [ruff.toml](ruff.toml). Run `uvx ruff format --check .`,
  `uvx ruff check .` and relevant pytest tests using synthetic fixtures (for
  scripts with PEP 723 dependencies, e.g.
  `uv run --no-project --with pytest --with-requirements tools/bib/bib.py python -m pytest -q`).
- For dependency changes, regenerate lockfiles with `uv lock --script <script>`
  and verify with `uv lock --check --script <script>`.
- For packaging changes, check skill structure and keep manifest metadata in
  sync across `plugin.json`, `.claude-plugin/plugin.json` and
  `.claude-plugin/marketplace.json`. Reserve installation tests for major
  packaging changes or releases and cross-agent tests for investigating
  compatibility issues.

## Contributions

All changes go through pull requests targeting `main`—see
[CONTRIBUTING.md](CONTRIBUTING.md) and the
[PR template](.github/PULL_REQUEST_TEMPLATE.md). Use small conventional commits
with one objective each, include relevant tests, and review the diff before
opening a PR. Never include private manuscripts, credentials, local file paths,
or machine-specific details in commits, docs, or PR descriptions.
