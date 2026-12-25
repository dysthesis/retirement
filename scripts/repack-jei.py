#!/usr/bin/env python3
"""Bound JEI's static TypedItemStack ItemStack cache.

TypedItemStack.CACHE is a Guava LoadingCache with expireAfterAccess(1s) and
concurrencyLevel(1). Guava expires entries only during later cache operations,
so after the ingredient index is built ~143k ItemStacks stay reachable until
JEI is next used. Adding maximumSize(4096) makes Guava evict on every write,
so the build leaves at most 4096 entries; the 1 s expiry is kept. Only cached
copies are dropped; a miss rebuilds the same stack via createItemStackUncached.

The patch appends four constant pool entries (maximumSize Methodref) and
inserts `sipush 4096; i2l; invokevirtual maximumSize` after expireAfterAccess
in <clinit>. <clinit> has no branches, exception handlers or StackMapTable;
LineNumberTable offsets after the insertion point shift by its length.
"""

import hashlib
import struct
import sys
import zipfile
from pathlib import Path

RELEASE_SHA256 = "1439b5ad3fa10b6364e3a7dfbfceebbd4b6416110a78349a72723078c6ef05d0"
CLASS = "mezz/jei/common/ingredients/itemStacks/TypedItemStack.class"
CACHE_BUILDER = 142  # Class com/google/common/cache/CacheBuilder
# newBuilder; lconst_1; Duration.ofSeconds; expireAfterAccess | iconst_1;
# concurrencyLevel; new TypedItemStack$1; dup; <init>; build; putstatic CACHE; return
CLINIT = bytes.fromhex(
    "b80092" "0a" "b80098" "b6009c" "04" "b600a0" "bb000a" "59" "b700a1" "b600a5" "b30053" "b1"
)
INSERT_AT = 10
CACHE_SIZE = 4096
METADATA = "META-INF/neoforge.mods.toml"
VERSION = 'version="19.52.0.424"'
PATCHED_VERSION = 'version="19.52.0.424+retirement.1"'

# Bytes after the tag for fixed-size constant pool entries; Utf8 is variable.
CP_SIZES = {3: 4, 4: 4, 5: 8, 6: 8, 7: 2, 8: 2, 9: 4, 10: 4, 11: 4, 12: 4, 15: 3, 16: 2, 17: 4, 18: 4, 19: 2, 20: 2}


def utf8(text):
    data = text.encode()
    return b"\x01" + struct.pack(">H", len(data)) + data


def bound_cache(class_bytes):
    if class_bytes[:4] != b"\xca\xfe\xba\xbe":
        raise ValueError("Not a class file")
    (count,) = struct.unpack_from(">H", class_bytes, 8)
    names = {}
    pos, index = 10, 1
    while index < count:
        tag = class_bytes[pos]
        if tag == 1:
            (length,) = struct.unpack_from(">H", class_bytes, pos + 1)
            names[index] = class_bytes[pos + 3 : pos + 3 + length].decode()
            pos += 3 + length
        elif tag in CP_SIZES:
            pos += 1 + CP_SIZES[tag]
        else:
            raise ValueError(f"Unknown constant pool tag {tag}")
        index += 2 if tag in (5, 6) else 1
    cp_end = pos
    method_ref = count + 3
    appended = (
        utf8("maximumSize")
        + utf8("(J)Lcom/google/common/cache/CacheBuilder;")
        + b"\x0c" + struct.pack(">HH", count, count + 1)
        + b"\x0a" + struct.pack(">HH", CACHE_BUILDER, count + 2)
    )
    insert = b"\x11" + struct.pack(">H", CACHE_SIZE) + b"\x85" + b"\xb6" + struct.pack(">H", method_ref)

    def skip_attributes(pos):
        (attributes,) = struct.unpack_from(">H", class_bytes, pos)
        pos += 2
        for _ in range(attributes):
            (length,) = struct.unpack_from(">I", class_bytes, pos + 2)
            pos += 6 + length
        return pos

    pos = cp_end + 6
    (interfaces,) = struct.unpack_from(">H", class_bytes, pos)
    pos += 2 + 2 * interfaces
    (fields,) = struct.unpack_from(">H", class_bytes, pos)
    pos += 2
    for _ in range(fields):
        pos = skip_attributes(pos + 6)
    (methods,) = struct.unpack_from(">H", class_bytes, pos)
    pos += 2
    code_at = None
    for _ in range(methods):
        name, descriptor = struct.unpack_from(">HH", class_bytes, pos + 2)
        attributes_at = pos + 6
        pos = skip_attributes(attributes_at)
        if names.get(name) != "<clinit>" or names.get(descriptor) != "()V":
            continue
        (attributes,) = struct.unpack_from(">H", class_bytes, attributes_at)
        at = attributes_at + 2
        for _ in range(attributes):
            attr_name, length = struct.unpack_from(">HI", class_bytes, at)
            if names.get(attr_name) == "Code":
                if code_at is not None:
                    raise ValueError("Duplicate <clinit> Code attribute")
                code_at = at
            at += 6 + length
    if code_at is None:
        raise ValueError("Expected a <clinit> Code attribute")

    attr_name, attr_length, max_stack, max_locals, code_length = struct.unpack_from(">HIHHI", class_bytes, code_at)
    code_start = code_at + 14
    code = class_bytes[code_start : code_start + code_length]
    if code != CLINIT or max_stack < 3:
        raise ValueError("Unexpected TypedItemStack.<clinit> bytecode")
    at = code_start + code_length
    (exceptions,) = struct.unpack_from(">H", class_bytes, at)
    if exceptions:
        raise ValueError("Unexpected <clinit> exception table")
    (sub_count,) = struct.unpack_from(">H", class_bytes, at + 2)
    at += 4
    subs = b""
    for _ in range(sub_count):
        sub_name, sub_length = struct.unpack_from(">HI", class_bytes, at)
        body = class_bytes[at + 6 : at + 6 + sub_length]
        if names.get(sub_name) == "LineNumberTable":
            (lines,) = struct.unpack_from(">H", body, 0)
            shifted = bytearray(body)
            for line in range(lines):
                (start,) = struct.unpack_from(">H", body, 2 + 4 * line)
                if start >= INSERT_AT:
                    struct.pack_into(">H", shifted, 2 + 4 * line, start + len(insert))
            body = bytes(shifted)
        else:
            raise ValueError(f"Unexpected <clinit> Code attribute {names.get(sub_name)}")
        subs += struct.pack(">HI", sub_name, len(body)) + body
        at += 6 + sub_length
    if at != code_at + 6 + attr_length:
        raise ValueError("Malformed <clinit> Code attribute")

    new_code = code[:INSERT_AT] + insert + code[INSERT_AT:]
    new_attr = (
        struct.pack(">HHI", max_stack, max_locals, len(new_code))
        + new_code
        + b"\x00\x00"
        + struct.pack(">H", sub_count)
        + subs
    )
    return (
        class_bytes[:8]
        + struct.pack(">H", count + 4)
        + class_bytes[10:cp_end]
        + appended
        + class_bytes[cp_end:code_at]
        + struct.pack(">HI", attr_name, len(new_attr))
        + new_attr
        + class_bytes[code_at + 6 + attr_length :]
    )


def replacements(class_bytes, metadata_bytes):
    metadata = metadata_bytes.decode()
    if metadata.count(VERSION) != 1:
        raise ValueError("Unexpected JEI release version")
    return {
        CLASS: bound_cache(class_bytes),
        METADATA: metadata.replace(VERSION, PATCHED_VERSION).encode(),
    }


def repack(source, destination):
    if source.resolve() == destination.resolve():
        raise ValueError("Source and destination must differ")
    if hashlib.sha256(source.read_bytes()).hexdigest() != RELEASE_SHA256:
        raise ValueError("Unexpected JEI release SHA-256")
    with zipfile.ZipFile(source) as release:
        entries = release.infolist()
        names = {entry.filename for entry in entries}
        if len(names) != len(entries):
            raise ValueError("Duplicate JEI release ZIP entries")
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
                raise AssertionError("JEI release entry set changed")
            changed = {name for name in names if output.read(name) != release.read(name)}
            if changed != set(changes):
                raise AssertionError(f"Unexpected changed JEI payloads: {changed}")
    print("PASS: only the TypedItemStack cache bound and private version changed")


if __name__ == "__main__":
    repack(Path(sys.argv[1]), Path(sys.argv[2]))
