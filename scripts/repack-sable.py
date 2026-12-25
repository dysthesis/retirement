#!/usr/bin/env python3
"""Allocate Sable's per-VoxelShape iterator map on first use.

Sable's VoxelShapeMixin adds `private final Long2ObjectMap sable$boxIterator =
new Long2ObjectArrayMap()` to every VoxelShape. The client holds about 700k
shapes and almost none are ever iterated by Sable, so each carries an empty
map object and its two empty arrays for nothing.

The patch makes the field non-final, drops the allocation from the mixin
constructor, and inserts at the top of the synchronized block in
sable$allBoxes, after the thread id is stored:

    if (this.sable$boxIterator == null)
        this.sable$boxIterator = new Long2ObjectArrayMap();

All accesses stay inside synchronized (this). Every constant-pool entry it needs
already exists (#7 class, #9 <init>, #10 field), so only the field flags and the
two Code attributes change. The inserted 18 bytes shift later offsets; the
exception table, StackMapTable, LineNumberTable and LocalVariableTable are
rebuilt below from the decompiled 2.0.6 layout.
"""

import hashlib
import struct
import sys
import zipfile
from pathlib import Path

RELEASE_SHA256 = "9c199157843bf953a47dff625fc5bb41c01a90538d35ad18e6996bbcb8a617c2"
CLASS = "dev/ryanhcode/sable/mixin/voxel_shape_iteration/VoxelShapeMixin.class"
CLASS_SHA256 = "ca12e90f71f4b0604a42726281f4b544284fcf01ac3ceb95f099281b17e5e51f"
METADATA = "META-INF/neoforge.mods.toml"
VERSION = 'version = "2.0.6"'
PATCHED_VERSION = 'version = "2.0.6+retirement.1"'

CODE = 0x004E  # #78 "Code"
LINES = 0x004F  # #79 LineNumberTable
LOCALS = 0x0050  # #80 LocalVariableTable
FRAMES = 0x0059  # #89 StackMapTable

# field_info head: private final, #14 sable$boxIterator, #15 Long2ObjectMap
FINAL_FIELD = bytes.fromhex("0012" "000e" "000f")
PLAIN_FIELD = bytes.fromhex("0002" "000e" "000f")

# aload_0; invokespecial #1 Object.<init>; aload_0; new #7; dup;
# invokespecial #9; putfield #10; return
CTOR_CODE = bytes.fromhex("2a" "b70001" "2a" "bb0007" "59" "b70009" "b5000a" "b1")
# aload_0; invokespecial #1 Object.<init>; return
LAZY_CTOR_CODE = bytes.fromhex("2a" "b70001" "b1")

INSERT_AT = 11  # after lstore_2 (thread id), before the first map get
# aload_0; getfield #10; ifnonnull +14; aload_0; new #7; dup;
# invokespecial #9; putfield #10
LAZY_INIT = bytes.fromhex("2a" "b4000a" "c7000e" "2a" "bb0007" "59" "b70009" "b5000a")
SHIFT = len(LAZY_INIT)
ALL_BOXES_CODE = bytes.fromhex(
    "2a594cc2b80010b60016412ab4000a20b9001a0300c000203a041904c700542ab4000a"
    "20b9001a0300c000203a041904c700402ab4000a20bb0020592ab400222ab20026b600"
    "2cb9003001002ab20036b6002cb9003001002ab20039b6002cb900300100b7003c593a"
    "04b9003f0400571904b6004319042bc3b03a052bc31905bf"
)
ALL_BOXES_LINES = [
    (0, 33), (4, 34), (11, 35), (26, 37), (31, 39), (46, 40), (51, 41),
    (68, 43), (80, 44), (92, 45), (106, 41), (112, 49), (117, 50), (122, 51),
]  # fmt: skip
# (start, length, name, descriptor, slot)
ALL_BOXES_LOCALS = [
    (11, 111, 0x55, 0x56, 2),  # id J
    (26, 96, 0x57, 0x58, 4),  # iterator FastVoxelShapeIterator
    (0, 129, 0x51, 0x52, 0),  # this
]
ALL_BOXES_FRAMES = bytes.fromhex(
    "0002"
    "fe0070" "070002" "04" "070020"  # append Object, long, iterator @112
    "ff0009" "0002" "07000b" "070002" "0001" "07005a"  # handler @122
)  # fmt: skip


def attribute(name, body):
    return struct.pack(">HI", name, len(body)) + body


def code(max_stack, max_locals, bytecode, handlers, attributes):
    body = struct.pack(">HHI", max_stack, max_locals, len(bytecode)) + bytecode
    body += struct.pack(">H", len(handlers))
    body += b"".join(struct.pack(">HHHH", *handler) for handler in handlers)
    body += struct.pack(">H", len(attributes)) + b"".join(attributes)
    return attribute(CODE, body)


def line_numbers(entries):
    return attribute(
        LINES,
        struct.pack(">H", len(entries))
        + b"".join(struct.pack(">HH", *entry) for entry in entries),
    )


def local_variables(entries):
    return attribute(
        LOCALS,
        struct.pack(">H", len(entries))
        + b"".join(struct.pack(">HHHHH", *entry) for entry in entries),
    )


def shifted(pc):
    # Code at INSERT_AT itself stays: inserted bytes join that pc's line and scope.
    return pc + SHIFT if pc > INSERT_AT else pc


CTOR = code(
    3, 1, CTOR_CODE, [], [line_numbers([(0, 20), (4, 22)]),
                          local_variables([(0, 16, 0x51, 0x52, 0)])],
)  # fmt: skip
LAZY_CTOR = code(
    1, 1, LAZY_CTOR_CODE, [], [line_numbers([(0, 20)]),
                               local_variables([(0, 5, 0x51, 0x52, 0)])],
)  # fmt: skip
ALL_BOXES = code(
    10, 6, ALL_BOXES_CODE,
    [(4, 121, 122, 0), (122, 126, 122, 0)],
    [line_numbers(ALL_BOXES_LINES), local_variables(ALL_BOXES_LOCALS),
     attribute(FRAMES, ALL_BOXES_FRAMES)],
)  # fmt: skip
LAZY_ALL_BOXES_CODE = (
    ALL_BOXES_CODE[:INSERT_AT] + LAZY_INIT + ALL_BOXES_CODE[INSERT_AT:]
)
LAZY_ALL_BOXES = code(
    10, 6, LAZY_ALL_BOXES_CODE,
    [(4, shifted(121), shifted(122), 0), (shifted(122), shifted(126), shifted(122), 0)],
    [
        line_numbers([(shifted(pc), line) for pc, line in ALL_BOXES_LINES]),
        local_variables([
            (shifted(start), shifted(start + length) - shifted(start), name, descriptor, slot)
            for start, length, name, descriptor, slot in ALL_BOXES_LOCALS
        ]),
        attribute(FRAMES, bytes.fromhex(
            "0003"
            "fd001d" "070002" "04"  # append Object, long @29 (lazy-init join)
            "fc0064" "070020"  # append iterator @130
            "ff0009" "0002" "07000b" "070002" "0001" "07005a"  # handler @140
        )),
    ],
)  # fmt: skip

if LAZY_ALL_BOXES_CODE[INSERT_AT:INSERT_AT + 4] != LAZY_INIT[:4]:
    raise AssertionError("Lazy init must start at the insertion point")
if SHIFT != 4 + 0x0E or LAZY_INIT[4:7] != bytes.fromhex("c7000e"):  # ifnonnull at +4, operand +14
    raise AssertionError("ifnonnull must land on the original first get")


def patch_class(class_bytes):
    for old in (FINAL_FIELD, CTOR, ALL_BOXES):
        if class_bytes.count(old) != 1:
            raise ValueError("Expected exactly one VoxelShapeMixin patch site")
    return (
        class_bytes.replace(FINAL_FIELD, PLAIN_FIELD)
        .replace(CTOR, LAZY_CTOR)
        .replace(ALL_BOXES, LAZY_ALL_BOXES)
    )


def replacements(class_bytes, metadata_bytes):
    if hashlib.sha256(class_bytes).hexdigest() != CLASS_SHA256:
        raise ValueError("Unexpected Sable VoxelShapeMixin class bytes")
    metadata = metadata_bytes.decode()
    if metadata.count(VERSION) != 1:
        raise ValueError("Unexpected Sable release version")
    return {
        CLASS: patch_class(class_bytes),
        METADATA: metadata.replace(VERSION, PATCHED_VERSION).encode(),
    }


def repack(source, destination):
    if source.resolve() == destination.resolve():
        raise ValueError("Source and destination must differ")
    if hashlib.sha256(source.read_bytes()).hexdigest() != RELEASE_SHA256:
        raise ValueError("Unexpected Sable release SHA-256")
    with zipfile.ZipFile(source) as release:
        entries = release.infolist()
        names = {entry.filename for entry in entries}
        if len(names) != len(entries):
            raise ValueError("Duplicate Sable release ZIP entries")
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
                raise AssertionError("Sable release entry set changed")
            changed = {
                name for name in names if output.read(name) != release.read(name)
            }
            if changed != set(changes):
                raise AssertionError(f"Unexpected changed Sable payloads: {changed}")
    print("PASS: only the VoxelShapeMixin iterator map and private version changed")


if __name__ == "__main__":
    repack(Path(sys.argv[1]), Path(sys.argv[2]))
