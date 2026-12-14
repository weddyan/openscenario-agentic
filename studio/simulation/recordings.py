# SPDX-License-Identifier: MPL-2.0

"""Publish and verify recordings through the shared artifact volume."""

import hashlib
import os
import re
from pathlib import Path
from tempfile import TemporaryDirectory

RECORDINGS = ("trace.osi", "replay.dat")


def recording_root():
    """Return the shared recording directory configured by the operator."""
    value = os.getenv("STUDIO_RECORDING_DIR")
    if not value:
        raise ValueError("Set STUDIO_RECORDING_DIR for HTTP simulation")
    return Path(value).resolve(strict=True)


def exchange_directory(exchange_id):
    """Resolve a request's preallocated directory within the shared volume."""
    if not re.fullmatch(r"recordings-[a-z0-9_]+", exchange_id):
        raise ValueError("Invalid recording exchange ID")
    directory = recording_root() / exchange_id
    if not directory.is_dir() or directory.is_symlink():
        raise ValueError("Recording exchange directory is unavailable")
    return directory


def copy_recording(source, destination):
    """Copy in bounded chunks and describe the bytes actually written."""
    digest = hashlib.sha256()
    size = 0
    with source.open("rb") as reader, destination.open("xb") as writer:
        while chunk := reader.read(1024 * 1024):
            writer.write(chunk)
            digest.update(chunk)
            size += len(chunk)
    return {"size_bytes": size, "sha256": digest.hexdigest()}


def publish_recordings(source, exchange_id):
    """Copy recordings to the exchange and return their relative references."""
    exchange = exchange_directory(exchange_id)
    return {
        name: {
            "path": f"{exchange_id}/{name}",
            **copy_recording(source / name, exchange / name),
        }
        for name in RECORDINGS
    }


def import_recordings(exchange, manifest, directory):
    """Verify both recordings before publishing either to the run directory."""
    if not isinstance(manifest, dict) or set(manifest) != set(RECORDINGS):
        raise ValueError("Unexpected simulator recording manifest")
    with TemporaryDirectory(prefix=".recordings-", dir=directory) as staging:
        for name in RECORDINGS:
            expected_path = f"{exchange.name}/{name}"
            entry = manifest[name]
            source = exchange / name
            if (
                not isinstance(entry, dict)
                or entry.get("path") != expected_path
                or source.is_symlink()
                or not source.is_file()
            ):
                raise ValueError(f"Invalid simulator recording path for {name}")
            actual = copy_recording(source, Path(staging) / name)
            if (
                not actual["size_bytes"]
                or actual["size_bytes"] != entry.get("size_bytes")
                or actual["sha256"] != entry.get("sha256")
            ):
                raise ValueError(
                    f"Simulator recording integrity check failed for {name}"
                )
        for name in RECORDINGS:
            (Path(staging) / name).replace(directory / name)
