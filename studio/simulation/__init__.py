# SPDX-License-Identifier: MPL-2.0

"""Simulator plug-in contract and esmini implementation."""

import os
import subprocess
from importlib.metadata import entry_points
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from typing import Protocol

from lxml.etree import tostring

from studio.settings import ESMINI, SIM_TIMEOUT
from studio.validation import parse, validate


class Simulator(Protocol):
    """Interface for simulator implementations used by the application."""

    def run(self, directory: Path, timeout: int) -> Path:
        """Run the scenario and return its OSI trace path."""
        ...

    def replay(self, directory: Path) -> None:
        """Open a recorded simulation for interactive playback."""
        ...


class Esmini:
    """Run and replay scenarios with the configured esmini distribution."""

    def run(self, directory, timeout=SIM_TIMEOUT):
        """Run a scenario and verify its trace and replay artifacts."""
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
                cmd,
                cwd=directory,
                stdout=log,
                stderr=subprocess.STDOUT,
                timeout=timeout,
            )
        trace = directory / "trace.osi"
        log = (directory / "simulation.log").read_text(errors="replace")
        if (
            result.returncode
            or "[error]" in log
            or "storyBoard runningState -> stopTransition -> completeState"
            not in log
            or not trace.is_file()
            or not (directory / "replay.dat").is_file()
        ):
            raise ValueError(f"esmini exit {result.returncode}: {log[-3000:]}")
        return trace

    def open_scenario(self, directory, *, wait=False):
        """Record the current XML pair and display it at real-time speed."""
        xosc = (directory / "scenario.xosc").read_text()
        xodr = (directory / "road.xodr").read_text()
        validate(xosc, xodr)
        scenario = parse(xosc)
        assets = {"bus": "bus_blue.osgb", "truck": "truck_yellow.osgb"}
        models = ESMINI.parent.parent / "resources/models"
        for vehicle in scenario.xpath("Entities/ScenarioObject/Vehicle"):
            asset = assets.get(vehicle.get("vehicleCategory"))
            if asset and (models / asset).is_file():
                vehicle.set("model3d", asset)

        playback = TemporaryDirectory(prefix="scenario-view-")
        target = Path(playback.name)
        try:
            (target / "scenario.xosc").write_bytes(tostring(scenario))
            (target / "road.xodr").write_text(xodr)
            self.run(target)
            process = self._start_replay(target)
        except BaseException:
            playback.cleanup()
            raise

        def cleanup():
            try:
                process.wait()
            finally:
                playback.cleanup()

        if wait:
            cleanup()
        else:
            Thread(target=cleanup, daemon=True).start()

    def replay(self, directory):
        """Start the native esmini replay process."""
        self._start_replay(directory)

    def _start_replay(self, directory):
        return subprocess.Popen(
            [
                str(ESMINI.with_name("replayer")),
                "--file",
                "replay.dat",
                "--repeat",
                "--time_scale",
                "1.0",
                "--path",
                ".",
            ],
            cwd=directory,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            # The native supervisor shuts down the entire process group.
            start_new_session=os.getenv("STUDIO_MANAGED_NATIVE") != "1",
        )


def simulator():
    """Load the configured simulator implementation."""
    name = os.getenv("STUDIO_SIMULATOR", "esmini")
    if name == "esmini":
        return Esmini()
    plugins = entry_points(group="scenario_studio.simulators", name=name)
    return next(iter(plugins)).load()()
