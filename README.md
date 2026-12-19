![Secrets Kit — Local credentials for Python and the command line. Linux, Python 3.12+, MIT.](https://raw.githubusercontent.com/Magic-Man-us/secrets-kit/main/assets/banner.svg)

[Quick start](#quick-start) · [Installation](#installation) · [Python SDK](#python-sdk) · [CLI](#cli) · [Security](https://github.com/Magic-Man-us/secrets-kit/blob/main/SECURITY.md)

**Secrets Kit** lets a Python service declare the credentials it needs with Pydantic. If a store holds 100 entries and your model declares two, Secrets Kit reads just those two. The CLI can pass individual credentials to a command without exporting them in your shell.

- Keep your existing [pass](https://www.passwordstore.org/) store and GnuPG keys.
- Omit protected fields from standard Pydantic representations and dumps.
- Preview dotenv, JSON and key-value imports before writing.

## Quick start

From a checkout on Linux, install [uv](https://docs.astral.sh/uv/), Python 3.12+, pass, GnuPG and pinentry. Run the following commands in the project directory.

```sh
uv sync --locked
uv run secret help
```

**Already using pass?** Skip initialization if your store is at `~/.password-store`. The CLI always uses that path, even in a virtual environment. If you use a custom `PASSWORD_STORE_DIR`, [select that directory in the SDK](https://github.com/Magic-Man-us/secrets-kit/blob/main/docs/credential-models.md#custom-store).

For a new store, run `uv run secret init` in a private terminal. Choose a strong passphrase and [back up your key](https://github.com/Magic-Man-us/secrets-kit/blob/main/docs/recovery.md) before adding credentials.

Choose an unused name for the demo. If prompted to replace an entry, cancel and choose another name. Enter a disposable value at the hidden prompt. The final command checks that the child received the value without printing it.

```sh
uv run secret set demo/API_TOKEN
uv run secret find demo
uv run secret run API_TOKEN=demo/API_TOKEN -- sh -c 'test -n "$API_TOKEN" && echo "Token available"'
```

If you created this entry, remove it with `uv run secret delete demo/API_TOKEN` when you finish the examples. Deleting a local entry leaves the provider credential active.

## Installation

| Goal | Command |
|---|---|
| Use the CLI from this checkout | `uv run secret help` |
| Install the CLI for your account from this checkout | `uv tool install .` |
| Add the SDK to another Python project | From that project, run `uv add /path/to/secrets-kit` with the actual checkout path |

Use `uv run secret --version` to check the checkout. After installing for your account, run `command -v secret` and `secret --version` outside the project environment to verify which executable your shell uses. If another tool already owns that name, keep using `uv run secret` from the checkout. Install the SDK separately in each application that imports it.

## Python SDK

With the demo entry in place, run this example in a Python environment containing Secrets Kit.

```python
from secrets_kit import Credentials, Protected, SecretStore


class ServiceKeys(Credentials):
    API_TOKEN: Protected


store = SecretStore()
keys = store.load("demo", model=ServiceKeys)
assert keys.model_dump() == {}
```

Each required field maps to an exact name under the prefix. For one entry, `store.get("demo/API_TOKEN")` returns a Pydantic `SecretStr`. Call `get_secret_value()` only where a trusted integration needs plaintext. See [credential models](https://github.com/Magic-Man-us/secrets-kit/blob/main/docs/credential-models.md) for validation and serialization rules.

## Pydantic integrations

Use `uv sync --locked --extra settings` for Pydantic Settings or `uv sync --locked --extra ai` for both Settings and Pydantic AI with the OpenAI provider. The base CLI needs neither extra.

[Integration examples](https://github.com/Magic-Man-us/secrets-kit/blob/main/docs/integrations.md) show how to combine public settings with protected fields, construct a provider and test an agent offline.

## CLI

The example assumes your `.env` contains `API_TOKEN`. Use the installed command below or prefix each command with `uv run` from the checkout.

```sh
secret import .env --prefix service --dry-run
secret import .env --prefix service
secret find service
secret run API_TOKEN=service/API_TOKEN -- my-app
```

Replace `my-app` with a trusted executable. The CLI finds it on your search path. By default, the child receives `PATH=/usr/bin:/bin` and the explicit bindings. Use `--inherit-env` only if the program also needs your current environment.

Imports accept UTF-8 dotenv files, flat JSON objects with string values and literal `KEY=value` lines. Existing entries are skipped unless you specify `--overwrite`. The input file remains unchanged. Use one writer at a time and consult [recovery instructions](https://github.com/Magic-Man-us/secrets-kit/blob/main/docs/recovery.md) if a batch stops partway through.

Run `secret docs` for the manual (requires `man`) or `secret import --help` for format options.

## Security and support

Entry names are visible. Keep values out of names, commands and logs. Programs under the same account may have the same access to the store. A child and its descendants can retain credentials. Read the [threat model](https://github.com/Magic-Man-us/secrets-kit/blob/main/THREAT_MODEL.md) before using Secrets Kit in automation.

[Report a security concern](https://github.com/Magic-Man-us/secrets-kit/blob/main/SECURITY.md) · [Contribute](https://github.com/Magic-Man-us/secrets-kit/blob/main/CONTRIBUTING.md) · [MIT license](https://github.com/Magic-Man-us/secrets-kit/blob/main/LICENSE)
