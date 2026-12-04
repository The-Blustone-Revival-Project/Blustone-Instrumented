"""Read-only, hash-gated original ARM audit; requires the analysis capstone runtime.

Prints public code/symbol evidence only. No app/device or database access.
Addresses in output are ELF virtual addresses (Ghidra import adds 0x10000).
BL candidates in literal pools cannot be ruled out solely by this scan; unnamed
candidates remain explicitly unproven. Indirect calls are outside coverage.
"""
from __future__ import annotations
import argparse
import bisect
import hashlib
import json
import struct
from pathlib import Path
from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB

EXPECTED_SHA = "c4646ac3817b0008b6ea387fde9c8279fd439343ccc272acdc5883fab9d00eec"


def audit(path: Path) -> dict:
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != EXPECTED_SHA:
        raise ValueError("Refusing an unknown native library; original SHA256 required")
    if data[:6] != b"\x7fELF\x01\x01":
        raise ValueError("Expected little-endian ELF32")
    shoff = struct.unpack_from("<I", data, 32)[0]
    shsize, shcount = struct.unpack_from("<HH", data, 46)
    sections = [struct.unpack_from("<10I", data, shoff + i * shsize) for i in range(shcount)]
    functions = {}
    for section in sections:
        if section[1] not in (2, 11):
            continue
        strings_section = sections[section[6]]
        names = data[strings_section[4]:strings_section[4] + strings_section[5]]
        for offset in range(section[4], section[4] + section[5], section[9]):
            ni, value, size, info, _, defined = struct.unpack_from("<IIIBBH", data, offset)
            if defined and info & 15 == 2:
                name = names[ni:names.find(b"\0", ni)].decode("utf-8", errors="replace")
                functions[value & ~1] = {"address": value & ~1, "size": size, "name": name}
    starts = sorted(functions)
    targets = {0x784c90, 0x108a738, 0x108a824, 0x1089194, 0xaef470, 0xaef2a4}
    calls = []
    # SHF_EXECINSTR: VA/file mapping comes from the section, not a guessed base.
    for section in sections:
        if not section[2] & 4:
            continue
        for offset in range(section[4], section[4] + section[5] - 3, 2):
            h1, h2 = struct.unpack_from("<HH", data, offset)
            if h1 & 0xf800 != 0xf000 or h2 & 0xd000 != 0xd000:
                continue
            sign, j1, j2 = (h1 >> 10) & 1, (h2 >> 13) & 1, (h2 >> 11) & 1
            delta = (sign << 24) | ((1 ^ (j1 ^ sign)) << 23) | ((1 ^ (j2 ^ sign)) << 22) | ((h1 & 1023) << 12) | ((h2 & 2047) << 1)
            if sign:
                delta -= 1 << 25
            address = section[3] + offset - section[4]
            target = address + 4 + delta
            if target not in targets:
                continue
            index = bisect.bisect_right(starts, address) - 1
            owner = functions[starts[index]] if index >= 0 else None
            if owner and address >= owner["address"] + owner["size"]:
                owner = None
            calls.append({"call": hex(address), "target": hex(target), "symbol_owner": owner["name"] if owner else None})
    decoder = Cs(CS_ARCH_ARM, CS_MODE_THUMB)
    blocks = []
    for address, length in ((0xe6f7fc, 0x46), (0x108a738, 0x38), (0x108eb9e, 0x1c), (0x10887f6, 0x1c)):
        section = next(s for s in sections if s[2] & 4 and s[3] <= address < s[3] + s[5])
        offset = section[4] + address - section[3]
        instructions = [{"address": hex(i.address), "instruction": i.mnemonic + " " + i.op_str} for i in decoder.disasm(data[offset:offset+length], address)]
        blocks.append({"address": hex(address), "instructions": instructions})
    literals = []
    for offset, expected in ((0x1d7adfd, b"!pLink->m_sAreaID.empty()"), (0x1d83f1e, b"/cur-area-id"), (0x1d83f2b, b"/cur-stage-id")):
        actual = data[offset:data.index(b"\0", offset)]
        assert actual == expected
        literals.append({"file_offset": hex(offset), "value": actual.decode("ascii")})
    assert functions[0x1bc4ff8]["name"] == "_ZNSt6__ndk19to_stringEi"
    assert any(c["call"] == "0xe6f83e" and c["target"] == "0x108a738" for c in calls)
    return {"original_sha256": EXPECTED_SHA, "address_convention": "ELF VA; Ghidra = VA + 0x10000", "coverage": "Aligned Thumb direct-BL candidates in executable sections; no indirect-call or dynamic attribution proof", "public_literals": literals, "functions": [functions[a] for a in sorted(targets | {0x1bc4ff8})], "call_candidates": calls, "code_blocks": blocks}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("library", type=Path)
    args = parser.parse_args()
    print(json.dumps(audit(args.library), indent=2))


if __name__ == "__main__":
    main()
