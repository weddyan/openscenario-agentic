# SPDX-License-Identifier: MPL-2.0

"""Public entry points for scenario generation."""

from studio.agent.mcp_client import call_service, tool
from studio.agent.pipeline import generate, specificity_target
from studio.agent.run_store import new_run, save

__all__ = [
    "call_service",
    "generate",
    "new_run",
    "save",
    "specificity_target",
    "tool",
]
