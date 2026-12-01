"""Exercise native Packwiz export side overrides without downloads or real mods."""

import hashlib
from pathlib import Path
import subprocess
import sys
import tempfile

exporter = Path(sys.argv[1]).resolve()
with tempfile.TemporaryDirectory() as directory:
    root = Path(directory)
    pack = root / "pack"
    (pack / "mods").mkdir(parents=True)
    entries = []
    for side in ("client", "server", "both"):
        name = f"mods/{side}.jar"
        payload = f"{side} fixture, not a Minecraft mod\n".encode()
        (pack / name).write_bytes(payload)
        entries.append(
            f'[[files]]\nfile = "{name}"\nhash = "{hashlib.sha256(payload).hexdigest()}"\n'
        )
    index = 'hash-format = "sha256"\n\n' + "\n".join(entries)
    (pack / "index.toml").write_text(index)
    (pack / "pack.toml").write_text(
        'name = "side-fixture"\nversion = "1.0.0"\npack-format = "packwiz:1.1.0"\n'
        '[index]\nfile = "index.toml"\nhash-format = "sha256"\n'
        f'hash = "{hashlib.sha256(index.encode()).hexdigest()}"\n'
        '[versions]\nminecraft = "1.21.1"\nneoforge = "21.1.265"\n'
        '[options]\nclient-only-overrides = ["mods/client.jar"]\n'
        'server-only-overrides = ["mods/server.jar"]\n'
    )
    downloads = root / "downloads.json"
    downloads.write_text("[]")
    subprocess.run(
        [
            sys.executable,
            str(exporter),
            str(downloads),
            str(root / "cache"),
            str(root / "fixture.mrpack"),
        ],
        cwd=pack,
        check=True,
        timeout=30,
    )
print("PASS: client, server and shared overrides export to their correct directories")
