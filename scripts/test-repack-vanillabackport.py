import importlib.util
import tempfile
import unittest
from pathlib import Path

spec = importlib.util.spec_from_file_location(
    "repack_vanillabackport", Path(__file__).with_name("repack-vanillabackport.py")
)
assert spec is not None and spec.loader is not None
repack = importlib.util.module_from_spec(spec)
spec.loader.exec_module(repack)


class VanillaBackportPatchTests(unittest.TestCase):
    def test_replaces_only_cached_tint_call_site_and_updates_version(self):
        class_bytes = b"\xca\xfe\xba\xbe" + repack.CACHED_TINT + b"\x00\x01"
        metadata = (
            "[[mods]]\n    " + repack.VERSION + '\n    versionRange = "[21.1,)"\n'
        ).encode()
        changed = repack.replacements(class_bytes, metadata)
        self.assertEqual(
            changed[repack.CLASS],
            b"\xca\xfe\xba\xbe" + repack.DIRECT_TINT + b"\x00\x01",
        )
        self.assertEqual(len(changed[repack.CLASS]), len(class_bytes))
        self.assertEqual(
            changed[repack.METADATA],
            metadata.replace(repack.VERSION.encode(), repack.PATCHED_VERSION.encode()),
        )

    def test_direct_tint_ends_in_return_after_leading_nops(self):
        self.assertTrue(repack.DIRECT_TINT.startswith(bytes(9)))
        self.assertTrue(repack.DIRECT_TINT.endswith(b"\xac"))
        self.assertEqual(repack.DIRECT_TINT.count(b"\xac"), 1)

    def test_missing_or_duplicate_call_site_is_rejected(self):
        for class_bytes in [b"", repack.CACHED_TINT * 2]:
            with self.subTest(class_bytes=class_bytes), self.assertRaisesRegex(
                ValueError, "exactly one"
            ):
                repack.replacements(class_bytes, repack.VERSION.encode())

    def test_unexpected_version_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "version"):
            repack.replacements(repack.CACHED_TINT, b'version = "future"\n')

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
