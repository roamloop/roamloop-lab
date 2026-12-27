"""Run all public exercises in a disposable copy. No hosted services."""

from __future__ import annotations
import os
import sys
import shutil
import subprocess
import argparse
import json
import tempfile
from pathlib import Path
from hashlib import sha256

ROOT = Path(__file__).resolve().parent


def verify_home():
    names = set()
    for line in (ROOT / "SHA256SUMS").read_text().splitlines():
        k = line[66:]
        f = ROOT / k
        if k in names or f.is_symlink() or not f.resolve().is_relative_to(ROOT):
            raise ValueError("invalid path in manifest")
        if sha256(f.read_bytes()).hexdigest() != line[:64]:
            raise ValueError("changed entry " + k)
        names.add(k)
    actual = {
        x.relative_to(ROOT).as_posix()
        for x in ROOT.rglob("*")
        if x.is_file()
        and not any(
            part in {".git", ".github", "__pycache__"} or part == ".DS_Store"
            for part in x.relative_to(ROOT).parts
        )
    }
    if names | {"SHA256SUMS"} != actual:
        raise ValueError("extract the original archive into a clean directory")
    return names


def main():
    if sys.version_info < (3, 11) or not __debug__:
        raise SystemExit("Use Python 3.11+ without -O")
    p = argparse.ArgumentParser()
    p.add_argument(
        "--sdk", action="store_true", help="use installed SDKs and loopback transport"
    )
    args = p.parse_args()
    files = verify_home()
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder)
        for name in files:
            (path / name).parent.mkdir(exist_ok=True, parents=True)
            shutil.copyfile(ROOT / name, path / name)
            # The enclosing disposable directory is 0700. Wheel ZIP permissions
            # are content, so normalize these copies only, never the source.
            if args.sdk:
                (path / name).chmod(0o644)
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
        shutil.copytree(ROOT / "hub/openenv-lab", reference)
        if args.sdk:
            for file in reference.rglob("*"):
                if file.is_file():
                    file.chmod(0o644)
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
            (ROOT / "waves/result.json").read_bytes()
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
