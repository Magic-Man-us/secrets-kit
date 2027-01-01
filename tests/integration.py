import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

import pexpect

with tempfile.TemporaryDirectory(dir="/tmp") as home:
    os.environ.update(HOME=home, GNUPGHOME=home + "/gpg")
    root = pathlib.Path(home)
    g = root / "gpg"
    g.mkdir(mode=0o700)
    pin = root / "dummy"
    pin.write_text("""#!/bin/sh
echo OK
while read -r line; do
case "$line" in
GETPIN*) echo 'D throwaway-test-only';;
BYE*) exit;;
esac
echo OK
done
""")
    pin.chmod(0o700)
    (g / "gpg-agent.conf").write_text("pinentry-program " + str(pin) + "\n")

    def check(args, steps=[], ok=True):
        p = pexpect.spawn(sys.argv[1], args.split(), encoding="utf8", timeout=25)
        p.logfile_read = sys.stdout
        for prompt, answer in steps:
            p.expect_exact(prompt)
            p.sendline(answer)
        p.expect(pexpect.EOF)
        p.close()
        assert (p.exitstatus == 0) == ok, args
        return p.before

    try:
        check("init")
        check("init", ok=False)

        def cli(*args, data=None, ok=True):
            p = subprocess.run(
                [sys.argv[1], *args], input=data, capture_output=True, text=True
            )
            assert "dummy-private" not in p.stdout + p.stderr
            assert (p.returncode == 0) == ok, (args, p.stdout, p.stderr)
            return p.stdout

        # Keep the redaction sentinel in both per-run import fixtures.
        original = f"dummy-private-{root.name}= #test"
        replacement = f"dummy-private-{root.name}-updated"
        f = root / "test.env"
        src = f'export TOKEN="{original}"\nOTHER=${{TOKEN}}\n'
        f.write_text(src)
        imp = ["import", str(f), "--prefix", "demo"]
        assert "create demo/TOKEN" in cli(*imp, "--dry-run")
        assert "demo/" not in cli("list")
        cli(*imp)
        assert f.read_text() == src

        def runcheck(v):
            cli(
                "run",
                "TOKEN=demo/TOKEN",
                "OTHER=demo/OTHER",
                "--",
                "/usr/bin/python3",
                "-c",
                'import os; assert os.environ["TOKEN"]=='
                + repr(v)
                + ' and os.environ["OTHER"]=="${TOKEN}"',
            )

        runcheck(original)
        j = root / "data.json"
        j.write_text(json.dumps({"TOKEN": replacement}))
        assert "skip" in cli("import", str(j), "--prefix", "demo")
        runcheck(original)
        cli("import", str(j), "--prefix", "demo", "--overwrite")
        runcheck(replacement)
        cli(
            "import",
            "-",
            "--format",
            "kv",
            "--prefix",
            "demo/nested",
            data="A=dummy-private= #raw\n",
        )
        cli(
            "run",
            "A=demo/nested/A",
            "--",
            "/bin/sh",
            "-c",
            'test "$A" = "dummy-private= #raw"',
        )
        os.environ["KIT_INHERIT_CHECK"] = "visible"
        cli(
            "run",
            "TOKEN=demo/TOKEN",
            "--",
            "sh",
            "-c",
            'test "$PATH" = /usr/bin:/bin && test -z "${KIT_INHERIT_CHECK+x}${HOME+x}${OTHER+x}"',
        )
        cli(
            "run",
            "--inherit-env",
            "TOKEN=demo/TOKEN",
            "--",
            "sh",
            "-c",
            'test "$KIT_INHERIT_CHECK" = visible',
        )
        cli("run", "--prefix", "demo", "--", "true", ok=False)
        cli("run", "--", "true", ok=False)
        cli("run", "TOKEN=demo/TOKEN", "TOKEN=demo/OTHER", "--", "true", ok=False)
        cli("copy", "demo/TOKEN", ok=False)
        cli("dummy-private", ok=False)
        cli("import", "dummy-private", "--format", "dummy-private", ok=False)
        cli("run", "TOKEN=demo/TOKEN", "--", "/missing/dummy-private", ok=False)
        for fmt, data in [
            ("json", '{"A":"dummy-private","A":"b"}'),
            ("json", '{"A":1}'),
            ("json", '{"A":{"B":"dummy-private"}}'),
            ("json", '{"A":"dummy-private\\n"}'),
            ("dotenv", "A=dummy-private\nB=\n"),
            ("dotenv", 'A="dummy-private'),
            ("kv", "A=dummy-private\nA=two"),
            ("kv", "../bad=dummy-private"),
        ]:
            cli("import", "-", "--format", fmt, "--prefix", "bad", data=data, ok=False)
        assert "bad/" not in cli("list")
        check("set test/key", [("Value:", "dummy-test"), ("Repeat:", "dummy-test")])
        assert b"dummy-test" not in (root / ".password-store/test/key.gpg").read_bytes()
        assert "test/key" in check("find TEST")
        check("list")
        check("set test/key", [("YES:", "no")], False)
        assert "dummy-test" in check("get test/key", [("SHOW:", "SHOW")])
        cli(
            "run",
            "TOKEN=test/key",
            "OTHER=test/key",
            "--",
            "/bin/sh",
            "-c",
            'test "$TOKEN" = dummy-test && test "$OTHER" = "$TOKEN"',
        )
        check("run TOKEN=../key -- true", ok=False)
        check("delete test/key", [("DELETE:", "DELETE")])
        check("run TOKEN=test/key -- true", ok=False)
        # Exercise restoration using only the disposable home created by this test.
        restored = root / "restored"
        restored.mkdir(mode=0o700)
        shutil.copytree(root / ".password-store", restored / ".password-store")
        subprocess.run(["gpgconf", "--kill", "gpg-agent"], check=True)
        shutil.copytree(
            g, restored / "backup", ignore=shutil.ignore_patterns("S.*", "*.lock")
        )
        os.environ.update(HOME=str(restored), GNUPGHOME=str(restored / "empty"))
        (restored / "empty").mkdir(mode=0o700)
        cli("run", "TOKEN=demo/TOKEN", "--", "true", ok=False)
        subprocess.run(["gpgconf", "--kill", "gpg-agent"], check=True)
        os.environ["GNUPGHOME"] = str(restored / "backup")
        runcheck(replacement)
        print("PASS")
    finally:
        subprocess.run(["gpgconf", "--kill", "gpg-agent"])
