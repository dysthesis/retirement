#!/usr/bin/env python3
"""Drop Weather Glass's rain depth swap; keep every other payload of the pinned release.

WeatherBehindMixin swaps the main depth buffer around renderSnowAndRain while it rains
without shaders. Particle Rain cancels that method at HEAD, so the restore never runs
and the world goes missing behind sky-coloured fog.
"""

import hashlib
import json
import sys
import zipfile
from pathlib import Path

RELEASE_SHA256 = "8f6e2d94f55faf7ae29483454a1743ad977a71c46834626a89498d0c71f4d5e8"
CONFIG = "weatherglass.neoforge.mixins.json"
MIXIN = "WeatherBehindMixin"
METADATA = "META-INF/neoforge.mods.toml"
VERSION = 'version = "0.6.2+1.21.1-neoforge"'
PATCHED_VERSION = 'version = "0.6.2+1.21.1-neoforge.retirement.1"'


def replacements(config_bytes, metadata_bytes):
    try:
        config = json.loads(config_bytes)
    except json.JSONDecodeError as error:
        raise ValueError("Invalid Weather Glass mixin configuration") from error
    if config["client"].count(MIXIN) != 1:
        raise ValueError("Expected exactly one Weather Glass weather-behind mixin")
    config["client"].remove(MIXIN)
    metadata = metadata_bytes.decode()
    if metadata.count(VERSION) != 1:
        raise ValueError("Unexpected Weather Glass release version")
    return {
        CONFIG: (json.dumps(config, indent=2) + "\n").encode(),
        METADATA: metadata.replace(VERSION, PATCHED_VERSION).encode(),
    }


def repack(source, destination):
    if source.resolve() == destination.resolve():
        raise ValueError("Source and destination must differ")
    if hashlib.sha256(source.read_bytes()).hexdigest() != RELEASE_SHA256:
        raise ValueError("Unexpected Weather Glass release SHA-256")
    with zipfile.ZipFile(source) as release:
        entries = release.infolist()
        names = {entry.filename for entry in entries}
        if len(names) != len(entries):
            raise ValueError("Duplicate Weather Glass release ZIP entries")
        changes = replacements(release.read(CONFIG), release.read(METADATA))
        with zipfile.ZipFile(destination, "w") as output:
            for original in sorted(entries, key=lambda entry: entry.filename):
                entry = zipfile.ZipInfo(original.filename, (1980, 1, 1, 0, 0, 0))
                entry.compress_type = zipfile.ZIP_DEFLATED
                entry.create_system = original.create_system
                entry.external_attr = original.external_attr
                entry.comment = original.comment
                output.writestr(
                    entry,
                    changes.get(original.filename, release.read(original.filename)),
                    compresslevel=9,
                )
        with zipfile.ZipFile(destination) as output:
            if set(output.namelist()) != names:
                raise AssertionError("Weather Glass release entry set changed")
            changed = {
                name for name in names if output.read(name) != release.read(name)
            }
            if changed != set(changes):
                raise AssertionError(f"Unexpected changed Weather Glass payloads: {changed}")
    print("PASS: only the weather-behind mixin registration and private version changed")


if __name__ == "__main__":
    repack(Path(sys.argv[1]), Path(sys.argv[2]))
