"""Pack or restore an explicit list of Atlas data files from the checkout root.

Use a UTF-8 paths file with one data/... path per line. Transfer the resulting
ZIP with the matching trusted JSON manifest. Restore stages missing files on
the target volume and requires space for their uncompressed contents.
"""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import tempfile
from zipfile import BadZipFile, ZIP_DEFLATED, ZipFile, ZipInfo
import zlib


def data_path(name):
    if (
        not isinstance(name, str)
        or not name.startswith("data/")
        or re.search(r"[:\\\x00-\x1f]", name)
        or any(part in {"", ".", ".."} for part in name.split("/"))
    ):
        raise ValueError(f"Invalid data path {name!r}")
    path = Path(name)
    if path.is_symlink() or any(parent.is_symlink() for parent in path.parents):
        raise ValueError(f"Linked data path {name}")
    if path.exists() and not path.is_file():
        raise ValueError(f"Expected regular file at path {name}")
    return path


def transfer(stream, out=None):
    digest = hashlib.sha256()
    size = 0
    while chunk := stream.read(1024 * 1024):
        digest.update(chunk)
        size += len(chunk)
        if out is not None:
            out.write(chunk)
    return {"size": size, "sha256": digest.hexdigest()}


def load_manifest(path):
    manifest = json.loads(path.read_text(encoding="utf-8"))
    rows = manifest.get("files") if isinstance(manifest, dict) else None
    if not isinstance(rows, list) or not rows:
        raise ValueError("Expected a non-empty files list in manifest")
    files = {}
    for row in rows:
        if (
            not isinstance(row, dict)
            or set(row) != {"path", "size", "sha256"}
            or type(row["size"]) is not int
            or row["size"] < 0
            or not isinstance(row["sha256"], str)
            or not re.fullmatch("[0-9a-f]{64}", row["sha256"])
        ):
            raise ValueError("Invalid manifest entry")
        name = row.pop("path")
        data_path(name)
        if name in files:
            raise ValueError(f"Duplicate manifest path {name}")
        files[name] = row
    return files


def check(files, allow_missing=False):
    missing = []
    for name, expected in files.items():
        path = data_path(name)
        if allow_missing and not path.exists():
            missing.append(name)
            continue
        with path.open("rb") as stream:
            if transfer(stream) != expected:
                raise ValueError(f"Content differs at {name}")
    return missing


def verify_archive(archive, files, stage=None, missing=()):
    with ZipFile(archive) as source:
        if (
            len(source.infolist()) != len(files)
            or set(source.namelist()) != files.keys()
        ):
            raise ValueError("ZIP archive entries differ from the manifest")
        for info in source.infolist():
            name = info.filename
            expected = files[name]
            if (
                info.orig_filename != name
                or info.file_size != expected["size"]
                or stat.S_IFMT(info.external_attr >> 16) not in (0, stat.S_IFREG)
            ):
                raise ValueError(f"Invalid archive entry {name}")
            with source.open(info) as stream:
                if name in missing:
                    path = stage / name
                    path.parent.mkdir(parents=True, exist_ok=True)
                    with path.open("xb") as out:
                        actual = transfer(stream, out)
                else:
                    actual = transfer(stream)
            if actual != expected:
                raise ValueError(f"Digest mismatch in archive for {name}")


def pack(paths, output, manifest):
    for path in (output, manifest):
        if path.exists() or path.is_symlink():
            raise ValueError(f"Output already exists at {path}")
    if output.resolve() == manifest.resolve():
        raise ValueError("Choose different output and manifest paths")
    names = paths.read_text(encoding="utf-8").splitlines()
    if not names or len(set(names)) != len(names):
        raise ValueError("Expected a non-empty list of unique paths")
    files = {}
    with (
        tempfile.TemporaryDirectory(dir=output.parent) as tmp,
        tempfile.TemporaryDirectory(dir=manifest.parent) as metadata,
    ):
        archive = Path(tmp) / "data.zip"
        index = Path(metadata) / "manifest.json"
        with ZipFile(archive, "x") as target:
            for name in sorted(names):
                info = ZipInfo(name)
                info.compress_type = ZIP_DEFLATED
                with (
                    data_path(name).open("rb") as stream,
                    target.open(info, "w", force_zip64=True) as out,
                ):
                    files[name] = transfer(stream, out)
        verify_archive(archive, files)
        rows = [dict(path=name, **meta) for name, meta in files.items()]
        index.write_text(
            json.dumps({"files": rows}, indent=2) + "\n", encoding="utf-8", newline="\n"
        )
        # Linking fails if a file appeared after the initial existence check.
        os.link(archive, output)
        os.link(index, manifest)
    return files


def restore(archive, files):
    missing = set(check(files, allow_missing=True))
    with tempfile.TemporaryDirectory(dir=".") as tmp:
        stage = Path(tmp)
        verify_archive(archive, files, stage, missing)
        for name in sorted(missing):
            path = data_path(name)
            path.parent.mkdir(parents=True, exist_ok=True)
            os.link(stage / name, path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for command in ("pack", "restore", "check"):
        sub = commands.add_parser(command)
        sub.add_argument("--manifest", type=Path, required=True)
        if command == "pack":
            sub.add_argument("--paths", type=Path, required=True)
            sub.add_argument("--output", type=Path, required=True)
        elif command == "restore":
            sub.add_argument("--archive", type=Path, required=True)
    args = parser.parse_args()
    try:
        if args.command == "pack":
            files = pack(args.paths, args.output, args.manifest)
        else:
            files = load_manifest(args.manifest)
            if args.command == "restore":
                restore(args.archive, files)
            else:
                check(files)
    except (
        OSError,
        ValueError,
        BadZipFile,
        RuntimeError,
        EOFError,
        zlib.error,
    ) as error:
        parser.exit(1, f"{args.command} failed: {error}\n")
    print(f"{args.command} verified {len(files)} files")


if __name__ == "__main__":
    main()
