"""Phase 1 quick tests, on a real model already on this computer (local\\test_model.json names it; the environment
variable POLYSMITH_TEST_MODEL overrides the path). Everything here runs without Blender or the game engine: the store,
checkpoints and rollback, the measurements, the cameras, marks lifted onto the mesh and drawn over a picture, the
operations' rules, the job queue, the connector's extension file and settings entry, and the window's answers.
Blender, the engine and the connector itself are tested on the owner's computer by phase1_test.bat.

    python tests/test_phase1.py            (or: python -m pytest tests)

The work goes into a temporary folder (POLYSMITH_ROOT), never into this repository's work\\.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
TMP = Path(tempfile.mkdtemp(prefix="polysmith_phase1_"))
os.environ["POLYSMITH_ROOT"] = str(TMP)

import numpy as np  # noqa: E402

from polysmith import jobs, marks, ops, paths, store  # noqa: E402
from polysmith.geom import cameras, measure  # noqa: E402


def test_model() -> Path | None:
    p = os.environ.get("POLYSMITH_TEST_MODEL")
    if not p:
        try:
            p = json.loads((REPO / "local" / "test_model.json").read_text(encoding="utf-8"))["file"]
        except (OSError, ValueError, KeyError):
            return None
    return Path(p) if Path(p).is_file() else None


MODEL = test_model()
WHO = "phase 1 quick test"


def call(op, inp=None, **kw):
    return ops.handle({"op": op, "input": inp or {}, "who": kw.pop("who", WHO), **kw}, inline=kw.pop("inline", False))


@unittest.skipIf(MODEL is None, "no real test model on this computer (local\\test_model.json)")
class OnARealModel(unittest.TestCase):
    aid = ""

    @classmethod
    def setUpClass(cls):
        a = call("asset.new", {"file": str(MODEL), "name": "quick test", "size": {"height": 0.65}, "test_only": True})
        assert a["status"] == "done", a
        cls.aid = a["result"]["asset"]

    def test_1_record(self):
        rec = store.load(self.aid)
        self.assertEqual(rec["axes"], {"up": "+Y", "front": "+Z", "units": "metres"})
        self.assertEqual(store.current_stage(rec)["op"], "in")
        self.assertTrue(rec["checkpoints"], "a checkpoint before the first stage")
        self.assertEqual(rec["sources"][0]["sha256"], store.sha256(MODEL))
        self.assertFalse(store.exportable(rec)["ok"])                     # test only, and not through the gate

    def test_2_measure(self):
        m = call("mesh.measure", {"asset": self.aid})
        self.assertEqual(m["status"], "done", m)
        r = m["result"]
        self.assertGreater(r["numbers"]["triangles"], 100)
        self.assertIn("wrong size", r["fails"])                       # as made it is not 0.65 m tall
        self.assertEqual(r["numbers"]["axes"]["up"], "+Y")

    def test_3_mark_line_lands_on_the_line(self):
        rec = store.load(self.aid)
        st = store.current_stage(rec)
        cam = marks.view_camera(rec, st, "front")
        ids = marks.ids_for(rec, st, cam)
        cols = np.nonzero((ids >= 0).any(0))[0]
        x = int(cols[len(cols) // 2])
        rows = np.nonzero(ids[:, x] >= 0)[0]
        line = [[x, int(rows.min()) + 4], [x, int(rows.max()) - 4]]
        self.assertEqual(call("mark.add", {"asset": self.aid, "name": "test line", "view": "front", "kind": "line",
                                           "points": line, "purpose": "test"})["status"], "done")
        r = call("mark.lift", {"asset": self.aid, "names": ["test_line"]})
        self.assertEqual(r["status"], "done", r)
        mk = r["result"]["marks"][0]
        self.assertGreater(mk["triangles"], 0)
        self.assertGreaterEqual(mk["views"][0]["centres_back_on_mark"]["share"], 0.95)
        # in world space: the front camera's pixel column x is world x; the lifted triangles sit there
        world_x = cam["target"][0] + (x / cam["size"] - 0.5) * cam["ortho_size"]
        faces, _ = marks.faces_of(self.aid, "test_line")
        P, F = marks._mesh(store.current_model(rec))
        C = P[F[faces]].mean(1)
        tri = float(np.linalg.norm(P[F[faces]] - C[:, None, :], axis=2).max())
        self.assertLess(float(np.abs(C[:, 0] - world_x).max()), tri + 0.01)
        # the line's triangles face the front camera (they are the first surface it meets)
        n = np.cross(P[F[faces, 1]] - P[F[faces, 0]], P[F[faces, 2]] - P[F[faces, 0]])
        self.assertGreater(float((n[:, 2] > 0).mean()), 0.9)

    def test_4_overlay_on_a_picture(self):
        rec = store.load(self.aid)
        st = store.current_stage(rec)
        from PIL import Image

        from polysmith import look
        cam = marks.view_camera(rec, st, "three_quarter")
        ids = marks.ids_for(rec, st, cam)
        png = look.looks_dir(rec, st) / "three_quarter_clay_rest_768.png"
        a = np.zeros((768, 768, 4), np.uint8)
        a[ids >= 0] = (180, 180, 175, 255)                  # a stand-in picture of the real mesh's outline (no Blender)
        Image.fromarray(a, "RGBA").save(png)
        self.assertGreater(marks.silhouette_agreement(png, ids), 0.999)
        d = marks.overlay(rec, st, cam, png)
        self.assertIsNotNone(d)
        self.assertTrue(any(x.get("pixels", 0) > 0 for x in d["marks"]))

    def test_5_rollback_moves_not_deletes(self):
        rec = store.load(self.aid)
        cur = store.current_model(rec)
        st, folder = store.begin_stage(rec, "mesh.tidy", WHO, {"note": "a copy as a stand-in stage"}, ["polysmith"])
        (folder / "model.glb").write_bytes(cur.read_bytes())
        store.finish_stage(rec, st, "")
        self.assertEqual(store.current_stage(store.load(self.aid))["op"], "mesh.tidy")
        dry = call("asset.rollback", {"asset": self.aid}, dry_run=True)
        self.assertEqual(dry["status"], "dry_run")
        self.assertTrue(folder.exists())
        r = call("asset.rollback", {"asset": self.aid, "steps": 1})
        self.assertEqual(r["status"], "done", r)
        rec = store.load(self.aid)
        self.assertEqual(store.current_stage(rec)["op"], "in")
        self.assertFalse(folder.exists())
        moved = list((store.folder(self.aid) / "_moved").rglob("model.glb"))
        self.assertTrue(moved, "the rolled-back stage was moved, not deleted")
        self.assertEqual(rec["stages"][-1]["rolled_back"]["who"], WHO)
        self.assertEqual(call("asset.rollback", {"asset": self.aid})["status"], "error")   # the first stage stays

    def test_6_mark_clear_moves(self):
        r = call("mark.clear", {"asset": self.aid, "names": ["test_line"]})
        self.assertEqual(r["result"]["cleared"], ["test_line"])
        self.assertTrue(list((store.folder(self.aid) / "_moved").rglob("test_line.lift.json")))


class Rules(unittest.TestCase):
    def test_cameras_agree_with_blender_axes(self):
        cam = cameras.named("front", [-1, 0, -1], [1, 2, 1], 100)
        b = cameras.to_blender(cam)
        R = np.array(b["rotation"])
        # Blender's camera looks down its local -Z: for the front view that is glTF -Z, Blender +Y
        np.testing.assert_allclose(-R[:, 2], [0, 1, 0], atol=1e-9)
        np.testing.assert_allclose(R[:, 1], [0, 0, 1], atol=1e-9)              # its up is Blender's Z (glTF Y)
        p = cameras.project(np.array([[0.0, 1.0, 0.0], [1.0, 1.0, 0.0]]), cam)
        self.assertAlmostEqual(p[0, 0], 50.0)
        self.assertGreater(p[1, 0], 50.0)                                     # +X is to the right seen from the front

    def test_change_needs_who_and_input(self):
        self.assertEqual(call("asset.note", {"asset": "x", "text": "t"}, who="")["code"], "invalid_input")
        self.assertEqual(call("mesh.tidy", {})["code"], "invalid_input")
        self.assertEqual(call("no.such")["code"], "invalid_input")

    def test_long_work_is_a_job(self):
        a = ops.handle({"op": "mesh.tidy", "input": {"asset": "nothing_here"}, "who": WHO, "dry_run": True})
        self.assertEqual(a["status"], "error")                                # a dry run still says what is wrong
        n0 = jobs.counts()["pending"]
        jobs.ensure_worker = lambda: False                                    # no worker in a quick test
        a = ops.handle({"op": "gate.run", "input": {"asset": "nothing_here"}, "who": WHO})
        self.assertEqual(a["status"], "running")
        self.assertEqual(jobs.counts()["pending"], n0 + 1)
        self.assertEqual(jobs.get(a["job"])["state"], "pending")

    def test_idempotency_key(self):
        a = ops.handle({"op": "asset.checkpoint", "input": {"asset": "nothing_here"}, "who": WHO, "key": "k1"})
        self.assertEqual(a["status"], "error")                                # a refusal is not remembered
        jobs.ensure_worker = lambda: False
        x = ops.handle({"op": "gate.run", "input": {"asset": "a"}, "who": WHO, "key": "k2"})
        y = ops.handle({"op": "gate.run", "input": {"asset": "a"}, "who": WHO, "key": "k2"})
        self.assertEqual(x["job"], y["job"])

    def test_gate_result_rules(self):
        from polysmith import gate
        self.assertIn("visible seam", gate.DEFECTS)
        self.assertEqual(gate.sets(), ["thing"])
        self.assertIn("neutral_studio", gate.light_presets())

    def test_search_lists_phase1_operations(self):
        names = {o["op"] for o in ops.search("")["operations"]}
        for n in ("asset.new", "mesh.tidy", "mesh.measure", "look", "mark.views", "mark.add", "mark.lift", "mark.list",
                  "mark.clear", "gate.run", "gate.result", "asset.rollback"):
            self.assertIn(n, names)

    def test_extension_file_and_settings_entry(self):
        from polysmith.connector import bundle, claude_settings
        out = bundle.build(TMP / "x.mcpb", "E:\\Tools\\Polysmith", True)
        import zipfile
        with zipfile.ZipFile(out) as z:
            m = json.loads(z.read("manifest.json"))
        self.assertEqual(m["server"]["mcp_config"]["args"], ["-m", "polysmith.connector"])
        self.assertEqual(len(m["tools"]), 7)
        f = TMP / "claude_desktop_config.json"
        f.write_text(json.dumps({"mcpServers": {"other": {"command": "x"}}, "keep": 1}), encoding="utf-8")
        what, backup = claude_settings.merge(f, {"polysmith": {"command": "py", "args": []}})
        d = json.loads(f.read_text(encoding="utf-8"))
        self.assertEqual(what, "added")
        self.assertTrue(backup.exists())
        self.assertEqual(d["mcpServers"]["other"], {"command": "x"})
        self.assertEqual(d["keep"], 1)

    def test_window_answers(self):
        from http.server import ThreadingHTTPServer

        from polysmith.web import server as web
        srv = ThreadingHTTPServer(("127.0.0.1", 0), web.Handler)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{srv.server_address[1]}"
        try:
            page = urllib.request.urlopen(base + "/").read().decode()
            self.assertIn("Polysmith", page)
            js = urllib.request.urlopen(base + "/static/vendor/three/three.module.js").read()
            self.assertGreater(len(js), 100000)
            st = json.loads(urllib.request.urlopen(base + "/api/status", timeout=30).read())
            self.assertEqual(st["status"], "done")
            with self.assertRaises(Exception):
                urllib.request.urlopen(base + "/file?path=local/settings.json")
        finally:
            srv.shutdown()


if __name__ == "__main__":
    paths.apply_env()
    unittest.main(verbosity=2)
