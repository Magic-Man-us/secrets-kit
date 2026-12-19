import sys

import pytest

from secrets_kit import PartialImportError, SecretStore, cli
from secrets_kit.backend import PassBackend


@pytest.mark.parametrize("show_names", [True, False])
def test_partial_report(show_names, monkeypatch, capsys, tmp_path):
    monkeypatch.setenv("HOME", str(tmp_path))

    def interrupted(*args, **kwargs):
        raise PartialImportError(("project/A",), "project/B", ("project/C",))

    monkeypatch.setattr(SecretStore, "import_file", interrupted)
    args = ["import", "demo.env"]
    if show_names:
        args.append("--show-names")
    with pytest.raises(SystemExit):
        cli._dispatch(args)
    error = capsys.readouterr().err
    assert "Completed 1, uncertain 1, pending 1" in error
    for name in ("project/A", "project/B", "project/C"):
        assert (name in error) == show_names


def test_cancel_reveal_no_reads(monkeypatch, tmp_path):
    monkeypatch.setenv("HOME", str(tmp_path))
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        monkeypatch.setattr(stream, "isatty", lambda: True)
    monkeypatch.setattr(SecretStore, "exists", lambda *_: True)
    monkeypatch.setattr(SecretStore, "get", lambda *_: pytest.fail("unexpected read"))
    monkeypatch.setattr("builtins.input", lambda _: "no")
    with pytest.raises(SystemExit):
        cli._dispatch(["get", "demo/TOKEN"])


def test_backend_env(tmp_path, monkeypatch):
    import subprocess

    monkeypatch.setenv("UNRELATED_MARKER", "test")

    def record(args, **kwargs):
        assert "UNRELATED_MARKER" not in kwargs["env"]
        assert kwargs["env"]["PASSWORD_STORE_DIR"] == str(tmp_path)
        return subprocess.CompletedProcess(args, 0, b"")

    monkeypatch.setattr(subprocess, "run", record)
    (tmp_path / "entry.gpg").touch()
    PassBackend(tmp_path).delete("entry")


def test_first_run(monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("HOME", str(tmp_path))
    source = tmp_path / "example.kv"
    source.write_text("TOKEN=example")
    store = SecretStore()
    assert store.import_file(source, dry_run=True) == {"TOKEN": "create"}
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        monkeypatch.setattr(stream, "isatty", lambda: True)
    monkeypatch.setattr("getpass.getpass", lambda _: pytest.fail("unexpected prompt"))
    expected = "Run secret init first."
    for args in [["set", "TOKEN"], ["import", str(source)]]:
        monkeypatch.setattr(sys, "argv", ["secret", *args])
        with pytest.raises(SystemExit) as error:
            cli.main()
        assert error.value.code == expected
    assert not capsys.readouterr().err
    with pytest.raises(RuntimeError) as direct:
        store.set("TOKEN", "example")
    with pytest.raises(RuntimeError) as batch:
        store.import_file(source)
    assert str(direct.value) == str(batch.value) == expected
    assert not (tmp_path / ".password-store").exists()
