"""Project a generated Packwiz tree for the native client updater."""

import hashlib
import json
from pathlib import Path
import re
import sys
import tomllib


def project(root):
    root = root.resolve()
    pack_path = root / "pack.toml"
    original = pack_path.read_text()
    pack = tomllib.loads(original)
    excluded = set(pack.get("options", {}).get("server-only-overrides", []))
    if not excluded:
        return
    if excluded & set(pack["options"].get("client-only-overrides", [])):
        raise ValueError("Conflicting override sides")

    index_path = root / pack["index"]["file"]
    index = tomllib.loads(index_path.read_text())
    entries = {entry["file"]: entry for entry in index["files"]}
    if len(entries) != len(index["files"]):
        raise ValueError("Duplicate index paths")
    payloads = []
    for name in sorted(excluded):
        path = root / name
        if (
            Path(name).is_absolute()
            or any(part in ("", ".", "..") for part in name.split("/"))
            or not path.resolve().is_relative_to(root)
            or path.is_symlink()
        ):
            raise ValueError(f"Unsafe override path: {name}")
        if name not in entries or entries[name].get("metafile", False):
            raise ValueError(f"Expected an indexed raw override: {name}")
        if not path.is_file():
            raise ValueError(f"Missing override payload: {name}")
        payloads.append(path)

    projected = index | {
        "files": [entry for entry in index["files"] if entry["file"] not in excluded]
    }

    def assignments(values):
        return "\n".join(
            f"{key} = {json.dumps(value)}" for key, value in sorted(values.items())
        )

    index_text = assignments(
        {key: value for key, value in projected.items() if key != "files"}
    )
    index_text += (
        "\n\n"
        + "\n\n".join(
            "[[files]]\n" + assignments(entry) for entry in projected["files"]
        )
        + "\n"
    )
    digest = hashlib.sha256(index_text.encode()).hexdigest()
    if original.count(pack["index"]["hash"]) != 1:
        raise ValueError("Expected one index hash in pack.toml")
    pack_text = original.replace(pack["index"]["hash"], digest)
    pack_text, count = re.subn(
        r"(?m)^server-only-overrides[ \t]*=.*$",
        "server-only-overrides = []",
        pack_text,
    )
    expected = pack | {
        "index": pack["index"] | {"hash": digest},
        "options": pack["options"] | {"server-only-overrides": []},
    }
    if count != 1 or tomllib.loads(pack_text) != expected:
        raise ValueError("Unexpected server-only override assignment")
    if tomllib.loads(index_text) != projected:
        raise ValueError("Projected index did not round-trip")

    # Only call this on the disposable tree copied by client-update-source.nix.
    # All validation precedes deletion; the original full graph is untouched.
    for path in payloads:
        path.unlink()
    index_path.write_text(index_text)
    pack_path.write_text(pack_text)


if __name__ == "__main__":
    project(Path(sys.argv[1]))
