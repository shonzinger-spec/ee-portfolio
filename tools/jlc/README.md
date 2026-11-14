# tools/jlc: JLCPCB assembly files

Stdlib-only Python 3. Works on any KiCad 10 board: it reads the `.kicad_pcb` text and does not need pcbnew.

## Usage

```sh
# write <board>-BOM-JLCPCB.csv and <board>-CPL-JLCPCB.csv
python3 tools/jlc/export_jlc.py <proj>/hw/kicad/<board>.kicad_pcb <proj>/hw/kicad/lcsc_parts.json <proj>/hw/fab

# check parts list, board and fab files agree (prints "JLC check PASS 7/7" or one FAIL line per problem)
python3 tools/jlc/check_jlc.py <proj>/hw/kicad

# unit tests
python3 -m unittest tools/jlc/test_jlc.py -v
```

`lcsc_parts.json` lives next to the board:

```json
{"board": "sync_buck",
 "parts": {"R1": {"lcsc": "C25804", "mpn": "...", "value": "<board Value verbatim>",
                  "footprint": "<board lib id verbatim>", "footprint_package_token": "0603",
                  "package": "0603", "description": "...", "basic": true, "stock": 123,
                  "checked": "2026-11-14", "note": "", "rotation_offset": 0}},
 "excluded": {"C3": "through-hole electrolytic, hand-soldered"}}
```

`rotation_offset` (degrees) is optional. Footprints with `board_only`, `exclude_from_bom` or
`exclude_from_pos_files` (mounting holes, logos) are ignored and must not appear in `parts`.

## Output

- BOM: `Comment,Designator,Footprint,LCSC Part #`. One row per LCSC code, designators joined with commas in
  natural order (R2 before R10), Comment is the part's `value`, Footprint is its `package`.
- CPL: `Designator,Mid X,Mid Y,Layer,Rotation`. Layer is `Top` or `Bottom`, coordinates in mm with 4 decimals.
- Rows are sorted and lines end in `\n`, so a rerun gives byte-identical files (check (f) depends on this).

## Coordinates

The position is the centre of the bounding box of the footprint's copper pads (not the footprint anchor),
in board coordinates: each pad's offset is rotated by the footprint rotation.

- If the board sets a non-zero drill/place file origin `(setup (aux_axis_origin X Y))`:
  `Mid X = x - X`, `Mid Y = Y - y`. This matches Gerbers exported with `--use-drill-file-origin`.
- Otherwise: `Mid X = x`, `Mid Y = -y` (KiCad's Y axis points down, JLC's points up).

## Rotation

`jlc_rotations.json` is a list of regex rules on the footprint name (the part after `Lib:`); the first
match wins. KiCad uses IPC-7351 zero orientation and JLC mostly uses reel orientation, so some packages
need a fixed correction.

- Top: `(kicad_rot + correction) % 360`
- Bottom: `((180 - kicad_rot) % 360 + correction) % 360`
- A rule may carry `offset: [dx, dy]` (mm, part frame). It is rotated by the base angle (mirrored in X
  on the bottom side) and added to the position.
- A part's `rotation_offset` adds on top of the rule's correction.

Always confirm orientation in JLC's CPL preview before ordering.

## Attribution

The rotation table (`jlc_rotations.json`, copied unchanged) and the approach (pad-centre position,
bottom-side rotation convention, rule offsets) are adapted from
[copper-kicad-mcp](https://github.com/claynicholson/copper-kicad-mcp) (MIT, (c) 2026 Clay Nicholson).
Its table derives from the `cpl_rotations_db` of matthewlai/JLCKicadTools, as used by
Bouni/kicad-jlcpcb-tools.

```
MIT License

Copyright (c) 2026 Clay Nicholson

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```
