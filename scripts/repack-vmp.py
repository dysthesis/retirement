#!/usr/bin/env python3
"""Disable VMP's vanilla-only Ingredient.test overwrite in the pinned NeoForge port."""

import hashlib
import json
from pathlib import Path
import sys
import zipfile

RELEASE_SHA256 = "83ae410e547de92c1ca9a1b493e740e2188d9d2179e2c130891a5ab91b436486"
CONFIG = "vmp.mixins.json"
MIXIN = "general.ingredient_matching.MixinIngredient"
METADATA = "META-INF/neoforge.mods.toml"
VERSION = 'version="0.2.0+beta.7-neoforge"'
PATCHED_VERSION = 'version="0.2.0+beta.7-neoforge.retirement.1"'


def replacements(config_bytes, metadata_bytes):
    try:
        config = json.loads(config_bytes)
    except json.JSONDecodeError as error:
        raise ValueError("Invalid VMP mixin configuration") from error
    if config["mixins"].count(MIXIN) != 1:
        raise ValueError("Expected exactly one VMP ingredient-matching mixin")
    config["mixins"].remove(MIXIN)
    metadata = metadata_bytes.decode()
    if metadata.count(VERSION) != 1:
        raise ValueError("Unexpected VMP release version")
    return {
        CONFIG: (json.dumps(config, indent=2) + "\n").encode(),
        METADATA: metadata.replace(VERSION, PATCHED_VERSION).encode(),
    }


def repack(source, destination):
    if source.resolve() == destination.resolve():
        raise ValueError("Source and destination must differ")
    if hashlib.sha256(source.read_bytes()).hexdigest() != RELEASE_SHA256:
        raise ValueError("Unexpected VMP release SHA-256")
    with zipfile.ZipFile(source) as release:
        entries = release.infolist()
        names = {entry.filename for entry in entries}
        if len(names) != len(entries):
            raise ValueError("Duplicate VMP release ZIP entries")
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
                raise AssertionError("VMP release entry set changed")
            changed = {
                name for name in names if output.read(name) != release.read(name)
            }
            if changed != set(changes):
                raise AssertionError(f"Unexpected changed VMP payloads: {changed}")
    print("PASS: only the ingredient mixin registration and private version changed")


if __name__ == "__main__":
    repack(Path(sys.argv[1]), Path(sys.argv[2]))
