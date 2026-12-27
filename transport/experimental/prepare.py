"""Regenerate the isolated OpenEnv 0.1.1 patch and wheel. Never write to hub."""
import argparse
from difflib import unified_diff
from hashlib import sha256
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

EXPERIMENT = Path(__file__).resolve().parent
sys.path.insert(0, str(EXPERIMENT.parent))
from verify import HUB, PIP, clean

NAME = "openenv_roamloop_lab_env-0.1.1-py3-none-any.whl"
PROJECT = HUB / "openenv-lab"


def edit(source):
    changes = []

    def replace(name, before, after):
        file = source / name
        old = file.read_text()
        assert old.count(before) == 1, name
        new = old.replace(before, after)
        changes.extend(unified_diff(old.splitlines(True), new.splitlines(True),
                                    "a/" + name, "b/" + name))
        file.write_text(new)

    for name in ("pyproject.toml", "openenv.yaml", "roamloop_lab_env/openenv.yaml"):
        replace(name, "0.1.0", "0.1.1")
    replace("roamloop_lab_env/environment.py", "    def __init__(self):", '''    # Every connection owns its game, lock and SQLite storage. Catalogs are read-only.
    SUPPORTS_CONCURRENT_SESSIONS = True

    def get_metadata(self):
        return super().get_metadata().model_copy(update={
            "name": "roamloop_lab_env", "version": "0.1.1",
            "description": "Synthetic dispatch timing and parcel evidence over WebSocket.",
        })

    def __init__(self):''')
    replace("roamloop_lab_env/app.py", '                 env_name="roamloop_lab_env",',
            '                 mode="production", max_concurrent_envs=2,\n                 env_name="roamloop_lab_env",')
    replace("README.md", "# RoamLoop Lab\n", """# RoamLoop Lab

**Experimental transport revision 0.1.1.** Use one persistent OpenEnv WebSocket
per session for reset, step and state. At most two active sessions per worker.
The SDK production routing mode omits standalone HTTP training calls. HTTP
health, metadata and schema remain available. Close a session to free its slot.
A new connection starts empty. This mode does not support simulation-only
validation telemetry. No hosted or complete platform validation is claimed.

实验版仅支持持久 WebSocket 会话训练，每个工作进程最多两个连接。连接关闭后释放名额，
新会话从空状态开始。独立 HTTP 控制方法已关闭，保留健康、元数据和类型发现。
""")
    return "".join(changes)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="replace the patch and experimental wheel")
    opt = parser.parse_args()
    records = {k: v for v, k in (line.split("  ", 1) for line in (HUB / "SHA256SUMS").read_text().splitlines())
               if k.startswith("openenv-lab/")}
    with TemporaryDirectory(dir=EXPERIMENT) as folder:
        root = Path(folder)
        source = root / "src"
        for key, expected in records.items():
            dst = source / Path(key).relative_to("openenv-lab")
            dst.parent.mkdir(parents=True, exist_ok=True)
            data = (HUB / key).read_bytes()
            assert sha256(data).hexdigest() == expected, key
            dst.write_bytes(data)
        diff = edit(source)
        subprocess.run([*PIP, "wheel", "--quiet", "--no-index", "--no-build-isolation",
                        "--no-deps", "--wheel-dir", str(root), "."], env=clean(root),
                       cwd=source, check=True, timeout=60)
        patch = EXPERIMENT / "openenv-0.1.1.diff"
        if opt.write:
            patch.write_text(diff)
            shutil.copyfile(root / NAME, EXPERIMENT / NAME)
        else:
            assert patch.read_text() == diff
            assert (root / NAME).read_bytes() == (EXPERIMENT / NAME).read_bytes()
        print(NAME, sha256((root / NAME).read_bytes()).hexdigest())


if __name__ == "__main__":
    main()
