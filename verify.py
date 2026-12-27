"""Run all public exercises in a disposable copy. No hosted services."""

from __future__ import annotations
import os
import re
import sys
import shutil
import subprocess
import argparse
import json
import tempfile
from pathlib import Path
from hashlib import sha256

ROOT = Path(__file__).resolve().parent


def verify_home(root=ROOT, *, strict=False):
    """Return a checked snapshot. Only its bytes enter the disposable copy."""
    manifest = root / "SHA256SUMS"
    if manifest.is_symlink() or not manifest.is_file():
        raise ValueError("missing or invalid SHA256SUMS")
    expected = {}
    for line in manifest.read_text(encoding="utf-8").splitlines():
        match = re.fullmatch(r"([0-9a-f]{64})  (.+)", line)
        if match is None:
            raise ValueError("invalid SHA256SUMS line")
        digest, name = match.groups()
        path = Path(name)
        if (path.anchor or name != path.as_posix() or "\\" in name
                or not path.parts or ".." in path.parts or path.parts[0] == ".git"
                or name == "SHA256SUMS" or name in expected):
            raise ValueError("invalid or duplicate path in SHA256SUMS")
        expected[name] = digest
    if "verify.py" not in expected:
        raise ValueError("SHA256SUMS must include verify.py")

    git = root / ".git"
    source = not strict and not git.is_symlink() and (git.is_dir() or git.is_file())
    folders = {p.as_posix() for k in expected for p in Path(k).parents}
    snapshot = {}

    def collect(directory):
        for entry in directory.iterdir():
            name = entry.relative_to(root).as_posix()
            if entry.is_symlink():
                raise ValueError("symbolic link " + name)
            if name == "SHA256SUMS" or (source and name == ".git"):
                continue
            if entry.is_dir():
                if name not in folders:
                    if source and (name == ".github" or entry.name == "__pycache__"):
                        continue
                    raise ValueError("unexpected directory " + name)
                collect(entry)
            elif name in expected and entry.is_file():
                data = entry.read_bytes()
                if sha256(data).hexdigest() != expected[name]:
                    raise ValueError("changed entry " + name)
                snapshot[name] = data
            else:
                raise ValueError("unexpected entry " + name)

    collect(root)
    missing = expected.keys() - snapshot.keys()
    if missing:
        raise ValueError("missing entry " + min(missing))
    return snapshot, "Git source" if source else "strict archive"


def materialize(snapshot, path, sdk, prefix=""):
    for name, data in snapshot.items():
        if name.startswith(prefix):
            target = path / name
            target.parent.mkdir(exist_ok=True, parents=True)
            target.write_bytes(data)
            # The enclosing disposable directory stays 0700.
            if sdk:
                target.chmod(0o644)


def main():
    if sys.version_info < (3, 11) or not __debug__:
        raise SystemExit("Use Python 3.11+ without -O")
    p = argparse.ArgumentParser()
    p.add_argument(
        "--sdk", action="store_true", help="use installed SDKs and loopback transport"
    )
    p.add_argument(
        "--strict", action="store_true",
        help="require an exact archive, even in a Git checkout",
    )
    args = p.parse_args()
    try:
        files, mode = verify_home(strict=args.strict)
    except (OSError, ValueError) as error:
        raise SystemExit(f"Integrity check failed: {error}") from None
    print(f"{mode} verified ({len(files)} files).", flush=True)
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder)
        materialize(files, path, args.sdk)
        opts = dict(
            PATH=os.pathsep.join([str(Path(sys.executable).parent), os.defpath]),
            HOME=folder,
            TMPDIR=folder,
            PYTHONDONTWRITEBYTECODE="1",
            PYTHONNOUSERSITE="1",
            HF_HUB_OFFLINE="1",
            PIP_NO_INDEX="1",
            PIP_DISABLE_PIP_VERSION_CHECK="1",
        )

        def run(group, *cli, isolated=True):
            lr = subprocess.run(
                [sys.executable, "-IB" if isolated else "-EBs", *cli],
                env=opts,
                cwd=path / group,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                timeout=240,
                umask=0o022 if args.sdk and os.name == "posix" else -1,
            )
            if lr.returncode != 0:
                raise RuntimeError(
                    (group, cli, lr.stderr.decode(errors="replace")[-1200:])
                )
            print("ok", group, " ".join(cli), flush=True)
            return lr.stdout

        # Check that the editable WS source is exactly the upstream source
        # plus the distributed transport patch.
        import runpy

        package = path / "openenv-ws"
        reference = path / "hub" / "openenv-lab"
        diff = runpy.run_path(str(path / "transport/experimental/prepare.py"))["edit"](
            reference
        )
        assert diff == (path / "transport/experimental/openenv-0.1.1.diff").read_text()

        def tree(root):
            return {
                f.relative_to(root): f.read_bytes()
                for f in root.rglob("*")
                if f.is_file()
            }

        assert tree(reference) == tree(package)
        # Restore the copy before independently rebuilding both versions.
        shutil.rmtree(reference)
        materialize(files, path, args.sdk, "hub/openenv-lab/")
        run("tickets", "-m", "unittest", "test_tickets", isolated=False)
        got = run("tickets", "baseline.py", isolated=False)
        assert got == (path / "tickets/metrics.txt").read_bytes()
        run("routing", "verify.py", *(["--sdk"] if args.sdk else []))
        trial = run("routing", "study.py", isolated=False)
        assert json.loads(trial) == json.loads(
            (path / "routing/certificate.json").read_bytes()
        )
        run("waves", "verify.py")
        assert json.loads((path / "waves/result.json").read_bytes()) == json.loads(
            files["waves/result.json"]
        )
        if args.sdk:
            log = run("hub", "verify.py", "--standalone")
            hub = json.loads(log[log.index(b"{") :])
            assert hub["wheel_bytes_match"] is True
            run("transport", "experimental/prepare.py")
            run("transport", "verify.py")
        print(
            "Checked",
            len(files),
            "files.",
            "SDK and loopback passed."
            if args.sdk
            else "SDK and loopback not requested.",
        )


if __name__ == "__main__":
    main()
