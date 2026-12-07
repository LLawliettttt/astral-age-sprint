#!/usr/bin/env python3
"""Astral Age Sprint — make.fun entrypoint.

Stdlib only. Copies the 4x2 keyframe sheet (keyframes.jpg, in the repo
root) to $MAKEFUN_OUTPUT_DIR/entry.png (default /output/entry.png) and
prints the destination path.
"""

import os
import shutil
import sys

ENTRY_NAME = "keyframes.jpg"
OUTPUT_NAME = "entry.png"


def resolve_paths():
    """Return (source_path, destination_path) for the keyframe sheet."""
    repo_root = os.path.dirname(os.path.abspath(__file__))
    source = os.path.join(repo_root, ENTRY_NAME)
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    destination = os.path.join(out_dir, OUTPUT_NAME)
    return source, destination


def copy_keyframes(source, destination):
    """Copy the keyframe sheet to the output path, creating dirs as needed.

    Verifies the copy afterwards: the destination must exist, be
    non-empty, and match the source byte-for-byte in size.
    """
    if not os.path.isfile(source):
        raise FileNotFoundError(
            "keyframe sheet not found: %s (run generate_video.py first)" % source
        )
    source_size = os.path.getsize(source)
    if source_size == 0:
        raise ValueError("keyframe sheet is empty: %s" % source)
    out_dir = os.path.dirname(destination)
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)
    shutil.copyfile(source, destination)
    copied_size = os.path.getsize(destination)
    if copied_size != source_size:
        raise IOError(
            "copy incomplete: %s is %d bytes, expected %d"
            % (destination, copied_size, source_size)
        )
    return destination


def main():
    source, destination = resolve_paths()
    try:
        result = copy_keyframes(source, destination)
    except (FileNotFoundError, OSError) as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 1
    print(result)
    return 0


if __name__ == "__main__":
    sys.exit(main())
