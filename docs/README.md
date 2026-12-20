# Scenario Studio documentation

These guides follow the current development branch. See the [v0.2.0 release notes](release-v0.2.0.md), [changelog](../CHANGELOG.md) and [upgrade instructions](upgrading.md).

## Start here

| Goal | Start with | What you can check |
| --- | --- | --- |
| Run a known scenario | [Model-free quickstart](../README.md#1-verify-a-fixed-cut-in-without-a-model) | XML validity and measured cut-in behavior |
| Generate your first scene | [Local installation](install.md) and [writing a brief](contributing-prompts.md) | Model connection, XML and replay |
| Explore retrieval without a model | [Import the example corpus](../studio/retrieval/examples/README.md) | Scenario and map hits in an isolated index |
| Diagnose an unexpected result | [Troubleshooting](troubleshooting.md) | Failure stage, available files and next steps |
| Move from v0.1.0 | [Upgrade guide](upgrading.md) | SQLite migration, reindexing and client changes |

## Operate and integrate

- [Command-line reference](cli.md) covers commands, exit codes and examples.
- [Configuration](configuration.md) covers environment variables, storage and model endpoints.
- [Web workspace and HTTP API](../studio/web/README.md) covers submission, polling, artifacts and replay.
- [Deployment](../deploy/README.md) covers Docker, k3d, Kubernetes and the recording exchange.
- [Verification and evaluation](evaluation.md) separates deterministic checks from live-model results.

## Understand and extend

| Area | Guide | Implementation |
| --- | --- | --- |
| Retrieval and corpus cards | [Indexing and plugins](../studio/retrieval/README.md) | [SQLite retriever](../studio/retrieval/index.py) |
| Prompt handling and repair | [Generation routes](../studio/agent/README.md) | [Pipeline](../studio/agent/pipeline.py) |
| XML requirements | [Standalone profile](../studio/validation/README.md) | [Validator](../studio/validation/validator.py) |
| OSI measurements | [Simulation and analyzers](../studio/simulation/README.md) | [Motion analysis](../studio/simulation/analysis.py) |
| Service boundaries | [MCP tool contracts](contributing-mcp.md) | [MCP client](../studio/agent/mcp_client.py) |

The [RAG design and evaluation proposal (中文)](rag-design.zh.md) separates the implemented retrieval pipeline from proposed work on multilingual embeddings and lane graphs.

## Participate

Start with [Contributing](../CONTRIBUTING.md) for bug reports and pull requests. The [developer guide](contributing.md) lists local checks and extension points. Review [security reporting](../SECURITY.md) and [third-party notices](../THIRD_PARTY_NOTICES.md) before sharing scenarios or logs.
