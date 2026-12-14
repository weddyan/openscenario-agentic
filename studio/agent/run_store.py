# SPDX-License-Identifier: MPL-2.0

"""Persistent state for generation attempts."""

import json
from uuid import uuid4

from studio.agent.options import Options
from studio.settings import DATA


def new_run(prompt, threshold=None, *, options=None, worker_id=None):
    """Create and initialize a persistent generation run."""
    if not prompt.strip() or len(prompt) > 8000:
        raise ValueError("Provide a description of 1–8000 characters")
    run = DATA / "runs" / uuid4().hex
    run.mkdir(parents=True)
    save(
        run,
        {
            "id": run.name,
            "worker_id": worker_id,
            "prompt": prompt,
            "stage": "queued",
            "events": [],
            "options": (options or Options()).model_dump(),
        },
    )
    return run


def save(run, state):
    """Atomically persist the current run state."""
    temp = run / "status.tmp"
    temp.write_text(json.dumps(state, ensure_ascii=False, indent=2))
    temp.replace(run / "status.json")
