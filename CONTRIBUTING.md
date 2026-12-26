# Contributing to manutils

Thank you for contributing to manutils. See [AGENTS.md](AGENTS.md) for the
project’s design principles and portability requirements.

## Before coding

For new features, skills, or behavior changes, open an issue or agree on the
design before writing code. Include an example request, the proposed changes,
any dependencies, and how to verify the result.

## Pull requests

- Work on a short-lived branch off `main` and open a pull request for all
  changes; do not push directly to `main`.
- Keep each PR focused on a single objective with small, reviewable diffs.
- Use Conventional Commit prefixes (`feat:`, `fix:`, `docs:`, `chore:`,
  `test:`) for commit messages and PR titles.
- Fill out the [PR template](.github/PULL_REQUEST_TEMPLATE.md) with a focused
  reason, an implementation outline, and how the change was tested.

## Local checks

Enable the repository pre-commit hook once per clone to run `ruff`, lockfile,
and manifest checks automatically on staged changes:

```sh
git config core.hooksPath .githooks
```

Run the checks relevant to your change before opening a PR:

- **Formatting and linting** (per [ruff.toml](ruff.toml)):
  `uvx ruff format --check .` and `uvx ruff check .`
- **Tests** (using synthetic fixtures):
  `uv run --no-project --with pytest --with-requirements tools/bib/bib.py python -m pytest -q`
- **Dependencies**: regenerate lockfiles with `uv lock --script <script>` and
  verify with `uv lock --check --script <script>`.
- **Packaging**: validate skill structure and keep metadata in sync across
  `plugin.json`, `.claude-plugin/plugin.json`, and
  `.claude-plugin/marketplace.json`. Reserve installation tests for major
  packaging changes or releases and cross-agent tests for compatibility issues.

## Privacy and portability hygiene

- Never include private manuscripts, credentials, local absolute paths (such as
  home directories or local TeX paths), or machine-specific details in commits,
  tests, docs, or PR descriptions.
- Use repo-relative paths and synthetic fixtures.
