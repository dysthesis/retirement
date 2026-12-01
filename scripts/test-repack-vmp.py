import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

spec = importlib.util.spec_from_file_location(
    "repack_vmp", Path(__file__).with_name("repack-vmp.py")
)
assert spec is not None and spec.loader is not None
repack_vmp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(repack_vmp)


class VmpPatchTests(unittest.TestCase):
    def test_removes_only_faulty_mixin_and_updates_version(self):
        config = {
            "required": True,
            "mixins": ["keep.before", repack_vmp.MIXIN, "keep.after"],
            "client": ["keep.client"],
        }
        metadata = (repack_vmp.VERSION + '\nlicense="MIT"\n').encode()
        changed = repack_vmp.replacements(json.dumps(config).encode(), metadata)
        self.assertEqual(
            changed[repack_vmp.CONFIG],
            (
                json.dumps(config | {"mixins": ["keep.before", "keep.after"]}, indent=2)
                + "\n"
            ).encode(),
        )
        self.assertEqual(
            changed[repack_vmp.METADATA],
            metadata.replace(
                repack_vmp.VERSION.encode(), repack_vmp.PATCHED_VERSION.encode()
            ),
        )

    def test_missing_or_duplicate_mixin_is_rejected(self):
        for mixins in [[], [repack_vmp.MIXIN, repack_vmp.MIXIN]]:
            with self.subTest(mixins=mixins), self.assertRaisesRegex(
                ValueError, "exactly one"
            ):
                repack_vmp.replacements(
                    json.dumps({"mixins": mixins}).encode(),
                    repack_vmp.VERSION.encode(),
                )

    def test_unexpected_version_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "version"):
            repack_vmp.replacements(
                json.dumps({"mixins": [repack_vmp.MIXIN]}).encode(),
                b'version="future"\n',
            )

    def test_unpinned_release_is_rejected_without_writing_output(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "release.jar"
            destination = Path(directory) / "patched.jar"
            source.write_bytes(b"not the pinned release")
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                repack_vmp.repack(source, destination)
            self.assertFalse(destination.exists())


if __name__ == "__main__":
    unittest.main()
