import importlib.util
import struct
import tempfile
import unittest
from pathlib import Path

spec = importlib.util.spec_from_file_location(
    "repack_sable", Path(__file__).with_name("repack-sable.py")
)
assert spec is not None and spec.loader is not None
repack = importlib.util.module_from_spec(spec)
spec.loader.exec_module(repack)


def code_length(attribute):
    return struct.unpack(">I", attribute[10:14])[0]


class SablePatchTests(unittest.TestCase):
    def test_original_code_attributes_round_trip(self):
        # Built from the decompiled layout; sizes match javap of 2.0.6.
        self.assertEqual(len(repack.CTOR), 6 + 62)
        self.assertEqual(len(repack.ALL_BOXES), 6 + 293)
        self.assertEqual(code_length(repack.ALL_BOXES), 129)

    def test_lazy_init_is_inserted_after_thread_id(self):
        code = repack.LAZY_ALL_BOXES_CODE
        self.assertEqual(len(code), 129 + repack.SHIFT)
        self.assertEqual(code[: repack.INSERT_AT], repack.ALL_BOXES_CODE[:11])
        self.assertEqual(code[10], 0x41)  # lstore_2
        self.assertEqual(code[11:29], repack.LAZY_INIT)
        self.assertEqual(code[29:], repack.ALL_BOXES_CODE[11:])
        self.assertEqual(code_length(repack.LAZY_ALL_BOXES), len(code))

    def test_constructor_no_longer_allocates(self):
        self.assertNotIn(b"\xbb\x00\x07", repack.LAZY_CTOR_CODE)
        self.assertEqual(code_length(repack.LAZY_CTOR), 5)

    def test_replaces_only_the_three_sites(self):
        class_bytes = (
            b"\xca\xfe\xba\xbe"
            + repack.FINAL_FIELD
            + repack.CTOR
            + repack.ALL_BOXES
        )
        self.assertEqual(
            repack.patch_class(class_bytes),
            b"\xca\xfe\xba\xbe"
            + repack.PLAIN_FIELD
            + repack.LAZY_CTOR
            + repack.LAZY_ALL_BOXES,
        )

    def test_missing_or_duplicate_site_is_rejected(self):
        for class_bytes in [repack.CTOR, repack.FINAL_FIELD + repack.CTOR * 2]:
            with self.subTest(class_bytes=class_bytes), self.assertRaisesRegex(
                ValueError, "exactly one"
            ):
                repack.patch_class(class_bytes + repack.ALL_BOXES)

    def test_unexpected_class_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "class bytes"):
            repack.replacements(repack.CTOR, repack.VERSION.encode())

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
