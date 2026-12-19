# Credential models

The SDK reads only the declared credentials and keeps them wrapped during validation.

## From declaration to delivery

```python
from secrets_kit import Credentials, Protected, SecretStore


class ServiceKeys(Credentials):
    API_TOKEN: Protected
    SIGNING_TOKEN: Protected


keys = SecretStore().load("service", model=ServiceKeys)
assert keys.model_dump() == {}
```

1. [Schema selection](../src/secrets_kit/models.py) checks the model before touching storage. Declare required, flat fields using exact entry names. Keep aliases, optional fields, defaults, computed fields and ordinary settings out of the credential model.
2. [The store](../src/secrets_kit/store.py) checks that the requested names exist before the first read. A missing field stops the load. These checks do not lock the store or guarantee a consistent snapshot across concurrent writes.
3. The backend returns Pydantic `SecretStr` values. The model receives the wrappers directly. If validation fails, the caller receives a fixed error message and no partial model.
4. The application calls `keys.API_TOKEN.get_secret_value()` only where its trusted integration needs plaintext. Use a separate model for each operation that needs a different set of credentials.

Use public field names of at most 251 characters. Pydantic treats names starting with an underscore as private attributes. Secrets Kit rejects models with private attributes before reading the store. For an entry such as `service/_TOKEN`, use `store.get("service/_TOKEN")`.

## Custom store

The default backend uses `~/.password-store` and ignores `PASSWORD_STORE_DIR`. To select another store, pass an absolute path to the SDK. Check that the directory and GPG recipients belong to the intended store before writing.

```python
from pathlib import Path

from secrets_kit import PassBackend, SecretStore

store = SecretStore(PassBackend(root=Path("/path/to/store")))
```

## What each control covers

| Control | Effect | Limit |
|---|---|---|
| `SecretStr` | Masks ordinary display of a wrapped value | Code with the object can unwrap it |
| `Protected` | Adds `repr=False` and `exclude=True` to omit the field from standard model representations and dumps | Application serializers and validators remain trusted |
| Strict validation and forbidden extras | Constrain coercion and reject undeclared inputs | The SDK selects which entries to read |
| Frozen model | Prevents ordinary field reassignment | Python does not guarantee memory erasure |
| Hidden validation inputs | Reduces detail in rendered Pydantic errors | Keep raw exception objects, stack locals and credentials out of telemetry |

The import path uses a separate [entry model](../src/secrets_kit/loaders.py). Its name remains visible. It omits the value from standard dumps. Imports validate the batch before writing, then save each entry independently. See [import recovery](recovery.md).

## Verification

| Check | Reproducible evidence |
|---|---|
| Two requested fields among 100 direct entries, plus unrelated nested and sibling entries | [Store tests](../tests/test_store.py) record two reads and reject enumeration |
| Missing credentials and unsupported schemas | [Store tests](../tests/test_store.py) require zero value reads |
| Representation, standard dumps, explicit field inclusion and validation errors | [Executable model check](check_credential_model.py) uses synthetic values |
| Size limits, rejected input and error context | [Import tests](../tests/test_limits.py) exercise file, pipe and value boundaries |
| Real encrypted entries under independent recipients | [Store integration check](../tests/store_roots.py) uses disposable homes |

Run `uv run --locked python docs/check_credential_model.py` to check the model with synthetic data. See the [threat model](../THREAT_MODEL.md) for process and storage boundaries.
