import importlib.util
import struct
import tempfile
import unittest
from pathlib import Path

spec = importlib.util.spec_from_file_location(
    "repack_jei", Path(__file__).with_name("repack-jei.py")
)
assert spec is not None and spec.loader is not None
repack = importlib.util.module_from_spec(spec)
spec.loader.exec_module(repack)


def utf8(text):
    return repack.utf8(text)


def class_file(code, lines=((21, 0), (22, 4), (23, 11))):
    # Pool: 1 Code, 2 <clinit>, 3 ()V, 4 LineNumberTable, then filler up to
    # CacheBuilder at 142 so the appended Methodref points at a real Class.
    pool = [utf8("Code"), utf8("<clinit>"), utf8("()V"), utf8("LineNumberTable")]
    pool += [utf8("x")] * (repack.CACHE_BUILDER - 1 - len(pool) - 1)
    pool += [utf8("com/google/common/cache/CacheBuilder")]
    pool += [b"\x07" + struct.pack(">H", repack.CACHE_BUILDER - 1)]
    assert len(pool) == repack.CACHE_BUILDER
    table = struct.pack(">H", len(lines)) + b"".join(
        struct.pack(">HH", start, line) for line, start in lines
    )
    sub = struct.pack(">HI", 4, len(table)) + table
    body = struct.pack(">HHI", 3, 0, len(code)) + code + b"\x00\x00" + b"\x00\x01" + sub
    method = struct.pack(">HHHH", 8, 2, 3, 1) + struct.pack(">HI", 1, len(body)) + body
    return (
        b"\xca\xfe\xba\xbe\x00\x00\x00\x41"
        + struct.pack(">H", len(pool) + 1)
        + b"".join(pool)
        + struct.pack(">HHH", 0x421, 1, 1)
        + b"\x00\x00\x00\x00"
        + b"\x00\x01"
        + method
        + b"\x00\x00"
    )


class JeiPatchTests(unittest.TestCase):
    def test_inserts_maximum_size_after_expire_after_access(self):
        original = class_file(repack.CLINIT)
        patched = repack.bound_cache(original)
        count = struct.unpack_from(">H", original, 8)[0]
        self.assertEqual(struct.unpack_from(">H", patched, 8)[0], count + 4)
        insert = b"\x11\x10\x00\x85\xb6" + struct.pack(">H", count + 3)
        expected = repack.CLINIT[: repack.INSERT_AT] + insert + repack.CLINIT[repack.INSERT_AT :]
        self.assertEqual(patched.count(expected), 1)
        self.assertIn(utf8("maximumSize"), patched)
        self.assertIn(
            b"\x0a" + struct.pack(">HH", repack.CACHE_BUILDER, count + 2), patched
        )
        pool = len(utf8("maximumSize")) + len(utf8("(J)Lcom/google/common/cache/CacheBuilder;")) + 5 + 5
        self.assertEqual(len(patched), len(original) + len(insert) + pool)

    def test_shifts_only_line_numbers_after_insertion(self):
        patched = repack.bound_cache(class_file(repack.CLINIT))
        table = struct.pack(">H", 3) + struct.pack(">HHHHHH", 0, 21, 4, 22, 11 + 7, 23)
        self.assertIn(table, patched)

    def test_unexpected_clinit_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "clinit"):
            repack.bound_cache(class_file(repack.CLINIT[:-1] + b"\x00"))

    def test_updates_private_version(self):
        changed = repack.replacements(
            class_file(repack.CLINIT), (repack.VERSION + " #mandatory\n").encode()
        )
        self.assertEqual(
            changed[repack.METADATA], (repack.PATCHED_VERSION + " #mandatory\n").encode()
        )

    def test_unexpected_version_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "version"):
            repack.replacements(class_file(repack.CLINIT), b'version="future"\n')

    def test_unpinned_release_is_rejected_without_writing_output(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "release.jar"
            destination = Path(directory) / "patched.jar"
            source.write_bytes(b"not the pinned release")
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                repack.repack(source, destination)
            self.assertFalse(destination.exists())


if __name__ == "__main__":
    unittest.main()
