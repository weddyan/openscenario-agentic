# Good first issue drafts

These drafts are ready to turn into issues after maintainer review.

## Show version metadata in the CLI

Add a `--version` option in [the CLI](../studio/cli.py). Read the package version from installed metadata and add a focused CLI test. Acceptance is a successful `scenario-studio --version` command with no simulator or model startup.

## Report verified traffic onset in the fixture summary

Add a compact human-readable explanation of the measured cut-in onset and lane entry to the [fixed acceptance output](../scripts/acceptance.py) without changing the JSON schema. Document the distinction between the trigger and the measurement. Verify the fixture still passes and that the full evidence remains available as JSON.

## Document a model-free XML validation failure

Add a short worked example to the [validator guide](../studio/validation/README.md) showing how to diagnose an incorrect `LogicFile` reference using a temporary copy of the shipped fixture. Acceptance is a copyable command with an expected diagnostic and an example that leaves the fixture intact.
