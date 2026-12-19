"""Check the exact distribution contents against the reviewed file list."""

import re
import tarfile
from email.parser import BytesParser
from pathlib import Path
from zipfile import ZipFile

repository = "https://github.com/Magic-Man-us/secrets-kit"
banner_root = "https://raw.githubusercontent.com/Magic-Man-us/secrets-kit/main/"
package = {
    f"secrets_kit/{filename}"
    for filename in (
        "__init__.py",
        "ai.py",
        "settings.py",
        "backend.py",
        "cli.py",
        "loaders.py",
        "models.py",
        "store.py",
        "py.typed",
        "secret.1",
    )
}
dist = Path("dist")
(wheel,) = dist.glob("secrets_kit-*.whl")
with ZipFile(wheel) as archive:
    metadata = wheel.name.split("-py")[0] + ".dist-info"
    expected = package | {
        f"{metadata}/{name}"
        for name in (
            "METADATA",
            "RECORD",
            "WHEEL",
            "entry_points.txt",
            "licenses/LICENSE",
        )
    }
    assert set(archive.namelist()) == expected, set(archive.namelist()) ^ expected
    assert archive.read(f"{metadata}/licenses/LICENSE") == Path("LICENSE").read_bytes()
    headers = BytesParser().parsebytes(archive.read(f"{metadata}/METADATA"))
    assert headers["License-Expression"] == "MIT"
    assert set(headers.get_all("Provides-Extra", [])) == {"ai", "settings"}
    assert headers["Requires-Python"] == ">=3.12"
    assert f"Repository, {repository}" in headers.get_all("Project-URL", [])
    assert headers["Description-Content-Type"] == "text/markdown"
    assert headers.get_payload(decode=True) == Path("README.md").read_bytes()
    for filename in package:
        assert archive.read(filename) == (Path("src") / filename).read_bytes(), filename
(source,) = dist.glob("secrets_kit-*.tar.gz")
with tarfile.open(source) as archive:
    names = {entry.name.partition("/")[2] for entry in archive if entry.isfile()}
    expected = {f"src/{path}" for path in package} | {
        ".gitignore",
        "README.md",
        "pyproject.toml",
        "PKG-INFO",
        "uv.lock",
        "THREAT_MODEL.md",
        "assets/banner.svg",
        "docs/recovery.md",
        "CONTRIBUTING.md",
        "SECURITY.md",
        "LICENSE",
        "docs/credential-models.md",
        "docs/check_credential_model.py",
        "tests/artifacts.py",
        "tests/store_roots.py",
        "tests/integration.py",
        "tests/test_cli.py",
        "tests/test_limits.py",
        "tests/test_store.py",
        "tests/test_ai.py",
        "tests/test_settings.py",
        "docs/integrations.md",
    }
    assert names == expected, names ^ expected
    for member in archive.getmembers():
        if not member.isfile():
            continue
        path = Path(member.name.partition("/")[2])
        if path.name == "PKG-INFO":
            continue
        assert archive.extractfile(member).read() == path.read_bytes(), path
        if path.suffix == ".md":
            for link in re.findall(r"\]\(([^)]+)\)", path.read_text()):
                if path.name == "README.md":
                    assert link.startswith(("https://", "#")), link
                    link = link.removeprefix(f"{repository}/blob/main/").removeprefix(
                        banner_root
                    )
                if link.startswith("https://"):
                    continue
                filename, _, anchor = link.partition("#")
                dest = (
                    (path.parent / filename).resolve() if filename else path.resolve()
                )
                assert str(dest.relative_to(Path.cwd())) in names, (path, link)
                if anchor:
                    assert (
                        f"## {anchor.replace('-', ' ')}" in dest.read_text().lower()
                    ), (path, link)

print("Verified distribution contents, metadata, and documentation links.")
