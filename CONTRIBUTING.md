# Contributing to Secrets Kit

For security concerns, follow the [private reporting instructions](SECURITY.md).

For other changes, start with a small, reproducible example using invented values. Describe the behavior you expected and what happened. Keep real credentials, store names, terminal transcripts and key backups out of issues, commits and test fixtures.

## Set up a checkout

Use Linux with Python 3.12, uv, pass, GnuPG and pinentry. Run these commands from the repository root.

```sh
uv sync --locked --python 3.12
uv run --locked secret help
```

The CLI uses the account’s normal password store even inside a virtual environment. Use a disposable account for manual tests that change credentials. The [integration suite](tests/integration.py) creates its own temporary home and keyring.

## Check your change

Add a test for the behavior you changed. For changes involving credentials, check which entries are read and what appears in output and errors. Review the [credential model rules](docs/credential-models.md) and [threat model](THREAT_MODEL.md) when changing those boundaries.

```sh
uv run --locked ruff check
uv run --locked ruff format --check
uv run --locked pytest -W error
uv run --locked --all-extras pytest -W error
uv run --locked python docs/check_credential_model.py
```

The test workflow also checks minimum dependency versions, builds the distributions and runs integration tests against an installed wheel. If a file should ship in an archive, update the exact file list in [the archive check](tests/artifacts.py) and inspect the resulting package.

In your pull request, explain the user-visible change, list the checks you ran and mention any checks you skipped. Update the manual and examples when command behavior changes.
