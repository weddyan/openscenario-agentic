# Scenario Studio v0.1.0

Scenario Studio turns English driving briefs into OpenSCENARIO and OpenDRIVE and checks observed behavior in esmini. Use the CLI or the local Web workspace to inspect XML, OSI evidence, and a replay.

## Try it

In a checkout of this repository, install the [native prerequisites](install.md#native-prerequisites) and run the [fixture-only bootstrap](install.md#install-the-fixed-example). Then verify the shipped cut-in:

```bash
.venv/bin/python scripts/acceptance.py --fixed-cut-in .studio/first-cut-in
```

With Ollama installed or a model endpoint configured, run `bash scripts/local.sh native` and open the local workspace. See the [deployment guide](../deploy/README.md) for k3d and managed Kubernetes. The package version in `pyproject.toml` is `0.1.0`.

## Support and interface status

- Standalone XML profile: OpenSCENARIO XML 1.2/1.3 and OpenDRIVE 1.7.
- The [verification matrix](evaluation.md#verification-matrix) records the environments exercised. The pinned esmini runtime is v3.12.2.
- CLI setup, validation, simulation and evidence readback are the primary entry points. The Web API, JSON evidence layout, MCP tools and plugin contracts are experimental in v0.1.0.
- Typed junction plans are straight-through. Turns and signals in that route and unconstrained custom topology are outside the verified scope. The tested local model failed to produce the requested lead braking and failed to explain the unsupported junction turn. See [model results](evaluation.md#model-evaluation-results).
- Shared deployments require authenticated HTTPS ingress. Desktop replay from k3d requires a launcher configured for the forwarded origin.
- Results support scenario authoring. Certification and real-vehicle safety require independent assessment.

[Source licensing and third-party notices](../THIRD_PARTY_NOTICES.md)
