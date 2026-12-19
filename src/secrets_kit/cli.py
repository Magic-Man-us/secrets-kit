"""Terminal interface for Secrets Kit."""

import argparse
import getpass
import os
import shutil
import sys
import warnings
from importlib.metadata import version
from pathlib import Path
from typing import NoReturn

from pydantic import SecretStr, ValidationError

from .backend import StoreNotInitializedError
from .loaders import ImportFormat
from .store import PartialImportError, SecretStore


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        super().error("Invalid arguments. See secret help.")


def _parser() -> argparse.ArgumentParser:
    parser = _Parser(
        prog="secret",
        description="Manage local GPG-encrypted credentials with Secrets Kit.",
        epilog=(
            "Names are visible on disk. Never put values in names or command arguments. "
            "Processes under the same account may access credentials. "
            "Only run trusted commands and children. "
            "Deleting a local entry does not revoke it at the provider."
        ),
    )
    parser.add_argument(
        "--version", action="version", version=f"Secrets Kit {version('secrets-kit')}"
    )
    commands = parser.add_subparsers(dest="action", metavar="COMMAND")
    commands.add_parser("help", help="show this summary")
    commands.add_parser("docs", help="open the manual")
    init = commands.add_parser(
        "init", help="create a GPG key or select an existing one"
    )
    init.add_argument("fingerprint", nargs="?")
    for action, help_text in (
        ("set", "save a value using a hidden prompt"),
        ("get", "confirm and reveal a value"),
        ("delete", "confirm and remove an entry"),
    ):
        commands.add_parser(action, help=help_text).add_argument("name")
    commands.add_parser("list", help="list names without decrypting values")
    commands.add_parser("find", help="search names").add_argument("text")
    bulk = commands.add_parser(
        "import", help="import dotenv, JSON or KEY=value files", allow_abbrev=False
    )
    bulk.add_argument("file", help="UTF-8 file or - for piped input")
    bulk.add_argument("--prefix", help="store under this project path")
    bulk.add_argument(
        "--format",
        choices=list(ImportFormat),
        help="infer by extension, default dotenv",
    )
    bulk.add_argument(
        "--dry-run", action="store_true", help="preview names and actions only"
    )
    bulk.add_argument(
        "--overwrite", action="store_true", help="replace existing entries"
    )
    bulk.add_argument(
        "--show-names",
        action="store_true",
        help="include entry names in a partial failure report",
    )
    run = commands.add_parser(
        "run",
        help="supply secrets to a command and its children",
        allow_abbrev=False,
        usage="secret run [--inherit-env] VAR=NAME [VAR=NAME ...] -- COMMAND [ARG ...]",
        description="Only run trusted programs. The child and its descendants can read the selected credentials.",
    )
    run.add_argument(
        "--inherit-env",
        action="store_true",
        help="inherit the parent environment instead of starting with PATH=/usr/bin:/bin",
    )
    run.add_argument("bindings", nargs="+", metavar="VAR=NAME")
    return parser


def _interactive(store: SecretStore, opts: argparse.Namespace) -> None:
    if opts.action == "set":
        store.require_initialized()
    if not all(stream.isatty() for stream in (sys.stdin, sys.stdout, sys.stderr)):
        raise ValueError("Use an interactive terminal. For programs use secret run.")
    if opts.action == "init":
        if opts.fingerprint is None:
            print("Choose a strong, nonempty passphrase in the GPG prompt.")
        print("GPG fingerprint:", store.init(opts.fingerprint))
        print("Ready. Back up your GPG private key securely before storing secrets.")
        return
    name = opts.name
    present = store.exists(name)
    if opts.action == "set":
        if present and input(f"Replace {name}? Type YES: ") != "YES":
            raise SystemExit("Cancelled.")
        with warnings.catch_warnings():
            warnings.simplefilter("error", getpass.GetPassWarning)
            value = getpass.getpass("Value: ")
            if (
                not value
                or not value.isprintable()
                or value != getpass.getpass("Repeat: ")
            ):
                raise ValueError("Expected matching, printable, nonempty values.")
        store.set(name, SecretStr(value))
        print(f"Saved {name}")
    elif not present:
        raise ValueError(f"No entry named {name}")
    elif opts.action == "get":
        if input("Reveal in terminal scrollback? Type SHOW: ") != "SHOW":
            raise SystemExit("Cancelled.")
        print(store.get(name).get_secret_value())
    elif opts.action == "delete":
        if input(f"Delete {name}? Type DELETE: ") != "DELETE":
            raise SystemExit("Cancelled.")
        store.delete(name)
        print(
            f"Deleted {name} locally. Revoke the credential separately at the provider."
        )


def _dispatch(args: list[str]) -> None:
    parser = _parser()
    split = args.index("--") if args[:1] == ["run"] and "--" in args else len(args)
    opts = parser.parse_args(args[:split])
    if opts.action in (None, "help"):
        parser.print_help()
        return
    if opts.action == "docs":
        os.execlp("man", "man", "-l", str(Path(__file__).with_name("secret.1")))
    store = SecretStore()
    if opts.action == "run":
        command = args[split + 1 :]
        if not command:
            parser.error("Provide -- and a command.")
        bindings: dict[str, str] = {}
        for item in opts.bindings:
            var, _, name = item.partition("=")
            if not name or var in bindings:
                parser.error("Expected unique VAR=NAME bindings.")
            bindings[var] = name
        executable = shutil.which(
            command[0], path=os.environ.get("PATH", "/usr/bin:/bin")
        )
        if executable is None:
            raise SystemExit("Command unavailable. Check the executable path.")
        child_env = os.environ.copy() if opts.inherit_env else {"PATH": "/usr/bin:/bin"}
        child_env.update(store.environment(bindings))
        os.execve(executable, command, child_env)
    elif opts.action == "import":
        if opts.file == "-" and sys.stdin.isatty():
            raise ValueError("Pipe input to - or supply a file.")
        try:
            actions = store.import_file(
                opts.file,
                prefix=opts.prefix,
                format=opts.format,
                dry_run=opts.dry_run,
                overwrite=opts.overwrite,
            )
        except PartialImportError as error:
            print(
                f"Partial import. Completed {len(error.completed)}, uncertain 1, pending {len(error.pending)}.",
                file=sys.stderr,
            )
            if opts.show_names:
                print("Completed", *error.completed, file=sys.stderr)
                print("Uncertain", error.uncertain, file=sys.stderr)
                print("Pending", *error.pending, file=sys.stderr)
            raise SystemExit("Verify the store before retrying.") from None
        for name, action in actions.items():
            print(action, name)
    elif opts.action in ("list", "find"):
        query = opts.text.casefold() if opts.action == "find" else ""
        for name in store.names():
            if query in name.casefold():
                print(name)
    else:
        _interactive(store, opts)


def main() -> None:
    try:
        _dispatch(sys.argv[1:])
    except (KeyboardInterrupt, EOFError, getpass.GetPassWarning):
        sys.exit("Cancelled.")
    except (ValidationError, UnicodeError):
        sys.exit("Invalid credential input.")
    except ValueError:
        sys.exit("Invalid input or store state. Check secret docs.")
    except FileNotFoundError:
        sys.exit("Missing entry, file or required program.")
    except OSError:
        sys.exit("System operation failed. Check access and permissions.")
    except StoreNotInitializedError as error:
        sys.exit(str(error))
    except RuntimeError:
        sys.exit("Credential operation failed. Check store and GPG configuration.")


if __name__ == "__main__":
    main()
