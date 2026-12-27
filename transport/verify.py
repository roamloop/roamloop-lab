"""Consumer check for an installed wheel. No Docker, external account or service."""
import argparse
from contextlib import closing
from hashlib import sha256
from http.client import HTTPConnection
from importlib.metadata import version
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
import time

HERE = Path(__file__).resolve().parent
HUB = HERE.parent / "hub"
HOST = "127.0.0.1"
PYTHON = [sys.executable, "-IB"]
PIP = [*PYTHON, "-m", "pip", "--isolated", "--disable-pip-version-check", "--no-cache-dir"]


def clean(root):
    home = root / "home"
    temp = root / "tmp"
    home.mkdir()
    temp.mkdir()
    return dict(PATH=os.pathsep.join([str(Path(sys.executable).parent), os.defpath]),
                HOME=str(home), TMPDIR=str(temp), XDG_CACHE_HOME=str(home / "cache"),
                PIP_CONFIG_FILE=os.devnull, PIP_NO_INDEX="1", NO_PROXY=HOST,
                GRADIO_ANALYTICS_ENABLED="False", FASTMCP_CHECK_FOR_UPDATES="off",
                HF_HUB_DISABLE_TELEMETRY="1", DO_NOT_TRACK="1", FASTMCP_ENV_FILE=os.devnull,
                HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", ENABLE_WEB_INTERFACE="false",
                SOURCE_DATE_EPOCH="1704067200")


def wait_for_health(port, server):
    until = time.monotonic() + 60
    while time.monotonic() < until:
        if server.poll() is not None:
            raise RuntimeError("server stopped before health check")
        with closing(HTTPConnection(HOST, port, timeout=0.5)) as conn:
            try:
                conn.request("GET", "/health")
                response = conn.getresponse()
                assert response.status == 200
                response.read()
                return
            except OSError:
                time.sleep(0.1)
    raise TimeoutError("loopback server not ready")


def run(wheel, capacity):
    with TemporaryDirectory(dir=HERE) as folder:
        root = Path(folder)
        site = root / "site"
        options = dict(cwd=root, env=clean(root))
        subprocess.run([*PIP, "install", "--quiet", "--no-deps", "--no-compile", "--no-index",
                        "--target", str(site), str(wheel)], check=True, timeout=45, **options)
        with closing(socket.socket(socket.AF_INET, socket.SOCK_STREAM)) as sock:
            sock.bind((HOST, 0))
            port = sock.getsockname()[1]
            base = [*PYTHON, str(HERE / "local.py"), str(site), str(port), str(capacity)]
            server = subprocess.Popen([*base, str(sock.fileno())], pass_fds=(sock.fileno(),), **options)
            sock.close()
            try:
                wait_for_health(port, server)
                child = subprocess.run([*base, "client"], check=True, timeout=150,
                                       stdout=subprocess.PIPE, text=True, **options)
                data = json.loads(child.stdout)
            finally:
                if server.poll() is None:
                    server.terminate()
                try:
                    server.wait(timeout=20)
                except subprocess.TimeoutExpired:
                    server.kill()
                    server.wait()
                    raise
            assert not (root / "blocked").exists(), "unexpected network attempt blocked"
            assert not list((root / "tmp").rglob("episode.sqlite*")), "episode storage left behind"
        data.update(wheel=wheel.name, sha256=sha256(wheel.read_bytes()).hexdigest())
        return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--record", action="store_true", help="replace transport/result.json")
    args = parser.parse_args()
    original = json.loads((HUB / "result.json").read_text())["installed"]["openenv-lab"]
    wheel = HUB / "wheels" / "openenv_roamloop_lab_env-0.1.0-py3-none-any.whl"
    changed = HERE / "experimental" / "openenv_roamloop_lab_env-0.1.1-py3-none-any.whl"
    record = HERE / "result.json"
    if not args.record:
        recorded = json.loads(record.read_text())
        assert sha256(changed.read_bytes()).hexdigest() == recorded["experimental"]["sha256"]
    assert sha256(wheel.read_bytes()).hexdigest() == original["sha256"]
    report = {"python": sys.version.split()[0],
              "versions": {k: version(k) for k in ("uvicorn", "openenv", "websockets")},
              "original": run(wheel, 1),
              "experimental": run(changed, 2)}
    for label in ("original", "experimental"):
        assert report[label]["results"] == original["tests"]["results"], label
    report["matches_hub_in_memory_reference"] = True
    data = json.dumps(report, indent=2, sort_keys=True)
    if args.record:
        record.write_text(data + "\n")
    print(data)


if __name__ == "__main__":
    if not __debug__ or os.name != "posix":
        raise RuntimeError("Use Python 3.11 on POSIX with assertions enabled")
    main()
