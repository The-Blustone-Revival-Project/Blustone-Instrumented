#!/usr/bin/env python3
"""Hide unused Fight Club podium slots in a disposable copy of a UI seed."""

import argparse
from pathlib import Path
import re
import shutil


PODIUM_TAG = re.compile(rb'<btn9spr name="(CELL[012])"[^>]*>')


def hide_podium_slots(xml: bytes) -> bytes:
    slots = PODIUM_TAG.findall(xml)
    if sorted(slots) != [b"CELL0", b"CELL1", b"CELL2"]:
        raise ValueError("Expected exactly the three Fight Club podium buttons")

    def hide(match: re.Match[bytes]) -> bytes:
        tag = match.group()
        if b"visible=" in tag:
            raise ValueError("Podium button already declares visibility")
        return tag[:-1] + b' visible="f">'

    return PODIUM_TAG.sub(hide, xml)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--dest", type=Path, required=True)
    args = parser.parse_args()

    import plyvel

    source, dest = args.source.resolve(), args.dest.resolve()
    if not source.is_dir() or source in dest.parents or dest.exists():
        parser.error("Use an existing offline seed and a new destination outside it")
    shutil.copytree(source, dest)
    with plyvel.DB(str(dest), create_if_missing=False) as db:
        updates = {
            key: hide_podium_slots(value)
            for key, value in db.iterator()
            if key.endswith(b"/BATTLE/BT_RANK_CELL")
        }
        if not updates:
            raise ValueError("No Fight Club rank-cell records found")
        with db.write_batch(transaction=True, sync=True) as batch:
            for key, value in updates.items():
                batch.put(key, value)
    print(f"Updated {len(updates)} podium layouts in {dest}")


if __name__ == "__main__":
    main()
