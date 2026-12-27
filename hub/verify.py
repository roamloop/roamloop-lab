"""Install each wheel independently outside its project. Never start a server or model."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from hashlib import sha256
from importlib.metadata import version

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import prepare


def check_standalone():
    checks = json.loads((HERE / "generated.json").read_text())
    for name, expected in checks.items():
        path = (HERE / name).resolve()
        assert path.is_relative_to(HERE)
        assert sha256(path.read_bytes()).hexdigest() == expected, name
    return len(checks)


def run(work, standalone):
    home = work / "home"
    home.mkdir()
    env = dict(PATH=os.pathsep.join((str(Path(sys.executable).parent), os.defpath)),
               HOME=str(home), TMPDIR=str(work), XDG_CACHE_HOME=str(home / "cache"),
               PIP_CONFIG_FILE=os.devnull, PIP_NO_INDEX="1", PYTHONDONTWRITEBYTECODE="1",
               FASTMCP_ENV_FILE=os.devnull, FASTMCP_CHECK_FOR_UPDATES="off",
               GRADIO_ANALYTICS_ENABLED="False", HF_HUB_DISABLE_TELEMETRY="1",
               HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", DO_NOT_TRACK="1",
               SOURCE_DATE_EPOCH="1704067200")
    def child(*args, cwd=work):
        result = subprocess.run([sys.executable, "-IB", *args], cwd=cwd, env=env,
                                text=True, capture_output=True, timeout=240)
        if result.returncode:
            print(result.stdout[-500:], result.stderr[-2700:], file=sys.stderr)
            raise SystemExit(result.returncode)
        return result

    report = {"generated_match": check_standalone() if standalone else prepare.check(),
              "source_check": "generated.json" if standalone else "local simulation and training sources",
              "python": sys.version.split()[0],
              "sdk": {k: version(k) for k in ("verifiers", "openenv", "pydantic", "setuptools", "pip")},
              "installed": {}}
    wheels = work / "wheels"
    wheels.mkdir()
    pip = ("-m", "pip", "--isolated", "--disable-pip-version-check", "--no-cache-dir")
    for project, (module, _) in prepare.PROJECTS.items():
        src = work / project
        shutil.copytree(HERE / project, src)
        if project == "openenv-lab":
            output = child(str(HERE / "validate_local.py"), cwd=src)
            obj = json.loads(output.stdout)
            assert obj["manifest"]["network"]["mode"] == "no-network"
            rows = {row["check_id"]: row["status"] for row in obj["results"]}
            assert rows["static.manifest"] == "pass" and set(rows.values()) <= {"pass", "skip"}
            report["static"] = {"verdict": obj["verdict"], "checks": rows,
                                "skips": {r["check_id"]: r["evidence"]
                                          for r in obj["results"] if r["status"] == "skip"}}
        before = set(wheels.glob("*.whl"))
        child(*pip, "wheel", "--no-index", "--no-deps", "--no-build-isolation",
              "--wheel-dir", str(wheels), ".", cwd=src)
        wheel, = set(wheels.glob("*.whl")) - before
        site = work / ("site-" + module)
        child(*pip, "install", "--no-index", "--no-deps", "--no-compile", "--target", str(site), str(wheel))
        print("installed", wheel.name, flush=True)
        results = child(str(HERE / "probe.py"), str(site), module)
        report["installed"][project] = dict(wheel=wheel.name, sha256=sha256(wheel.read_bytes()).hexdigest(),
                                             tests=json.loads(results.stdout))
        print("probed", module, flush=True)
    for exercise, decisions, mean in [("timing", [153, 249], 1.0), ("evidence", [201, 201], 0.63125)]:
        prime = report["installed"]["prime-" + exercise]["tests"]["results"]
        oe = report["installed"]["openenv-lab"]["tests"]["results"][exercise]
        assert prime == oe, (prime, oe)
        for split, count in zip(("train", "eval"), decisions):
            assert prime[split]["decisions"] == count and prime[split]["mean_reward"] == mean
    report["cross_sdk"] = {"identical_decision_views_actions_and_rewards": True,
                           "distinct_episodes": 96, "decisions_per_sdk": 804}
    return report


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("verification requires assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--standalone", action="store_true",
                        help="compare generated files with shipped checksums only, without the source bundle")
    parser.add_argument("--write", action="store_true",
                        help="write verification output and freshly built wheels")
    options = parser.parse_args()
    with TemporaryDirectory(dir=HERE) as tmp:
        result = run(Path(tmp), options.standalone)
        if options.write:
            target = HERE / "wheels"
            target.mkdir(exist_ok=True)
            for path in (Path(tmp) / "wheels").glob("*.whl"):
                shutil.copyfile(path, target / path.name)
        else:
            recorded = json.loads((HERE / "result.json").read_text())
            for project, output in result["installed"].items():
                expected = recorded["installed"][project]
                assert sha256((HERE / "wheels" / expected["wheel"]).read_bytes()).hexdigest() == expected["sha256"]
                assert output["tests"]["results"] == expected["tests"]["results"]
            result["wheel_bytes_match"] = all(output["sha256"] == recorded["installed"][project]["sha256"]
                                              for project, output in result["installed"].items())
    data = json.dumps(result, indent=2, sort_keys=True) + "\n"
    if options.write:
        (HERE / "result.json").write_text(data)
    print(data)
