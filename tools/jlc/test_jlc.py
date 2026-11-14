"""Unit tests for export_jlc / check_jlc.  Run: python3 -m unittest tools/jlc/test_jlc.py -v"""
import contextlib
import io
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import check_jlc as cj  # noqa: E402
import export_jlc as ej  # noqa: E402

PCB = """(kicad_pcb (version 20250114) (generator "pcbnew")
  (setup (aux_axis_origin 100 100))
  (footprint "Resistor_SMD:R_0603_1608Metric" (layer "F.Cu") (at 110 90 90)
    (property "Reference" "R1" (at 0 0 0) (layer "F.SilkS"))
    (property "Value" "10k" (at 0 0 0) (layer "F.Fab"))
    (attr smd)
    (pad "1" smd roundrect (at -0.825 0.5 90) (size 0.8 0.95) (layers "F.Cu" "F.Mask" "F.Paste"))
    (pad "2" smd roundrect (at 0.825 0.5 90) (size 0.8 0.95) (layers "F.Cu" "F.Mask" "F.Paste")))
  (footprint "Package_TO_SOT_SMD:SOT-23" (layer "B.Cu") (at 120 95 180)
    (property "Reference" "U1" (at 0 0 0) (layer "B.SilkS"))
    (property "Value" "AO3400A" (at 0 0 0) (layer "B.Fab"))
    (attr smd)
    (pad "1" smd roundrect (at -1 -0.95 180) (size 1.3 0.6) (layers "B.Cu" "B.Mask" "B.Paste"))
    (pad "2" smd roundrect (at -1 0.95 180) (size 1.3 0.6) (layers "B.Cu" "B.Mask" "B.Paste"))
    (pad "3" smd roundrect (at 1.2 0 180) (size 1.3 0.6) (layers "B.Cu" "B.Mask" "B.Paste")))
  (footprint "Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical" (layer "F.Cu") (at 105 95)
    (property "Reference" "J1" (at 0 0 0) (layer "F.SilkS"))
    (property "Value" "Conn_01x02" (at 0 0 0) (layer "F.Fab"))
    (attr through_hole)
    (pad "1" thru_hole rect (at 0 0) (size 1.7 1.7) (drill 1) (layers "*.Cu" "*.Mask"))
    (pad "2" thru_hole oval (at 0 2.54) (size 1.7 1.7) (drill 1) (layers "*.Cu" "*.Mask")))
  (footprint "MountingHole:MountingHole_3.2mm_M3" (layer "F.Cu") (at 102 98)
    (property "Reference" "H1" (at 0 0 0) (layer "F.SilkS"))
    (property "Value" "MountingHole" (at 0 0 0) (layer "F.Fab"))
    (attr board_only exclude_from_pos_files exclude_from_bom)
    (pad "" np_thru_hole circle (at 0 0) (size 3.2 3.2) (drill 3.2) (layers "*.Cu" "*.Mask")))
)
"""


def good_parts():
    return {
        "board": "demo",
        "parts": {
            "R1": {"lcsc": "C25804", "mpn": "0603WAF1002T5E", "value": "10k",
                   "footprint": "Resistor_SMD:R_0603_1608Metric", "footprint_package_token": "0603",
                   "package": "0603", "description": "", "basic": True, "stock": 1,
                   "checked": "2026-11-14", "note": ""},
            "U1": {"lcsc": "C20917", "mpn": "AO3400A", "value": "AO3400A",
                   "footprint": "Package_TO_SOT_SMD:SOT-23", "footprint_package_token": "sot-23",
                   "package": "SOT-23", "description": "", "basic": True, "stock": 1,
                   "checked": "2026-11-14", "note": ""},
        },
        "excluded": {"J1": "through-hole header, hand-soldered"},
    }


class JlcTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        root = self._tmp.name
        self.kicad = os.path.join(root, "hw", "kicad")
        self.fab = os.path.join(root, "hw", "fab")
        os.makedirs(self.kicad)
        self.pcb = os.path.join(self.kicad, "demo.kicad_pcb")
        with open(self.pcb, "w", encoding="utf-8") as f:
            f.write(PCB)
        self.parts_path = os.path.join(self.kicad, "lcsc_parts.json")
        self.write_parts(good_parts())
        ej.export(self.pcb, self.parts_path, self.fab)

    def tearDown(self):
        self._tmp.cleanup()

    def write_parts(self, parts):
        with open(self.parts_path, "w", encoding="utf-8") as f:
            json.dump(parts, f)

    def failures(self):
        return {label: errs for label, errs in cj.run_checks(self.kicad) if errs}

    def read(self, name):
        with open(os.path.join(self.fab, name), "rb") as f:
            return f.read()

    # -- export -------------------------------------------------------------
    def test_board_parse(self):
        board = ej.load_board(self.pcb)
        self.assertEqual(board["origin"], (100.0, 100.0))
        refs = {fp["ref"]: fp for fp in board["footprints"]}
        self.assertEqual(set(refs), {"R1", "U1", "J1", "H1"})
        self.assertTrue(refs["H1"]["ignored"])
        self.assertTrue(refs["J1"]["through_hole"])
        self.assertTrue(refs["U1"]["bottom"])

    def test_cpl_positions_and_rotations(self):
        cpl = self.read("demo-CPL-JLCPCB.csv").decode()
        self.assertEqual(cpl, "Designator,Mid X,Mid Y,Layer,Rotation\n"
                              "R1,10.5000,10.0000,Top,90\n"      # pad-bbox centre, not the anchor
                              "U1,19.9000,5.0000,Bottom,270\n")  # (180-180)%360 + SOT-23 correction 270

    def test_bom_grouping_and_natural_order(self):
        parts = good_parts()
        for ref in ("R10", "R2"):
            parts["parts"][ref] = dict(parts["parts"]["R1"])
        board = ej.load_board(self.pcb)
        for ref, x in (("R10", 130), ("R2", 140)):
            fp = dict(next(f for f in board["footprints"] if f["ref"] == "R1"), ref=ref)
            fp["pads_center"] = (x, 90)
            board["footprints"].append(fp)
        bom, cpl = ej.build_rows(board, parts)
        self.assertEqual(bom[0], ["10k", "R1,R2,R10", "0603", "C25804"])
        self.assertEqual([r[0] for r in cpl], ["R1", "R2", "R10", "U1"])
        out = io.StringIO()
        import csv
        csv.writer(out, lineterminator="\n").writerow(bom[0])
        self.assertEqual(out.getvalue(), '10k,"R1,R2,R10",0603,C25804\n')

    def test_rotation_offset_and_no_origin(self):
        parts = good_parts()
        parts["parts"]["R1"]["rotation_offset"] = 180
        board = ej.load_board(self.pcb)
        board["origin"] = None
        _, cpl = ej.build_rows(board, parts)
        self.assertEqual(cpl[0], ["R1", "110.5000", "-90.0000", "Top", "270"])

    def test_export_is_deterministic(self):
        before = (self.read("demo-BOM-JLCPCB.csv"), self.read("demo-CPL-JLCPCB.csv"))
        ej.export(self.pcb, self.parts_path, self.fab)
        self.assertEqual(before, (self.read("demo-BOM-JLCPCB.csv"), self.read("demo-CPL-JLCPCB.csv")))
        self.assertNotIn(b"\r", before[0] + before[1])

    # -- check --------------------------------------------------------------
    def test_pass(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = cj.main([self.kicad])
        self.assertEqual(code, 0)
        self.assertEqual(out.getvalue().strip(), "JLC check PASS 7/7")

    def test_a_smd_missing(self):
        parts = good_parts()
        del parts["parts"]["U1"]
        self.write_parts(parts)
        f = self.failures()
        self.assertIn("a", f)
        self.assertIn("U1", f["a"][0])
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(cj.main([self.kicad]), 1)
        self.assertIn("FAIL (a)", out.getvalue())

    def test_b_through_hole_missing(self):
        parts = good_parts()
        parts["excluded"] = {}
        self.write_parts(parts)
        f = self.failures()
        self.assertEqual(list(f), ["b"])
        self.assertIn("J1", f["b"][0])

    def test_c_mounting_hole_ignored(self):
        self.assertEqual(self.failures(), {})  # H1 needs no entry
        parts = good_parts()
        parts["parts"]["H1"] = dict(parts["parts"]["R1"], value="MountingHole",
                                    footprint="MountingHole:MountingHole_3.2mm_M3",
                                    footprint_package_token="M3")
        self.write_parts(parts)
        self.assertIn("H1", " ".join(self.failures()["c"]))

    def test_d_designators(self):
        parts = good_parts()
        parts["excluded"]["R1"] = "dup"
        parts["excluded"]["Q9"] = "ghost"
        self.write_parts(parts)
        d = " | ".join(self.failures()["d"])
        self.assertIn("R1 is in both parts and excluded", d)
        self.assertIn("Q9 in excluded is not on the board", d)

    def test_e_entry_fields(self):
        parts = good_parts()
        parts["parts"]["R1"].update(lcsc="25804", value="10K", footprint="Resistor_SMD:R_0402_1005Metric",
                                    footprint_package_token="0805")
        self.write_parts(parts)
        e = " | ".join(self.failures()["e"])
        for frag in ("lcsc '25804'", "value '10K'", "footprint 'Resistor_SMD:R_0402_1005Metric'",
                     "footprint_package_token '0805'"):
            self.assertIn(frag, e)

    def test_f_missing_and_stale(self):
        os.remove(os.path.join(self.fab, "demo-BOM-JLCPCB.csv"))
        self.assertIn("missing", self.failures()["f"][0])
        ej.export(self.pcb, self.parts_path, self.fab)
        parts = good_parts()
        parts["parts"]["R1"]["rotation_offset"] = 90  # board data changed, fab files not regenerated
        self.write_parts(parts)
        f = self.failures()
        self.assertEqual(list(f), ["f"])
        self.assertIn("demo-CPL-JLCPCB.csv", f["f"][0])

    def test_g_designator_sets(self):
        cpl_path = os.path.join(self.fab, "demo-CPL-JLCPCB.csv")
        with open(cpl_path, "a", encoding="utf-8") as f:
            f.write("R1,10.5000,10.0000,Top,90\n")
        g = " | ".join(self.failures()["g"])
        self.assertIn("CPL has duplicate designators: R1", g)
        parts = good_parts()
        del parts["parts"]["U1"]  # BOM/CPL now carry U1 but parts does not
        self.write_parts(parts)
        self.assertIn("extra: U1", " ".join(self.failures()["g"]))


if __name__ == "__main__":
    unittest.main()
