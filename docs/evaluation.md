# Verification and model evaluation

## Reproduce the fixed fixture

From the repository root, after [fixture-only bootstrap](install.md#install-the-fixed-example):

```bash
.venv/bin/python scripts/acceptance.py --fixed-cut-in .studio/fixed-cut-in
.venv/bin/scenario-studio analyze .studio/fixed-cut-in/trace.osi .studio/fixed-cut-in/road.xodr
```

The acceptance command validates the shipped XML pair and checks it against the [expected behavior and tolerances](../README.md#1-verify-a-fixed-cut-in-without-a-model). The separate CLI invocation independently reads the recorded OSI and road again. Neither command needs a model. Inspect `simulation.log` for esmini diagnostics and `evidence.json` for individual measurements if acceptance fails.

The fixture car starts and finishes at 92 km/h. The default generated [cut-in brief](../examples/cut-in.txt) starts both cars at 100 km/h and asks the traffic car to slow slightly. They have separate acceptance criteria.

## Retrieval regression

After a full bootstrap, run the ranking checks with the pinned corpora.

```bash
.venv/bin/python -m unittest discover -s tests -p test_retrieval.py -v
```

The test builds a temporary index and checks the first scenario and map for seven briefs, including the bundled cut-in and braking examples, a junction turn, and protocol IDs. It checks the source, road link and junction topology. A second set of 12 English and Chinese development queries checks the top protocol family, with separate braking checks. These prompts informed tuning and cannot estimate held-out accuracy. Fixture-only installations skip this test. A retrieval match alone does not establish that the planner supports a maneuver.

## Model evaluation

Start the [native workspace](install.md#start-the-native-web-workspace). The model evaluation is opt-in and runs separately from PR checks:

```bash
.venv/bin/python scripts/acceptance.py --origin http://127.0.0.1:8000 --case cut-in
.venv/bin/python scripts/acceptance.py --origin http://127.0.0.1:8000 --case lead-braking
```

Use synthetic or redacted briefs. The runner downloads the selected result and independently reads its XML and OSI trace. A Studio result marked ready for review does not itself meet the behavioral acceptance criteria.

## Verification matrix

| Environment | Python | esmini | Verification |
| --- | --- | --- | --- |
| macOS 27.2.1, Apple Silicon arm64 | 3.12.16 | 3.12.2, build 6513 | Clean full and fixture-only bootstraps, independent OSI readback, local wheel build, and all 35 regression tests passed |
| GitHub Actions macOS 27 arm64 (`xcode-27`) | 3.12.16 pinned | 3.12.2 pinned | Fixed cut-in and model-free regression suite configured. Hosted run pending. |
| Debian 12.15 arm64 container on Docker Desktop, x86-64 esmini under QEMU | 3.12.16 | 3.12.2, build 6513 | Fixed cut-in and all 35 regression tests passed using the local project image |
| Ubuntu 24.04 x86-64 and GitHub Actions | 3.12.12 configured in CI | 3.12.2 pinned | Local clean-container attempt stalled during APT downloads before lint or tests. Updated hosted workflow pending |
| Managed Kubernetes, Windows, Intel macOS, native Linux ARM64 | — | — | Unverified |

The fixed cut-in measured Ego at **100 km/h**, the right-side car starting **100 m** ahead at **92 km/h**, measured onset at **5.35 s**, entry into Ego's lane at **6.60 s**, and duration **13.05 s**. XML validation and measured behavior both passed. The measurement of lateral motion starts after the configured 5 s action trigger.

### Historical CI and reproduction

[Main run](https://github.com/weddyan/openscenario-agentic/actions/runs/49362901061) and [PR #6 run](https://github.com/weddyan/openscenario-agentic/actions/runs/49362851685) both reported a failed job. GitHub returned no step summaries and the log downloads returned `404 BlobNotFound`. The first historical failure is therefore unconfirmed. On macOS, the baseline `shfmt -d -i 2 -ci scripts/*.sh deploy/*.sh` reproduced a formatting failure in `scripts/local.sh`. With that corrected, Ruff 0.17.7, ShellCheck 0.10.0, shfmt 3.10.0, and all seven selected asset-free tests passed locally.

```bash
ruff check studio scripts tests
ruff format --check studio scripts tests
shellcheck scripts/*.sh deploy/*.sh
shfmt -d -i 2 -ci scripts/*.sh deploy/*.sh
.venv/bin/python -m unittest discover -s tests -p test_documents.py -v
.venv/bin/python -m unittest discover -s tests -p test_model_messages.py -v
.venv/bin/python -m unittest discover -s tests -v
```

## Model evaluation results

One run per brief on macOS arm64 with Python 3.12.16, Ollama 0.40.22, `qwen2.5-coder:3b` (digest prefix `f72c60cabf62`) and esmini v3.12.2. The default attempt budget was three. Retries are the final attempt number minus one in the run's `status.json`.

| Acceptance case | XML validity | Simulation completed | Behavioral or expected-rejection check | Retries |
| --- | --- | --- | --- | --- |
| `cut-in` | Pass | Yes | Pass. Independent OSI readback matched the brief. | 0 |
| `lead-braking` | Pass | Yes | Fail. The retained trace had no qualifying left-lead emergency braking. Studio returned the recording for review. | 2 |
| `junction-turn` | Not reached | No | Fail. The turn and signal request produced no scene, but the model returned an invalid approach/gap combination instead of an explicit unsupported-constraint result. | 2 |

Run the third case with:

```bash
.venv/bin/python scripts/acceptance.py --origin http://127.0.0.1:8000 --case junction-turn
```

These are individual observations, not estimates of model reliability.

## Public release checks still open

The tracked-source scan checked for common credential patterns, personal absolute paths, and private hostnames. Six sampled demo GIF frames showed the synthetic scenario and application UI. Review the full animation and repository history before changing visibility. The scan was limited to the checkout and sampled frames.

Confirm that GitHub accepts private vulnerability reports for this repository before publicizing the security reporting channel. Verify the updated hosted workflow and keep container distribution separate pending the [image notice review](../THIRD_PARTY_NOTICES.md#release-distribution-boundaries).
