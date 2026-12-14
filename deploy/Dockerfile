# SPDX-License-Identifier: MPL-2.0

FROM python:3.12-slim-bookworm AS linux-runtime
# Follow Bookworm's current security updates instead of pinning apt package versions.
# hadolint ignore=DL3008
RUN dpkg --add-architecture amd64 \
    && apt-get update \
    && apt-get install -y --no-install-recommends \
        libgl1:amd64 \
        libxrandr2:amd64 \
        libxinerama1:amd64 \
        libfontconfig1:amd64 \
        libstdc++6:amd64 \
    && if [ "$(dpkg --print-architecture)" != amd64 ]; then \
        apt-get install -y --no-install-recommends qemu-user; \
    fi \
    && rm -rf /var/lib/apt/lists/*

FROM python:3.12-slim-bookworm AS base
WORKDIR /app
COPY pyproject.toml LICENSE ./
COPY studio studio
RUN pip install --no-cache-dir .
ENV STUDIO_RUNTIME=/app/.runtime \
    STUDIO_DATA=/data \
    PYTHONUNBUFFERED=1
COPY .runtime/esmini-src/resources/schema .runtime/esmini-src/resources/schema

FROM base AS validator
USER 10001:10001
ENTRYPOINT ["scenario-studio", "mcp", "validator"]

FROM base AS retrieval
COPY .runtime/alks /corpus/alks
COPY .runtime/ncap /corpus/ncap
RUN STUDIO_DATA=/seed scenario-studio index /corpus/alks --source alks \
    && STUDIO_DATA=/seed scenario-studio index /corpus/ncap --source ncap
ENTRYPOINT ["scenario-studio"]

FROM linux-runtime AS simulation-runtime
COPY --from=base /usr/local /usr/local
COPY --from=base /app /app
WORKDIR /app
ENV STUDIO_RUNTIME=/app/.runtime \
    STUDIO_DATA=/data \
    PYTHONUNBUFFERED=1
COPY .runtime/linux/esmini-demo/bin/esmini /opt/esmini/esmini
COPY .runtime/linux/esmini-demo/3rd_party_terms_and_licenses /opt/esmini/licenses
COPY .runtime/esmini-src/scripts/osi3 .runtime/esmini-src/scripts/osi3
COPY deploy/esmini.sh /opt/esmini/run
ENV ESMINI_BIN=/opt/esmini/run
FROM simulation-runtime AS simulator
USER 10001:10001
ENTRYPOINT ["scenario-studio", "mcp", "simulator"]

FROM simulation-runtime AS web
# Follow Bookworm's current security updates instead of pinning apt package versions.
# hadolint ignore=DL3008
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        xvfb \
        x11vnc \
        novnc \
        libgl1-mesa-dri:amd64 \
    && rm -rf /var/lib/apt/lists/*
COPY .runtime/linux/esmini-demo/bin/replayer /opt/esmini/replayer-bin
COPY --chmod=755 deploy/replayer.sh /opt/esmini/replayer
COPY .runtime/linux/esmini-demo/resources/models /opt/esmini/resources/models
COPY .runtime/linux/esmini-demo/resources/traffic_signals /opt/esmini/resources/traffic_signals
COPY .runtime/linux/esmini-demo/resources/model_ids.txt /opt/esmini/resources/model_ids.txt
COPY --from=retrieval \
    /corpus/ncap/OpenDRIVE/NCAP/X-Intersection_NCAP.xodr \
    .runtime/ncap/OpenDRIVE/NCAP/X-Intersection_NCAP.xodr
COPY --from=retrieval /seed/index.sqlite /seed/index.sqlite
COPY --from=retrieval /corpus/alks/LICENSE /seed/ALKS-LICENSE
COPY --from=retrieval /corpus/ncap/LICENSE /seed/NCAP-LICENSE
COPY deploy/start.sh /app/start.sh
RUN mkdir -p /data && chown 10001:10001 /data
USER 10001:10001
EXPOSE 8000
ENTRYPOINT ["/app/start.sh"]
