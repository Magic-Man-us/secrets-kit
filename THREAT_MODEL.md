# Secrets Kit threat model

## Scope and trust

Secrets Kit serves one trusted Linux account. It limits how many credentials a trusted program receives. A prefix groups entries by name. Processes running as the same user may be able to read the same store independently.

Trust the host, Python runtime, pass, GnuPG, configured recipients, application code and selected command. Secrets Kit provides no network service, tenant isolation or per-user audit trail.

## Data flow

```mermaid
flowchart LR
    U((Operator)) -->|Hidden prompt| C[CLI]
    F[(File or pipe)] -->|Plaintext input| S
    subgraph account[Trusted Linux account]
        C <-->|Commands and results| S[SecretStore]
        A[Python application] <-->|Names and wrapped values| S
        S <-->|Local process pipes| P[pass and GnuPG]
        P <-->|GnuPG IPC| K[(Keyring and unlock cache)]
        P <-->|File access| D[(Encrypted entries and visible names)]
    end
    C -->|Explicit bindings| R[Trusted child and descendants]
    C -->|Names or confirmed reveal| O[(Terminal history)]
    D -->|Operator backup| B[(Encrypted backup)]
    subgraph build[Separate test environment]
        T[Source and dependencies] -->|Build and test| W[(Archives and logs)]
    end
    style account stroke-dasharray: 5 5
    style build stroke-dasharray: 5 5
```

Plaintext exists in input sources, process memory, local pipes and the selected delivery channel. The operator manages backups of encrypted entries and recovery keys separately. Build tests use disposable stores.

## Expected exposure

| Operation | Stored entries decrypted | Destination |
|---|---:|---|
| List or find | 0 | Names on the terminal |
| Import preview | 0 | Names and planned actions. The source still contains plaintext. |
| Confirmed reveal | 1 | Terminal and possible scrollback |
| Typed load | One per declared field | Trusted model and application |
| Command execution | One per distinct bound entry | Selected environment variables, available to descendants |

## Risk register

Each row links a risk to its control and the responsibilities that remain.

| ID | Exposure | Control and evidence | Remaining responsibility |
|---|---|---|---|
| T01 | A child receives unrelated values | Explicit bindings and a minimal default environment. [Command tests](tests/integration.py) | Operator trusts the executable and descendants. Review each use of `--inherit-env`. |
| T02 | A model receives unrelated entries | Select required fields before reading. [Credential models](docs/credential-models.md) | Application owners control validators and serializers. |
| T03 | Terminal history retains a revealed value | [Confirmation before reveal](tests/test_cli.py) | Operator avoids shared and recorded terminals. |
| T04 | Invalid or large input consumes resources or appears in errors | Bound imports and validate before writes. [Limit tests](tests/test_limits.py) | Operator protects plaintext files. The pass read limit is checked after decryption. |
| T05 | Interruptions leave mixed versions | Report completed, uncertain and pending writes. [Retry test](tests/test_store.py) | Use one writer. Abrupt termination may prevent a report. |
| T06 | Lost storage or recovery keys prevent access | [Restoration test](tests/integration.py) checks a temporary store with and without its keyring. | Operator keeps separate protected backups and rehearses restoration. |
| T07 | Build inputs or package contents change | [Archive checks](tests/artifacts.py) compare exact file lists. CI requests read-only repository access. | Check dependency sources and archive contents before distribution. |
| T08 | Callers assume separate identities within one account | [Usage guidance](README.md) and [CLI help](src/secrets_kit/cli.py) explain the trust boundary. | Deployment owner separates users or services requiring independent authority. |
| T09 | A write goes to the wrong store or recipient | [Recipient tests](tests/store_roots.py) check distinct roots and keyrings. | Store owner reviews recipient files and key configuration. |
| T10 | Names or status output reveal metadata | [CLI tests](tests/test_cli.py) check counts and optional names on interrupted writes. | Operator keeps sensitive data out of names and controls log retention. |

## Optional integrations

Pydantic Settings reads ordinary configuration from its configured sources. The nested credential model comes from the store. Keep settings sources and validators trusted. Rebuild settings and clients after rotation.

The optional Pydantic AI adapter supplies the key to the OpenAI provider. Constructing the model does not send a request. Running a live agent sends the prompt and selected context to the provider. Keep keys out of instructions, tool results, logs and telemetry. The [offline test](tests/test_ai.py) checks the test transcript with a synthetic value.

## Limits

These controls assume a trusted account and host. Python cannot guarantee immediate memory erasure. Credential recipients control their own logging and retention. GnuPG may cache unlock material independently of Secrets Kit.

See [OWASP guidance on secrets management](https://cheatsheetseries.owasp.org/cheatsheets/Secrets_Management_Cheat_Sheet.html) for deployment considerations.
