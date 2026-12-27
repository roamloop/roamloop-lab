# RoamLoop environment release rehearsal

**Offline candidates only.** No credentials, login, upload, model request, running endpoint or cloud job was used. Each project root has an English environment card, packaging metadata, local synthetic tasks, a private simulator and the original license and notices. Keep the projects separate when reviewing a release.

| Source root | Target | Discovery name |
| --- | --- | --- |
| [prime-timing](prime-timing/README.md) | Prime Environments Hub | `roamloop-training` |
| [prime-evidence](prime-evidence/README.md) | Prime Environments Hub | `roamloop-evidence` |
| [openenv-lab](openenv-lab/README.md) | OpenEnv package and Docker Space | `roamloop_lab` |

## Reproduce the checks

From this directory run `python -IB verify.py --standalone` in a clean Python 3.11 environment with [verifiers 0.5.2](https://pypi.org/project/verifiers/0.5.2/), [openenv 1.2.0](https://pypi.org/project/openenv/1.2.0/), their dependencies, pip and setuptools already installed. The harness builds and installs each wheel in temporary directories with indexes and dependency downloads disabled. It compares the packaged tests with [the recorded results](result.json). Use `python -IB verify.py` in the original workspace to also check the generated copies against the source bundle.

The same 96 episodes produced matching pre-decision views, actions and terminal rewards across both SDKs, with 804 decisions per SDK. The checks use scripted agents and in-memory codecs. Public evaluation tasks are reproducible and unsuitable for secret tests. Separate the policy from the evaluator before testing an untrusted agent.

## Review before release

- **Prime.** Follow the [v1 authoring guide](https://docs.primeintellect.ai/verifiers/building-environments) and the [Hub upload procedure](https://docs.primeintellect.ai/tutorials-environments/create). Each separate task exports one Taskset and Env. The Prime CLI was unavailable locally. Confirm ownership, version availability, dependencies and permissions. If a release is authorized, use `prime env push --visibility=PRIVATE` from the chosen project directory first. Verify remote installation and controlled execution before considering wider access.
- **OpenEnv.** Check [package discovery](https://huggingface.co/docs/openenv/guides/auto-discovery) and [CLI options](https://huggingface.co/docs/openenv/reference/cli). The local SDK returned `warn` for static validation. Three checks passed and seven were unimplemented. Review dependency and image pinning, complete the Docker build, test a persistent session, and run runtime and semantic validation in an approved environment. The private deployment form is `openenv push --repo-id OWNER/REPO --private --no-interface` after separate authorization. The provided Space configuration does not imply a deployed service.

The three candidate wheels include Apache-2.0 application code only. Third-party packages retain their own licenses. The two Prime packaging revisions use 0.1.1 to distinguish them from the earlier combined 0.1.0 training distribution. Use a fresh environment to avoid overlapping import paths.
