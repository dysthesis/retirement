import hashlib
import importlib.util
from pathlib import Path
import tempfile
import tomllib
import unittest

spec = importlib.util.spec_from_file_location(
    "client_update", Path(__file__).with_name("client-update-source.py")
)
assert spec is not None and spec.loader is not None
client_update = importlib.util.module_from_spec(spec)
spec.loader.exec_module(client_update)


def fixture(root, excluded='["mods/server.jar"]', client='["mods/client.jar"]'):
    (root / "mods").mkdir()
    files = {
        "mods/client.jar": b"client fixture",
        "mods/server.jar": b"server fixture",
        "mods/remote.pw.toml": b'side = "server"\nfilename = "remote.jar"\n',
    }
    entries = []
    for name, data in files.items():
        (root / name).write_bytes(data)
        entries.append(
            f'[[files]]\nfile = "{name}"\nhash = "{hashlib.sha256(data).hexdigest()}"\n'
            + ("metafile = true\n" if name.endswith(".pw.toml") else "")
        )
    index = 'hash-format = "sha256"\n\n' + "\n".join(entries)
    (root / "index.toml").write_text(index)
    (root / "pack.toml").write_text(
        'name = "fixture"\n[index]\nfile = "index.toml"\nhash-format = "sha256"\n'
        f'hash = "{hashlib.sha256(index.encode()).hexdigest()}"\n'
        f"[options]\nserver-only-overrides = {excluded}\nclient-only-overrides = {client}\n"
    )
    return files


class ClientUpdateTests(unittest.TestCase):
    def test_omits_only_raw_server_payload_and_refreshes_hash_chain(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            files = fixture(root)
            client_update.project(root)
            pack = tomllib.loads((root / "pack.toml").read_text())
            index_bytes = (root / "index.toml").read_bytes()
            index = tomllib.loads(index_bytes.decode())
            self.assertEqual(
                hashlib.sha256(index_bytes).hexdigest(), pack["index"]["hash"]
            )
            self.assertEqual(pack["options"]["server-only-overrides"], [])
            self.assertEqual(
                pack["options"]["client-only-overrides"], ["mods/client.jar"]
            )
            self.assertEqual(
                {entry["file"] for entry in index["files"]},
                set(files) - {"mods/server.jar"},
            )
            self.assertFalse((root / "mods/server.jar").exists())
            for name in ("mods/client.jar", "mods/remote.pw.toml"):
                self.assertEqual((root / name).read_bytes(), files[name])

    def test_no_server_overrides_is_byte_identical(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            fixture(root, excluded="[]")
            before = {
                str(p.relative_to(root)): p.read_bytes()
                for p in root.rglob("*")
                if p.is_file()
            }
            client_update.project(root)
            self.assertEqual(
                {
                    str(p.relative_to(root)): p.read_bytes()
                    for p in root.rglob("*")
                    if p.is_file()
                },
                before,
            )

    def test_invalid_scope_is_rejected_before_any_payload_is_removed(self):
        for excluded in [
            '["mods/remote.pw.toml"]',
            '["../outside.jar"]',
            '["missing.jar"]',
        ]:
            with self.subTest(
                excluded=excluded
            ), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                fixture(root, excluded=excluded)
                before = (root / "pack.toml").read_bytes()
                with self.assertRaises(ValueError):
                    client_update.project(root)
                self.assertTrue((root / "mods/server.jar").exists())
                self.assertEqual((root / "pack.toml").read_bytes(), before)

    def test_conflicting_sides_are_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            fixture(root, client='["mods/server.jar"]')
            with self.assertRaisesRegex(ValueError, "Conflicting"):
                client_update.project(root)
            self.assertTrue((root / "mods/server.jar").exists())


if __name__ == "__main__":
    unittest.main()
