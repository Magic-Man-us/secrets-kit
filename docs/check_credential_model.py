"""Check application model conventions using synthetic values only."""

import pydantic
from pydantic import SecretStr, ValidationError

from secrets_kit import Credentials, Protected


class ServiceKeys(Credentials):
    API_TOKEN: Protected
    SIGNING_TOKEN: Protected


def main() -> None:
    marker = "synthetic-only"
    fields = ServiceKeys.model_fields
    assert set(fields) == {"API_TOKEN", "SIGNING_TOKEN"}
    for field in fields.values():
        assert field.annotation is SecretStr
        assert field.is_required() and field.exclude and not field.repr
        assert field.validation_alias is None
    supplied = {name: SecretStr(marker) for name in fields}
    validated = ServiceKeys.model_validate(supplied)
    assert validated.API_TOKEN.get_secret_value() == marker
    assert marker not in repr(validated)
    assert validated.model_dump() == {}
    assert validated.model_dump(mode="json") == {}
    assert validated.model_dump_json() == "{}"
    assert validated.model_dump(include={"API_TOKEN"}) == {}
    for invalid in ({}, {**supplied, "EXTRA": marker}, {**supplied, "API_TOKEN": 7}):
        try:
            ServiceKeys.model_validate(invalid)
        except ValidationError as error:
            assert marker not in str(error)
        else:
            raise AssertionError("Invalid model accepted")
    print(f"Pydantic {pydantic.__version__} application model checks passed")


if __name__ == "__main__":
    main()
