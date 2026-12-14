#!/usr/bin/env python3
# SPDX-License-Identifier: MPL-2.0

"""Register the replay URI for this user on macOS or a Linux desktop."""

import argparse
import json
import os
import platform
import plistlib
import shlex
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.parse import urlsplit


def install(origin, binary):
    """Register a desktop URI handler that opens esmini replay artifacts."""
    url = urlsplit(origin)
    if not url.hostname or (
        url.scheme != "https"
        and not (
            url.scheme == "http"
            and url.hostname in ("localhost", "127.0.0.1", "::1")
        )
    ):
        raise SystemExit("Use HTTPS or HTTP on localhost")
    if not binary.is_file() or not binary.with_name("replayer").is_file():
        raise SystemExit(
            "Provide the installed esmini executable with its sibling replayer"
        )
    config = Path.home() / ".config/scenario-studio"
    config.mkdir(parents=True, exist_ok=True)
    (config / "launcher.json").write_text(json.dumps({"origin": origin}))
    # Desktop handlers may start without the install-time shell environment.
    wrapper = config / "launch"
    runtime = Path(
        os.getenv(
            "STUDIO_RUNTIME", Path(__file__).resolve().parents[1] / ".runtime"
        )
    ).resolve()
    studio = Path(sys.executable).parent / "scenario-studio"
    log = config / "launcher.log"
    wrapper.write_text(
        "#!/bin/sh\n"
        f"exec >>{shlex.quote(str(log))} 2>&1\n"
        f"export ESMINI_BIN={shlex.quote(str(binary.resolve()))}\n"
        f"export STUDIO_RUNTIME={shlex.quote(str(runtime))}\n"
        f'exec {shlex.quote(str(studio))} launch "$1"\n'
    )
    wrapper.chmod(0o700)
    if platform.system() == "Darwin":
        app = Path.home() / "Applications/Scenario Studio Replay.app"
        app.parent.mkdir(exist_ok=True)
        quoted = json.dumps(shlex.quote(str(wrapper)), ensure_ascii=False)
        script = (
            "on open location u\n"
            f' do shell script {quoted} & " " & quoted form of u\n'
            "end open location"
        )
        with tempfile.TemporaryDirectory() as tmp:
            bundle = Path(tmp) / "Replay.app"
            subprocess.run(
                ["osacompile", "-o", bundle, "-e", script], check=True
            )
            info = bundle / "Contents/Info.plist"
            meta = plistlib.loads(info.read_bytes())
            meta.update(
                CFBundleIdentifier="org.openscenarioagentic.replay",
                CFBundleURLTypes=[{"CFBundleURLSchemes": ["scenario-studio"]}],
            )
            info.write_bytes(plistlib.dumps(meta))
            # Sign after updating the bundle metadata with the URI scheme.
            subprocess.run(
                ["codesign", "--force", "--sign", "-", bundle], check=True
            )
            subprocess.run(["ditto", bundle, app], check=True)
        register = (
            "/System/Library/Frameworks/CoreServices.framework/Frameworks/"
            "LaunchServices.framework/Support/lsregister"
        )
        subprocess.run([register, "-f", app], check=True)
    else:
        folder = Path.home() / ".local/share/applications"
        folder.mkdir(parents=True, exist_ok=True)
        desktop = folder / "scenario-studio.desktop"
        desktop.write_text(
            "[Desktop Entry]\nType=Application\nName=Scenario Studio Replay\n"
            'Exec="'
            + str(wrapper)
            + '" %u\nMimeType=x-scheme-handler/scenario-studio;\n'
            "NoDisplay=true\n"
        )
        subprocess.run(
            [
                "xdg-mime",
                "default",
                desktop.name,
                "x-scheme-handler/scenario-studio",
            ],
            check=True,
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--origin", required=True)
    parser.add_argument("--esmini", type=Path, required=True)
    args = parser.parse_args()
    install(args.origin, args.esmini)
