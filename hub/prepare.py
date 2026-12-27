"""Prepare or verify only files generated from the two local synthetic distributions."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
SOURCE = HERE.parents[1] / "bundle"
PROJECTS = {
    "prime-timing": ("roamloop_training", ("timing",)),
    "prime-evidence": ("roamloop_evidence", ("evidence",)),
    "openenv-lab": ("roamloop_lab_env", ("timing", "evidence")),
}
MODULES = {
    "timing": ("roamloop_training", ("catalog", "game", "openenv_adapter")),
    "evidence": ("roamloop_evidence", ("core", "policies", "openenv_adapter")),
}
SIM_CORE = "__init__ api contract engine planner providers openenv_adapter".split()
NOTICE = "# Adapted for a standalone distribution. Local imports use a private simulator.\n"


def prepared():
    copied = {}
    for project, (root, tasks) in PROJECTS.items():
        oe = len(tasks) == 2
        dst = HERE / project
        for src, out in (("training/LICENSE", "LICENSE"), ("training/NOTICE", "NOTICE"),
                         ("simulator/NOTICE", "NOTICE.simulator")):
            copied[dst / out] = (SOURCE / src).read_bytes()
        assert (SOURCE / "simulator/LICENSE").read_bytes() == copied[dst / "LICENSE"]
        sim = dst / root / "_sim"
        names = SIM_CORE + (["grading", "replay", "worker_env"] if "timing" in tasks else [])
        for name in names:
            path = SOURCE / "simulator" / "roamloop_reconcile" / (name + ".py")
            content = path.read_text("utf8")
            if name == "replay":
                # Exclude the unrelated public example-file browser. Replay logic stays intact.
                content = content[:content.index("def cases(")] + content[content.index("def steps("):]
                content = content.replace("from importlib import resources\n", "")
                content = "# Adapted to omit the standalone simulator example browser.\n" + content
            copied[sim / path.name] = content.encode()
        for task in tasks:
            package, modules = MODULES[task]
            dest = dst / root
            if oe:
                dest /= "_" + task
                copied[dest / "__init__.py"] = b""
            else:
                modules = (*modules, "__init__", "vf_adapter")
            for name in modules:
                path = SOURCE / "training" / package / (name + ".py")
                content = path.read_text("utf8")
                if "from roamloop_reconcile." in content:
                    content = NOTICE + content.replace("from roamloop_reconcile.", f"from {root}._sim.")
                copied[dest / path.name] = content.encode()
        if oe:
            copied[dst / root / "openenv.yaml"] = (dst / "openenv.yaml").read_bytes()
    return copied


def check(write=False):
    copied = prepared()
    manifest = {str(p.relative_to(HERE)): sha256(b).hexdigest() for p, b in copied.items()}
    copied[HERE / "generated.json"] = (json.dumps(manifest, sort_keys=True, indent=2) + "\n").encode()
    for file, data in copied.items():
        if write:
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_bytes(data)
        elif not file.is_file() or file.read_bytes() != data:
            raise ValueError("generated file differs: " + str(file.relative_to(HERE)))
    return len(manifest)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="replace derived files here only")
    print(check(parser.parse_args().write), "derived files verified")
