# SPDX-License-Identifier: MPL-2.0

"""Operator-owned paths and model configuration."""

import os
import platform
from pathlib import Path

RUNTIME = Path(os.getenv("STUDIO_RUNTIME", ".runtime")).resolve()
DATA = Path(os.getenv("STUDIO_DATA", ".studio")).resolve()
SOURCE = RUNTIME / "esmini-src"
SCHEMAS = SOURCE / "resources/schema"
ESMINI = Path(
    os.getenv(
        "ESMINI_BIN",
        RUNTIME
        / ("mac" if platform.system() == "Darwin" else "linux")
        / "esmini-demo/bin/esmini",
    )
).resolve()
MODEL = os.getenv("STUDIO_MODEL", "qwen2.5-coder:3b")
BASE_URL = os.getenv("STUDIO_MODEL_URL", "http://127.0.0.1:11434/v1").rstrip(
    "/"
)
MODEL_TIMEOUT = float(os.getenv("STUDIO_MODEL_TIMEOUT", "60"))
SIM_TIMEOUT = int(os.getenv("STUDIO_SIM_TIMEOUT", "45"))
ATTEMPTS = int(os.getenv("STUDIO_ATTEMPTS", "3"))
