"""Simulator plug-in contract and esmini implementation."""

import os
import subprocess
from importlib.metadata import entry_points
from pathlib import Path
from typing import Protocol

from studio.settings import ESMINI, SIM_TIMEOUT


class Simulator(Protocol):
    def run(self, directory: Path, timeout: int) -> Path: ...
    def replay(self, directory: Path) -> None: ...


class Esmini:
    def run(self, directory, timeout=SIM_TIMEOUT):
        cmd = [
            str(ESMINI),
            "--headless",
            "--osc",
            "scenario.xosc",
            "--fixed_timestep",
            "0.05",
            "--osi_file",
            "trace.osi",
            "--record",
            "replay.dat",
        ]
        # The worker creates a new directory for every attempt.
        with (directory / "simulation.log").open("w") as log:
            result = subprocess.run(
                cmd, cwd=directory, stdout=log, stderr=subprocess.STDOUT, timeout=timeout
            )
        trace = directory / "trace.osi"
        log = (directory / "simulation.log").read_text(errors="replace")
        if (
            result.returncode
            or "[error]" in log
            or "storyBoard runningState -> stopTransition -> completeState" not in log
            or not trace.is_file()
            or not (directory / "replay.dat").is_file()
        ):
            raise ValueError(f"esmini exit {result.returncode}: {log[-3000:]}")
        return trace

    def replay(self, directory):
        subprocess.Popen(
            [str(ESMINI.with_name("replayer")), "--file", "replay.dat", "--path", "."],
            cwd=directory,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )


def simulator():
    name = os.getenv("STUDIO_SIMULATOR", "esmini")
    if name == "esmini":
        return Esmini()
    plugins = entry_points(group="scenario_studio.simulators", name=name)
    return next(iter(plugins)).load()()
