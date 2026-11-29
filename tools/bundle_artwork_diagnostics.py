"""Zip only the known text reports for one artwork capture."""

import argparse
import re
import zipfile
from pathlib import Path


def bundle(directory, label, output):
    if not re.fullmatch(r"M1A1-mod010-v2-(standard|enhanced)-(all|hull|turret|tracks|left_track|right_track)", label):
        raise ValueError("Invalid artwork capture label")
    files = []
    for suffix in ("-capture.log", "-summary.json", "-summary.txt"):
        path = directory / (label + suffix)
        if path.is_file() and not path.is_symlink():
            if path.stat().st_size > 2 * 1024 * 1024:
                raise ValueError(f"Report exceeds diagnostic size budget: {path.name}")
            files.append((path.name, path.read_text()))
    if not files:
        raise ValueError("No matching text reports found")
    with zipfile.ZipFile(output, "x", zipfile.ZIP_DEFLATED) as archive:
        for name, text in files:
            archive.writestr(name, text)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("label")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    bundle(args.directory, args.label, args.output)
    print(args.output)


if __name__ == "__main__":
    main()
