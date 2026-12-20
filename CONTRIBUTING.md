# Contributing to Scenario Studio

We welcome reproducible bug reports, documentation fixes, scenario examples and code changes. Check [existing issues](https://github.com/weddyan/openscenario-agentic/issues) for related work. For a first contribution, see the [starter project ideas](docs/good-first-issues.md).

## Report a problem

Use the [bug report form](https://github.com/weddyan/openscenario-agentic/issues/new?template=bug_report.yml). Include a minimal synthetic example, commit or release, platform, expected behavior and observed result. Distinguish invalid XML from a simulation that ran but produced the wrong maneuver. The [troubleshooting guide](docs/troubleshooting.md) explains what evidence helps.

Keep vulnerabilities private and follow [SECURITY.md](SECURITY.md). Remove credentials, private prompts, run identifiers and identifiable logs from public reports.

## Make a change

1. Fork the repository if you need your own push target. Clone your fork and create a topic branch from the latest upstream `main`.
2. Choose the [development setup](docs/contributing.md#development-checks) for your change. Documentation edits and most indexing tests can be checked without a model.
3. Keep the change focused. Add a regression test for behavior changes and update the corresponding reference or walkthrough.
4. Open a pull request against `main`. Describe the problem, observable change, checks run, limitations and any migration steps. Link related issues.

| If you change… | Include… |
| --- | --- |
| [Documentation](docs/README.md) | Commands that work from the stated directory, expected output and valid relative links |
| [Corpus or retrieval](studio/retrieval/README.md) | A source you may redistribute, its attribution, a brief and the expected scenario and map |
| [Prompts or planners](docs/contributing-prompts.md) | A positive case and a similar request with a different actor, direction or trigger |
| [Validation or simulation](docs/contributing-mcp.md) | A passing example, a failing example and the relevant XML or measured evidence |
| [HTTP API](studio/web/README.md) or [CLI](docs/cli.md) | A client example and compatibility notes for changed status fields or exit codes |

Run the [fixed cut-in](README.md#1-verify-a-fixed-cut-in-without-a-model) before changing generation or simulation behavior. See the [developer guide](docs/contributing.md) for linting, tests and CI coverage.

## Licensing and artifacts

Project source is distributed under [MPL 2.0](LICENSE). Preserve license headers and third-party attribution. Review [third-party notices](THIRD_PARTY_NOTICES.md) before adding XML, maps, model assets or binaries. Keep local environments, downloaded corpora and generated run directories out of commits.
