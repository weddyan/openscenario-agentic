# SPDX-License-Identifier: MPL-2.0

"""Shared output settings for the CLI and web worker."""

from typing import Literal

from lxml.etree import Element, tostring
from pydantic import BaseModel

from studio.agent.highway import add
from studio.validation import parse


class Options(BaseModel):
    """Validated output standard, weather, and generation-mode settings."""

    weather: Literal["auto", "day", "rain", "fog", "night"] = "auto"
    version: Literal["1.2", "1.3"] = "1.2"
    mode: Literal["auto", "xml"] = "auto"


def configure(xosc, options, prompt, composed):
    """Apply requested weather and output-version settings to scenario XML."""
    choice = options.weather
    if choice == "auto" and composed:
        text = prompt.lower()
        choice = next(
            (w for w in ("rain", "fog", "night") if w in text), "auto"
        )
    if choice == "auto" and not composed:
        return xosc
    root = parse(xosc)
    if composed:
        root.find("FileHeader").set("revMinor", options.version.split(".")[1])
    if choice != "auto":
        init = root.find("Storyboard/Init/Actions")
        if init is None:
            raise ValueError("Missing Storyboard Init Actions")
        for action in init.xpath("GlobalAction[EnvironmentAction]"):
            init.remove(action)
        global_action = Element("GlobalAction")
        init.insert(0, global_action)
        environment = add(
            add(global_action, "EnvironmentAction"), "Environment", name=choice
        )
        night = choice == "night" or (
            choice == "rain"
            and (options.weather == "rain" or "night" in prompt.lower())
        )
        add(
            environment,
            "TimeOfDay",
            animation="false",
            dateTime=f"2026-01-01T{'22' if night else '12'}:00:00",
        )
        weather = add(environment, "Weather")
        if choice == "fog":
            add(weather, "Fog", visualRange=80)
        add(
            weather,
            "Precipitation",
            precipitationType="rain" if choice == "rain" else "dry",
            precipitationIntensity=5 if choice == "rain" else 0,
        )
        add(
            environment,
            "RoadCondition",
            frictionScaleFactor=0.45 if choice == "rain" else 1,
        )
    return tostring(root, encoding="unicode", pretty_print=True)
