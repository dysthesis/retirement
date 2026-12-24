import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

spec = importlib.util.spec_from_file_location(
    "repack_weatherglass", Path(__file__).with_name("repack-weatherglass.py")
)
assert spec is not None and spec.loader is not None
repack = importlib.util.module_from_spec(spec)
spec.loader.exec_module(repack)


class WeatherGlassPatchTests(unittest.TestCase):
    def test_removes_only_weather_behind_mixin_and_updates_version(self):
        config = {
            "required": True,
            "client": ["keep.before", repack.MIXIN, "keep.after"],
        }
        metadata = (repack.VERSION + '\nlicense = "PolyForm-Shield-1.0.0"\n').encode()
        changed = repack.replacements(json.dumps(config).encode(), metadata)
        self.assertEqual(
            changed[repack.CONFIG],
            (
                json.dumps(config | {"client": ["keep.before", "keep.after"]}, indent=2)
                + "\n"
            ).encode(),
        )
        self.assertEqual(
            changed[repack.METADATA],
            metadata.replace(repack.VERSION.encode(), repack.PATCHED_VERSION.encode()),
        )

    def test_missing_or_duplicate_mixin_is_rejected(self):
        for mixins in [[], [repack.MIXIN, repack.MIXIN]]:
            with self.subTest(mixins=mixins), self.assertRaisesRegex(
                ValueError, "exactly one"
            ):
                repack.replacements(
                    json.dumps({"client": mixins}).encode(), repack.VERSION.encode()
                )

    def test_unexpected_version_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "version"):
            repack.replacements(
                json.dumps({"client": [repack.MIXIN]}).encode(), b'version = "future"\n'
            )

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
