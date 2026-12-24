#!/usr/bin/env python3
"""Stop VanillaBackport leaking a BlockTintCache per dry-foliage tint lookup.

LeafColors.getAverageDryFoliageColor does
`new BlockTintCache(p -> level.calculateBlockTint(p, DRY_FOLIAGE_COLOR_RESOLVER)).getColor(pos)`
on every call. Each cache owns a ThreadLocal, so every call leaves a ThreadLocalMap
entry, CacheData, lock and int[] on the render and chunk-builder threads. A fresh
cache always misses, so calling calculateBlockTint directly returns the same colour.

The patch rewrites that call site in place with the same code length and constant
pool: the 18-byte tail becomes 9 nops followed by
`aload_1; aload_0; getstatic DRY_FOLIAGE_COLOR_RESOLVER; invokevirtual calculateBlockTint; ireturn`.
Leading nops keep the existing StackMapTable frame at offset 37 valid. The lambda
and its bootstrap entry stay as unused dead weight.
"""

import hashlib
import sys
import zipfile
from pathlib import Path

RELEASE_SHA256 = "af66aa2458f21c691b5c0feb14439e15c72e14051ed592050df1b6bf8bdeb089"
CLASS = "com/blackgear/vanillabackport/client/api/modules/falling_leaves/LeafColors.class"
# new #67 BlockTintCache; dup; aload_1; invokedynamic #86 applyAsInt;
# invokespecial #89 <init>; aload_0; invokevirtual #92 getColor; ireturn
CACHED_TINT = bytes.fromhex("bb0043" "59" "2b" "ba00560000" "b70059" "2a" "b6005c" "ac")
# aload_1; aload_0; getstatic #136 DRY_FOLIAGE_COLOR_RESOLVER;
# invokevirtual #140 ClientLevel.calculateBlockTint; ireturn
DIRECT_TINT = bytes(9) + bytes.fromhex("2b" "2a" "b20088" "b6008c" "ac")
METADATA = "META-INF/neoforge.mods.toml"
VERSION = 'version = "1.2.2"'
PATCHED_VERSION = 'version = "1.2.2+retirement.1"'

if len(CACHED_TINT) != len(DIRECT_TINT):
    raise AssertionError("Replacement must keep the code length")


def replacements(class_bytes, metadata_bytes):
    if class_bytes.count(CACHED_TINT) != 1:
        raise ValueError("Expected exactly one cached dry-foliage tint call site")
    metadata = metadata_bytes.decode()
    if metadata.count(VERSION) != 1:
        raise ValueError("Unexpected VanillaBackport release version")
    return {
        CLASS: class_bytes.replace(CACHED_TINT, DIRECT_TINT),
        METADATA: metadata.replace(VERSION, PATCHED_VERSION).encode(),
    }


def repack(source, destination):
    if source.resolve() == destination.resolve():
        raise ValueError("Source and destination must differ")
    if hashlib.sha256(source.read_bytes()).hexdigest() != RELEASE_SHA256:
        raise ValueError("Unexpected VanillaBackport release SHA-256")
    with zipfile.ZipFile(source) as release:
        entries = release.infolist()
        names = {entry.filename for entry in entries}
        if len(names) != len(entries):
            raise ValueError("Duplicate VanillaBackport release ZIP entries")
        changes = replacements(release.read(CLASS), release.read(METADATA))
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
                raise AssertionError("VanillaBackport release entry set changed")
            changed = {
                name for name in names if output.read(name) != release.read(name)
            }
            if changed != set(changes):
                raise AssertionError(
                    f"Unexpected changed VanillaBackport payloads: {changed}"
                )
    print("PASS: only the dry-foliage tint call site and private version changed")


if __name__ == "__main__":
    repack(Path(sys.argv[1]), Path(sys.argv[2]))
