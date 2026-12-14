# Third-party notices and data provenance

This file records the main third-party code, data, and runtime components used by Scenario Studio. It is an attribution and provenance guide, not a replacement for the upstream license texts. The repository's [Mozilla Public License 2.0](LICENSE) applies to this project's own source; third-party components remain under their respective terms.

## Downloaded source repositories and assets

[`scripts/assets.sh`](scripts/assets.sh) fetches the source repositories at the commits listed below. Keep the upstream `LICENSE`, `NOTICE`, and other required attribution files when redistributing source or derived images.

| Component           | Source and pinned revision                                                                                                                                                                 | Use                                                                                                            | License / notice                                                                                                                                                                                  |
| ------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | -------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| esmini source       | [esmini, commit `fe1e40c850e74af28ba33f01fbe374ab083c09ca`](https://github.com/esmini/esmini/tree/fe1e40c850e74af28ba33f01fbe374ab083c09ca)                                                | Local OpenSCENARIO/OpenDRIVE schemas, simulator integration, and OSI Python bindings under `scripts/osi3`.     | The checked-out [`LICENSE`](https://github.com/esmini/esmini/blob/fe1e40c850e74af28ba33f01fbe374ab083c09ca/LICENSE) is MPL-2.0.                                                                   |
| esmini demo archive | [esmini v3.12.2 release](https://github.com/esmini/esmini/releases/tag/v3.12.2)                                                                                                            | Platform simulator/replayer binaries and resources; the downloaded archive is SHA-256 verified by `assets.sh`. | Retain the archive's `3rd_party_terms_and_licenses` notices. Individual bundled components may have separate terms.                                                                               |
| ALKS scenarios      | [openMSL/sl-3-1-osc-alks-scenarios, commit `b49dc1dd1750692502c3fc98436f19c6a16ee9f1`](https://github.com/openMSL/sl-3-1-osc-alks-scenarios/tree/b49dc1dd1750692502c3fc98436f19c6a16ee9f1) | Example OpenSCENARIO corpus for retrieval.                                                                     | The pinned [`LICENSE`](https://github.com/openMSL/sl-3-1-osc-alks-scenarios/blob/b49dc1dd1750692502c3fc98436f19c6a16ee9f1/LICENSE) is MPL-2.0; its notice identifies BMW AG copyright.            |
| NCAP scenarios      | [vectorgrp/OSC-NCAP-scenarios, commit `15365d18bd7d1d6aff46c75938eddaf4325ac8f3`](https://github.com/vectorgrp/OSC-NCAP-scenarios/tree/15365d18bd7d1d6aff46c75938eddaf4325ac8f3)           | Example scenarios and road maps, including the typed junction route's map.                                     | The pinned [`LICENSE`](https://github.com/vectorgrp/OSC-NCAP-scenarios/blob/15365d18bd7d1d6aff46c75938eddaf4325ac8f3/LICENSE) is MPL-2.0; its notice identifies Vector Informatik GmbH copyright. |

The source repositories and esmini demo archive are downloaded into `.runtime/`; they are not checked into this repository. The esmini checkout contains the generated OSI protobuf modules used to read GroundTruth. The asset script does not separately fetch the `osi-python` repository. The upstream [Open Simulation Interface project](https://github.com/OpenSimulationInterface/open-simulation-interface) defines the OSI format; retain the notices shipped with the actual esmini source and release artifacts.

## Direct Python dependencies

The supported version ranges are declared in [`pyproject.toml`](pyproject.toml). These packages are installed from their upstream distributions rather than vendored into the repository.

| Package    | Use                                      | Upstream source and license                                                                                                                  |
| ---------- | ---------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------- |
| PyYAML     | Read structured corpus sidecars.         | [yaml/pyyaml — MIT](https://github.com/yaml/pyyaml/blob/main/LICENSE)                                                                        |
| FastAPI    | Web API.                                 | [fastapi/fastapi — MIT](https://github.com/fastapi/fastapi/blob/master/LICENSE)                                                              |
| Uvicorn    | ASGI server.                             | [Kludex/uvicorn — BSD 3-Clause](https://github.com/Kludex/uvicorn/blob/main/LICENSE.md)                                                      |
| websockets | Interactive replay transport.            | [python-websockets/websockets — BSD 3-Clause](https://github.com/python-websockets/websockets/blob/main/LICENSE)                             |
| lxml       | XML parsing and XSD validation.          | [lxml/lxml — BSD license with documented exceptions and included third-party notices](https://github.com/lxml/lxml/blob/master/LICENSES.txt) |
| protobuf   | Decode OSI GroundTruth messages.         | [protocolbuffers/protobuf — BSD 3-Clause](https://github.com/protocolbuffers/protobuf/blob/main/LICENSE)                                     |
| MCP        | Validator and simulator tool transport.  | [modelcontextprotocol/python-sdk — MIT](https://github.com/modelcontextprotocol/python-sdk/blob/main/LICENSE)                                |
| HTTPX      | Model HTTP client and acceptance checks. | [encode/httpx — BSD 3-Clause](https://github.com/encode/httpx/blob/master/LICENSE.md)                                                        |

The links above identify the upstream license texts; lxml also includes separate notices for incorporated code and resources. Consult the license files included with the exact installed distributions because version ranges can resolve to different releases over time. Do not treat these dependencies as relicensed under the root project's MPL-2.0. `setuptools` is the declared Python build backend and has its own upstream license and notices as well.

## Container, development, and deployment tools

The Docker image starts from the official `python:3.12-slim-bookworm` image and installs Debian packages for graphics/runtime support and interactive replay, including `libgl1`, X11 libraries, `qemu-user` on non-amd64 builds, Xvfb, x11vnc, and noVNC.

| Component                | Use                                                                | Upstream source and notices                                                                                                                |
| ------------------------ | ------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------ |
| Python container image   | Runtime base image.                                                | [Official Python image](https://hub.docker.com/_/python), maintained in [docker-library/python](https://github.com/docker-library/python). |
| Debian Bookworm packages | Graphics libraries, QEMU, and virtual-display replay dependencies. | [Debian Bookworm](https://www.debian.org/releases/bookworm/); retain the package copyright notices shipped in the image.                   |
| Ruff                     | Configured Python linting and formatting.                          | [astral-sh/ruff](https://github.com/astral-sh/ruff).                                                                                       |
| ShellCheck               | Shell script linting.                                              | [koalaman/shellcheck](https://github.com/koalaman/shellcheck).                                                                             |
| shfmt                    | Shell formatting.                                                  | [mvdan/sh](https://github.com/mvdan/sh).                                                                                                   |
| Hadolint                 | Dockerfile linting.                                                | [hadolint/hadolint](https://github.com/hadolint/hadolint).                                                                                 |
| Docker Buildx            | Container image build and static checks.                           | [docker/buildx](https://github.com/docker/buildx).                                                                                         |
| k3d                      | Local Kubernetes development cluster.                              | [k3d-io/k3d](https://github.com/k3d-io/k3d).                                                                                               |
| kubectl                  | Kubernetes deployment and cluster operations.                      | [Kubernetes](https://github.com/kubernetes/kubernetes).                                                                                    |

These are development, build, or deployment tools, not additional Python runtime dependencies. Their upstream licenses apply. The image's Debian packages retain their package-specific copyright notices; consult the metadata for the matching Bookworm package versions.

## Model providers and standards

The default local configuration uses the optional [Ollama](https://github.com/ollama/ollama) model server and the [`qwen2.5-coder:3b` model](https://ollama.com/library/qwen2.5-coder). Ollama and model weights are external downloads and are not included in the source tree or container image. Model and provider terms vary; operators must review the selected model's license and the provider's usage terms. The upstream [Qwen2.5-Coder-3B model card and license](https://huggingface.co/Qwen/Qwen2.5-Coder-3B) currently identify a Qwen Research License Agreement; verify the terms for the exact artifact pulled by Ollama before redistributing or using it.

The project links to the [ASAM OpenSCENARIO](https://www.asam.net/standards/detail/openscenario/) and [OpenDRIVE](https://www.asam.net/standards/detail/opendrive/) specifications. The published specification documents are not bundled here. Scenario Studio implements a limited profile and is not affiliated with or endorsed by ASAM.

## Attribution and redistribution checklist

When adding or redistributing code, data, model artifacts, or container images:

1. Verify that the source license permits the intended use and redistribution.
2. Pin the source revision where practical and record it in [`scripts/assets.sh`](scripts/assets.sh) and this file.
3. Preserve upstream license, copyright, and notice files; do not replace third-party notices with the project's license.
4. Keep scenario-corpus provenance with indexed or redistributed examples.
5. Update this document when the downloaded sources or bundled components change, and avoid implying endorsement by upstream organizations.

This document is informational and does not provide legal advice. Review the actual license and notices distributed with each component.

## Release distribution boundaries

The tracked [right-side cut-in fixture and map](studio/retrieval/examples/README.md)
are Scenario Studio exports and are included with the source checkout. The
retrieval cards use those project fixtures. `scripts/assets.sh` separately
fetches the third-party corpora and simulator. The Python package installs
the declared dependencies and does not bundle the downloaded `.runtime` tree.

The [Dockerfile](deploy/Dockerfile) copies esmini schemas into the base image,
and OSI bindings, the esmini executable, and its release notices into the
simulation image. The web target adds replayer, assets, the NCAP junction
map, an index derived from both corpora, and both corpus license files.
The retrieval target also retains the original corpus trees. The images use
Debian base packages and Python dependencies. Before distributing an image,
inspect the exact built target and its notice files, including schema and OSI
notices, esmini demo resources, source availability obligations, and the
derived corpus index. Build success alone does not establish redistribution
rights.
