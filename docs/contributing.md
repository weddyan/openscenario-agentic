# Developer guide

For the pull request process and reporting guidelines, see [Contributing](../CONTRIBUTING.md).

## Where to start

| Contribution | Guide |
| --- | --- |
| Add or improve indexed scenarios and roads | [Corpus contribution](../studio/retrieval/README.md#index-a-corpus) |
| Write or process natural-language briefs | [Prompt contribution](contributing-prompts.md) |
| Extend XML validation, simulation, or evidence | [MCP service contribution](contributing-mcp.md) |

## Development checks

Choose the smallest setup that exercises the change. Run the commands from the repository root. CI uses the versions in [pre-merge.yml](../.github/workflows/pre-merge.yml).

### Local checks without simulator assets

Use a virtual environment with Python 3.11 or later. Skip the first command if you already have a compatible `.venv`.

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -e . ruff==0.17.7
.venv/bin/ruff check studio scripts tests
.venv/bin/ruff format --check studio scripts tests
.venv/bin/python -m unittest discover -s tests -p test_documents.py -v
.venv/bin/python -m unittest discover -s tests -p test_model_messages.py -v
```

Python uses Google-style docstrings and an 80-column line length. For shell changes, use ShellCheck and shfmt with the CI settings.

```bash
shellcheck scripts/*.sh deploy/*.sh
shfmt -d -i 2 -ci scripts/*.sh deploy/*.sh
```

For documentation, check local links and heading anchors, follow the instructions in a clean shell and confirm the stated output. Document which commands require network access, a model or a fresh output directory.

### Full regression suite

Complete the [full bootstrap](install.md#install-python-dependencies-and-runtime-assets) using the same interpreter as the virtual environment. The full suite uses the schemas, simulator and pinned corpora. It does not need a live model.

```bash
.venv/bin/python scripts/acceptance.py --fixed-cut-in .studio/contributor-cut-in
.venv/bin/python -m unittest discover -s tests -v
```

Use a new fixture directory for each run. For ranking changes, report the expected protocol family and road. Keep development examples separate from held-out evaluation and document any skipped tests.

### Optional model evaluation

Use a running [native workspace](install.md#start-the-native-web-workspace) and a configured model. These cases may send data to the selected provider.

```bash
.venv/bin/python scripts/acceptance.py --origin http://127.0.0.1:8000 --case cut-in
```

Other cases include `bus-deceleration`, `convoy`, `open-road`, `lead-braking` and `junction-turn`. The last case checks expected rejection. See [evaluation](evaluation.md#model-evaluation) for reporting guidance.

## Contribute scenario and road data to retrieval

Follow the [corpus contribution walkthrough](../studio/retrieval/README.md#index-a-corpus) to prepare XML, write sidecar cards, import a named corpus, and verify retrieval. The [example corpus](../studio/retrieval/examples/README.md) contains a ready-to-import scenario and road.

## Contribute validation rules

Use the [XML validator guide](../studio/validation/README.md#add-project-specific-xml-rules) for structural and cross-file checks. For measured behavior, use the [MCP extension guide](contributing-mcp.md#choose-the-extension-point) to find the analyzer or acceptance-check interface.

## CI layers

The [pre-merge workflow](../.github/workflows/pre-merge.yml) runs pinned
Python and shell lint tools and an asset-free unit-test selection in
`quick`. The `test` and `test-macos` jobs run the documented fixed cut-in with pinned esmini
assets, then the full no-model regression suite. Each fixture failure artifact contains only logs, evidence and XML for the synthetic fixed fixture.
The [real-model acceptance cases](evaluation.md#model-evaluation) run on
demand and do not gate ordinary pull requests.
