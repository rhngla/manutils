# Developing manutils

Before adding a feature, explain an example request, the proposed changes,
dependencies and how to verify the result. Agree on the design before coding.

## Portability

- Share one implementation per skill. Use standard `SKILL.md` files and keep
  host-specific configuration in manifests. Avoid host APIs, hooks and variables.
- Resolve bundled resources relative to the skill and pass manuscript paths
  explicitly. Keep private manuscripts and credentials out of the repository.
- Declare Python dependencies inline with PEP 723. Run tools in isolated uv
  environments and commit each script’s lockfile.

## Checks

- For Python changes, follow [ruff.toml](ruff.toml). Run `uvx ruff format --check .`,
  `uvx ruff check .` and relevant pytest tests using synthetic fixtures.
- For dependency changes, run `uv lock --check --script <script>`.
- For packaging changes, check skill structure and manifest metadata. Reserve
  installation tests for major packaging changes or releases and cross-agent
  tests for investigating compatibility issues.

## Contributions

Use small conventional commits with one objective each. Include relevant tests
and review the staged diff. Maintainers can commit directly to `main` during
initial development. Use pull requests for all changes once the basics stabilize.
