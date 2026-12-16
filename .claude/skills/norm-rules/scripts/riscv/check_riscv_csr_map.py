#!/usr/bin/env python3
# Copyright 2026 Eclipse Foundation
#
# This repository and the accompanying materials are made available under
# the terms of the Eclipse Public License 2.0 which accompanies this
# distribution, and is available at https://www.eclipse.org/legal/epl-2.0/
#
# AI Disclosure: This repository was largely AI-generated. The AI-generated
# portions are made available under CC0-1.0 and not subject to the
# repository's licence. The human contributor has reviewed and verified
# that the content is correct.
#
# SPDX-License-Identifier: EPL-2.0 AND CC0-1.0
# Assisted-by: Anthropic CLAUDE
"""Check every CSR listing row in csrs.adoc against the CSR address-mapping convention.

Usage: check_riscv_csr_map.py <path/to/csrs.adoc> [<report-file>]

Checks:
  - the address-range table (csrrwpriv) itself: column bits agree with the range, ranges cover
    0x000-0xFFF exactly once, and csr[11:10]=11 ranges (and only those) are read-only;
  - each listing row (ucsrnames, scsrnames, hcsrnames, mcsrnames):
      * csr[11:10] agrees with RW/RO in the Privilege column;
      * csr[9:8] agrees with the privilege letter (U=00, S=01, H=10, M=11, D=11 in 0x7B0-0x7BF);
      * the address falls in a standard (not custom) range of the same privilege and access;
      * the row is in the table for its privilege level;
      * no address or name appears twice;
  - each {vertical-ellipsis} run: the rows either side share a name stem, the address step equals
    the number step, and both ends fall in the same address range.
Exits 1 if any check fails.
"""
import re
import sys
from pathlib import Path

LEVEL_BITS = {"U": 0b00, "S": 0b01, "H": 0b10, "M": 0b11, "D": 0b11}
TABLE_LEVELS = {"ucsrnames": {"U"}, "scsrnames": {"S"}, "hcsrnames": {"H"}, "mcsrnames": {"M", "D"}}
GROUP_LEVEL = {"Unprivileged": "U", "Supervisor": "S", "Hypervisor": "H", "Machine": "M"}

RANGE_ROW_RX = re.compile(
    r"^\|\s*m?`([01]{2})`\s*\|\s*m?`([01]{2})`\s*\|\s*m?`([01X]{4})`\s*2\+m?\|\s*"
    r"`(0x[0-9A-F]{3})`\{endash\}``(0x[0-9A-F]{3})``\s*3\+\|(.+?)\s*$")
# The first data row of the range table starts with "m|" cells.
RANGE_ROW_M_RX = re.compile(r"^m\|")
GROUP_RX = re.compile(r"^8\+\|(\w+)")
LISTING_ROW_RX = re.compile(r"^\|`(0x[0-9A-Fa-f]{3})`\s*\|([USHMD])(RW|RO)\s*\|csr:(\w+)\[\]\s*\|(.*)$")
ELLIPSIS_RX = re.compile(r"^\|\s*\|\s*\|\{vertical-ellipsis\}\s*\|\s*$")
TABLE_ANCHOR_RX = re.compile(r"^\[\[(\w+)\]\]\s*$")
NAME_RX = re.compile(r"^(\D+?)(\d+)(h?)$")


def parse_ranges(lines):
    """Return [(lo, hi, level, use, bits1110, bits98, bits74, lineno)] from the csrrwpriv table."""
    ranges = []
    level = None
    in_table = False
    for n, line in enumerate(lines, 1):
        if line.strip() == "[[csrrwpriv]]":
            in_table = True
            continue
        if not in_table:
            continue
        if line.startswith("|===") and ranges:
            break
        g = GROUP_RX.match(line)
        if g:
            level = GROUP_LEVEL[g.group(1)]
            continue
        m = RANGE_ROW_RX.match(RANGE_ROW_M_RX.sub("|", line).replace(" m|", " |"))
        if m:
            b1110, b98, b74, lo, hi, use = m.groups()
            ranges.append((int(lo, 16), int(hi, 16), level, use, b1110, b98, b74, n))
    return ranges


def check_ranges(ranges, fail):
    covered = [None] * 4096
    for lo, hi, level, use, b1110, b98, b74, n in ranges:
        where = f"line {n} range 0x{lo:03X}-0x{hi:03X}"
        if (lo >> 10) != int(b1110, 2) or (hi >> 10) != int(b1110, 2):
            fail(f"{where}: [11:10] column {b1110} does not match the addresses")
        if ((lo >> 8) & 3) != int(b98, 2) or ((hi >> 8) & 3) != int(b98, 2):
            fail(f"{where}: [9:8] column {b98} does not match the addresses")
        if LEVEL_BITS[level] != int(b98, 2):
            fail(f"{where}: [9:8]={b98} but the range is listed under level {level}")
        pattern = b74.replace("X", ".")
        expected = [a for a in range(4096)
                    if (a >> 8) == ((lo >> 8)) and re.fullmatch(pattern, f"{(a >> 4) & 0xF:04b}")]
        if expected != list(range(lo, hi + 1)):
            fail(f"{where}: [7:4] column {b74} does not match the addresses")
        read_only = "read-only" in use
        if read_only != (b1110 == "11"):
            fail(f"{where}: use '{use}' disagrees with [11:10]={b1110} (11 means read-only)")
        for a in range(lo, hi + 1):
            if covered[a] is not None:
                fail(f"{where}: 0x{a:03X} already covered by line {covered[a]}")
            covered[a] = n
    gaps = [a for a in range(4096) if covered[a] is None]
    if gaps:
        fail(f"range table leaves {len(gaps)} addresses uncovered, first 0x{gaps[0]:03X}")


def find_range(ranges, addr):
    for r in ranges:
        if r[0] <= addr <= r[1]:
            return r
    return None


def parse_listing(lines):
    """Return listing rows and ellipsis runs. Row: (table, addr, level, access, name, desc, lineno)."""
    rows = []
    runs = []
    table = None
    pending_ellipsis = None
    for n, line in enumerate(lines, 1):
        a = TABLE_ANCHOR_RX.match(line)
        if a:
            table = a.group(1) if a.group(1) in TABLE_LEVELS else None
            continue
        if table is None:
            continue
        if line.startswith("|===") and rows and rows[-1][0] == table:
            table = None
            continue
        if ELLIPSIS_RX.match(line):
            pending_ellipsis = n
            continue
        m = LISTING_ROW_RX.match(line)
        if m:
            addr, level, access, name, desc = m.groups()
            row = (table, int(addr, 16), level, access, name, desc.strip(), n)
            if pending_ellipsis is not None:
                runs.append((rows[-1], row, pending_ellipsis))
                pending_ellipsis = None
            rows.append(row)
    return rows, runs


def main():
    src = Path(sys.argv[1])
    report_path = Path(sys.argv[2]) if len(sys.argv) > 2 else None
    lines = src.read_text().split("\n")
    out = []
    failures = []

    def fail(msg):
        failures.append(msg)

    ranges = parse_ranges(lines)
    check_ranges(ranges, fail)
    rows, runs = parse_listing(lines)

    for table, addr, level, access, name, desc, n in rows:
        where = f"line {n} {name} 0x{addr:03X} {level}{access} ({table})"
        if level not in TABLE_LEVELS[table]:
            fail(f"{where}: privilege {level} is not the level of table {table}")
        if (access == "RO") != ((addr >> 10) == 0b11):
            fail(f"{where}: csr[11:10]={addr >> 10:02b} disagrees with {access}")
        if ((addr >> 8) & 3) != LEVEL_BITS[level]:
            fail(f"{where}: csr[9:8]={(addr >> 8) & 3:02b} disagrees with privilege {level}")
        r = find_range(ranges, addr)
        if r is None:
            fail(f"{where}: not in any range of the address-range table")
            continue
        lo, hi, rlevel, use = r[0], r[1], r[2], r[3]
        if use.startswith("Custom"):
            fail(f"{where}: standard CSR in custom range 0x{lo:03X}-0x{hi:03X} ({use})")
        debug_only = use.startswith("Debug-mode-only")
        if (level == "D") != debug_only:
            fail(f"{where}: privilege {level} but range 0x{lo:03X}-0x{hi:03X} is '{use}'")
        if level != "D" and rlevel != level:
            fail(f"{where}: range 0x{lo:03X}-0x{hi:03X} belongs to level {rlevel}")

    seen_addr = {}
    seen_name = {}
    for table, addr, level, access, name, desc, n in rows:
        if addr in seen_addr:
            fail(f"line {n}: address 0x{addr:03X} ({name}) also used at line {seen_addr[addr][1]} ({seen_addr[addr][0]})")
        seen_addr.setdefault(addr, (name, n))
        if name in seen_name:
            fail(f"line {n}: name {name} also used at line {seen_name[name]}")
        seen_name.setdefault(name, n)

    expanded = 0
    for before, after, n in runs:
        b = NAME_RX.match(before[4])
        a = NAME_RX.match(after[4])
        where = f"ellipsis at line {n} ({before[4]} .. {after[4]})"
        if not (a and b) or (a.group(1), a.group(3)) != (b.group(1), b.group(3)):
            fail(f"{where}: rows either side do not share a name stem")
            continue
        steps = int(a.group(2)) - int(b.group(2))
        if after[1] - before[1] != steps:
            fail(f"{where}: address step {after[1] - before[1]} != number step {steps}")
        if find_range(ranges, before[1]) != find_range(ranges, after[1]):
            fail(f"{where}: ends fall in different address ranges")
        if before[2:4] != after[2:4]:
            fail(f"{where}: privilege differs ({before[2]}{before[3]} vs {after[2]}{after[3]})")
        expanded += steps - 1
        # Every elided address must also pass the per-row checks; they lie between two checked rows in one range.

    out.append(f"source: {src}")
    out.append(f"address ranges checked: {len(ranges)}")
    out.append(f"listing rows checked: {len(rows)} "
               + ", ".join(f"{t}={sum(1 for r in rows if r[0] == t)}" for t in TABLE_LEVELS))
    out.append(f"ellipsis runs checked: {len(runs)} (covering {expanded} elided CSRs)")
    out.append(f"failures: {len(failures)}")
    out.extend(f"FAIL: {f}" for f in failures)
    text = "\n".join(out) + "\n"
    print(text, end="")
    if report_path:
        report_path.write_text(text)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
