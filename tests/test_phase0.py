"""Phase 0 quick tests. Real files: the shipped ComfyUI template, the field maps, the licence ledger. Where a ComfyUI is
needed, a small stand-in server answers ComfyUI's own routes on a free local port (no job reaches any real ComfyUI).

    python tests/test_phase0.py            (or: python -m pytest tests)
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from polysmith import commit_check, licences, log, paths, settings  # noqa: E402
from polysmith.comfy import abilities as ab  # noqa: E402
from polysmith.comfy import cardlock, connections  # noqa: E402
from polysmith.comfy import template as tpl  # noqa: E402
from polysmith.comfy.api import Comfy, OutOfMemory  # noqa: E402
from polysmith.comfy.queue import Polite  # noqa: E402

TEMPLATE = tpl.load()
ALL_FILES = {}
for _ab in ("generate.trellis2", "generate.pixal3d"):
    for _m in ab.generation_needs(_ab, TEMPLATE)["models"]:
        ALL_FILES.setdefault(_m["folder"], set()).add(_m["name"])


class StandIn:
    """A stand-in ComfyUI: the routes Polysmith reads, a queue, and a history that says what the test wants."""

    def __init__(self, node_types, models, version="0.44.0"):
        self.node_types, self.models, self.version = set(node_types), {k: sorted(v) for k, v in models.items()}, version
        self.queue_others = 0            # polls during which someone else's job sits in the queue
        self.history_status = {"status_str": "success", "completed": True, "messages": []}
        self.prompts = []
        self.freed = 0
        outer = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _send(self, obj, code=200):
                b = json.dumps(obj).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(b)))
                self.end_headers()
                self.wfile.write(b)

            def do_GET(self):
                p = self.path
                if p == "/system_stats":
                    return self._send({"system": {"comfyui_version": outer.version, "python_version": "3.10.8 (x)",
                                                  "os": "nt", "ram_total": 64 * 2**30},
                                       "devices": [{"name": "stand-in card", "vram_total": 16 * 2**30, "vram_free": 15 * 2**30}]})
                if p == "/object_info":
                    return self._send({t: {"input": {"required": {}}} for t in outer.node_types})
                if p.startswith("/models/"):
                    return self._send(outer.models.get(p.split("/models/")[1], []))
                if p == "/queue":
                    if outer.queue_others > 0:
                        outer.queue_others -= 1
                        return self._send({"queue_running": [[0, "theirs", {}, {"client_id": "someone-else"}, []]],
                                           "queue_pending": []})
                    return self._send({"queue_running": [], "queue_pending": []})
                if p.startswith("/history/"):
                    pid = p.split("/history/")[1]
                    return self._send({pid: {"status": outer.history_status, "outputs": {"322": {"result": ["polysmith/x_00001_.glb"]}}}})
                self._send({}, 404)

            def do_POST(self):
                n = int(self.headers.get("Content-Length") or 0)
                body = json.loads(self.rfile.read(n) or b"{}")
                if self.path == "/prompt":
                    outer.prompts.append(body)
                    return self._send({"prompt_id": f"p{len(outer.prompts)}"})
                if self.path == "/free":
                    outer.freed += 1
                return self._send({})

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()


def full_types():
    t = set()
    for a in ("generate.trellis2", "generate.pixal3d"):
        t |= set(ab.generation_needs(a, TEMPLATE)["node_types"])
    return t


class Template(unittest.TestCase):
    def test_needs_read_from_the_real_template(self):
        t2 = ab.generation_needs("generate.trellis2", TEMPLATE)
        names = {m["name"]: m["folder"] for m in t2["models"]}
        self.assertEqual(names, {"trellis_2_int8_convrot.safetensors": "diffusion_models",
                                 "trellis_2_shape_vae_bf16.safetensors": "vae",
                                 "trellis_2_texture_vae_bf16.safetensors": "vae",
                                 "dino_v3_L_naf_fp32.safetensors": "clip_vision",
                                 "birefnet.safetensors": "background_removal"})
        px = {m["name"] for m in ab.generation_needs("generate.pixal3d", TEMPLATE)["models"]}
        self.assertIn("moge_2_vitl_normal_fp16.safetensors", px)
        self.assertIn("pixal3d_int8_convrot.safetensors", px)
        self.assertNotIn("trellis_2_int8_convrot.safetensors", px)
        self.assertNotIn("Pixal3DConditioning", t2["node_types"])
        self.assertIn("Trellis2Conditioning", t2["node_types"])
        for m in t2["models"]:
            self.assertTrue(m["url"].startswith("https://huggingface.co/Comfy-Org/"), m)

    def test_request_builds_for_each_model(self):
        """The whole build (field map, widgets, switch, prune) on the real template, with a node list that knows only
        the widgets that matter here; it must not stop, and each model's side must be the one kept."""
        info = {t: {"input": {"required": {}}} for t in tpl.node_types(TEMPLATE)}
        info["PrimitiveBoolean"] = {"input": {"required": {"value": ["BOOLEAN"]}}}
        info["PrimitiveInt"] = {"input": {"required": {"value": ["INT"]}}}
        info["LoadImage"] = {"input": {"required": {"image": [["x.png"]]}}}
        for a, want, gone in (("generate.trellis2", "Trellis2Conditioning", "Pixal3DConditioning"),
                              ("generate.pixal3d", "Pixal3DConditioning", "Trellis2Conditioning")):
            fmap = tpl.load_map(a)
            api = tpl.build_prompt(TEMPLATE, info, fmap, "x.png", 1024, 200000, 2048, "polysmith/check", seed=7)
            types = {n["class_type"] for n in api.values()}
            self.assertIn(want, types, a)
            self.assertNotIn(gone, types, a)
            self.assertNotIn("ComfySwitchNode", types)
            self.assertIn(str(fmap["fields"]["out_model"]["node"]), api)
            fit = connections.workflow_fit(a, info, TEMPLATE)          # this node list is partial, so only:
            self.assertFalse(any(p.startswith("the request could not be built") for p in fit), fit[:3])

    def test_field_maps_fit_the_template(self):
        nodes = {n["id"]: n for n in TEMPLATE["nodes"]}
        for a in ("generate.trellis2", "generate.pixal3d"):
            fmap = tpl.load_map(a)
            tpl._check_map(nodes, {k: v for k, v in fmap["fields"].items() if "node" in v})
            for k in fmap["licence_keys"]:
                self.assertIsNotNone(licences.entry(k), f"{a}: licence key {k} not in the ledger")


class Abilities(unittest.TestCase):
    def facts(self, **kw):
        f = {"up": True, "version": "0.44.0", "vram_gb": 16, "node_types": full_types(),
             "models": {k: sorted(v) for k, v in ALL_FILES.items()}}
        f.update(kw)
        return f

    def test_ready(self):
        self.assertEqual(ab.check("generate.trellis2", self.facts(), TEMPLATE)["state"], "ready")
        self.assertEqual(ab.check("generate.trellis2", self.facts(), TEMPLATE)["preset"], "1024")

    def test_missing_file_names_file_folder_and_source(self):
        r = ab.check("generate.trellis2", self.facts(), TEMPLATE, pretend_missing={"trellis_2_shape_vae_bf16.safetensors"})
        self.assertEqual(r["state"], "nearly")
        self.assertEqual(len(r["fixes"]), 1)
        self.assertIn("models/vae", r["fixes"][0])
        self.assertIn("huggingface.co/Comfy-Org/", r["fixes"][0])

    def test_old_comfy_and_no_nodes(self):
        r = ab.check("generate.trellis2", self.facts(version="0.30.1", node_types=set()), TEMPLATE)
        self.assertEqual(r["state"], "not here")
        self.assertTrue(any("update ComfyUI to 0.34.0" in f for f in r["fixes"]))

    def test_down_and_stages_off(self):
        self.assertEqual(ab.check("rig.person", {"up": False})["state"], "not here")
        off = ab.stages_off(ab.route({}))
        self.assertIn("generate.model", [o["stage"] for o in off])
        self.assertIn("body.rig", [o["stage"] for o in off])

    def test_optional_abilities_without_a_workflow(self):
        for a in ("picture.delight", "picture.segment", "texture.repaint"):
            r = ab.check(a, self.facts(), TEMPLATE)
            self.assertEqual(r["state"], "optional, no workflow yet")
            self.assertEqual(r["fixes"], [])
            self.assertIsNone(ab.route({"c": {a: r}})[a])
            for k in ab.ABILITIES[a]["licence_keys"]:
                self.assertIsNotNone(licences.entry(k), k)
        self.assertNotIn("mesh.repaint (optional)", [o["stage"] for o in ab.stages_off(ab.route({}))])

    def test_small_card_starts_at_512(self):
        r = ab.check("generate.trellis2", self.facts(vram_gb=8), TEMPLATE)
        self.assertEqual(r["preset"], "512")
        self.assertIn("untested", r["note"])


class FindAndCheck(unittest.TestCase):
    def test_stand_in_and_nothing_at_another_address(self):
        si = StandIn(full_types() | {"UniRigLoadMesh", "MIALoadModel", "MIAAutoRig", "UpscaleModelLoader", "ImageUpscaleWithModel"},
                     {**ALL_FILES, "upscale_models": {"x4.pth"}})
        try:
            s = settings.load(Path(tempfile.mkdtemp()) / "none.json")
            s["connections"] = [settings.normal_connection({"name": "stand-in", "url": si.url}),
                                settings.normal_connection({"name": "gone", "url": "http://127.0.0.1:9"})]
            s["comfy"]["find_timeout"] = 1.0
            found = [f for f in connections.find(s) if not f.get("default")]
            res = connections.check_all(s, found)
            self.assertTrue(found[0]["up"])
            self.assertFalse(found[1]["up"])
            self.assertEqual(res["routes"]["generate.trellis2"], "stand-in")
            self.assertEqual(res["routes"]["rig.person"], "stand-in")
            self.assertIsNone(res["routes"]["rig.thing"])
            self.assertEqual(res["abilities"]["stand-in"]["texture.upscale"]["state"], "ready")
        finally:
            si.close()


class Lock(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.path = self.dir / "_card.lock"

    def test_protocol_matches_the_shared_one(self):
        with cardlock.CardLock(self.path, "test holder") as lk:
            d = json.loads(self.path.read_text(encoding="utf-8"))
            self.assertEqual(set(d), {"holder", "pid", "host", "since", "beat"})
            self.assertTrue(cardlock.state(self.path)["held"])
            lk._last = 0
            lk.beat()
        self.assertFalse(self.path.exists())
        self.assertEqual(json.loads(self.path.with_suffix(".released").read_text())["holder"], "test holder")

    def test_waits_for_a_live_holder_then_gives_up(self):
        self.path.write_text(json.dumps({"holder": "other program", "pid": os.getppid() or 1, "host": "elsewhere",
                                         "since": "now", "beat": time.time()}))
        lk = cardlock.CardLock(self.path, "polysmith", wait_minutes=0.02, poll=0.2)
        t0 = time.time()
        with self.assertRaises(cardlock.CardBusy):
            lk.acquire()
        self.assertGreater(time.time() - t0, 1.0)
        self.assertEqual(json.loads(self.path.read_text())["holder"], "other program")   # untouched

    def test_takes_over_a_stale_holder(self):
        self.path.write_text(json.dumps({"holder": "crashed", "pid": 1, "host": "elsewhere", "since": "then",
                                         "beat": time.time() - 3600}))
        with cardlock.CardLock(self.path, "polysmith", wait_minutes=0.05, poll=0.1):
            self.assertEqual(cardlock.state(self.path)["holder"], "polysmith")


class Queue(unittest.TestCase):
    def test_waits_for_others_then_runs_once_and_frees(self):
        si = StandIn(full_types(), ALL_FILES)
        si.queue_others = 2
        try:
            lockfile = Path(tempfile.mkdtemp()) / "_card.lock"
            conn = settings.normal_connection({"name": "stand-in", "url": si.url, "lock_file": str(lockfile)})
            q = Polite(conn, settings.DEFAULTS, say=lambda m: None)
            q.poll = 0.1
            t0 = time.time()
            entry = q.run({"1": {"class_type": "X", "inputs": {}}}, "test job", timeout_sec=30)
            self.assertIn("outputs", entry)
            self.assertEqual(len(si.prompts), 1)
            self.assertEqual(si.freed, 1)
            self.assertEqual(si.queue_others, 0)               # it looked until the other job was gone
            self.assertFalse(lockfile.exists())                 # the lock was given back
            self.assertLess(time.time() - t0, 25)
        finally:
            si.close()

    def test_out_of_memory_is_named_and_not_retried(self):
        si = StandIn(full_types(), ALL_FILES)
        si.history_status = {"status_str": "error", "messages": [["execution_error", {
            "node_type": "Trellis2ShapeStage", "node_id": "7", "exception_type": "torch.OutOfMemoryError",
            "exception_message": "CUDA out of memory. Tried to allocate 2.00 GiB"}]]}
        try:
            conn = settings.normal_connection({"name": "stand-in", "url": si.url})
            q = Polite(conn, settings.DEFAULTS, say=lambda m: None)
            with self.assertRaises(OutOfMemory):
                q.run({"1": {"class_type": "X", "inputs": {}}}, "test job", timeout_sec=30)
            self.assertEqual(len(si.prompts), 1)
        finally:
            si.close()

    def test_key_and_prefix_for_a_hosted_service(self):
        c = Comfy({"url": "https://cloud.example", "key": "k", "api_prefix": "/api"})
        req = c._req("/system_stats")
        self.assertEqual(req.full_url, "https://cloud.example/api/system_stats")
        self.assertEqual(req.get_header("X-api-key"), "k")


class Ledger(unittest.TestCase):
    def test_unread_blocks_and_phases_1_to_3_are_read(self):
        led = licences.load()
        self.assertFalse(licences.check(["trellis2", "quadloom_paper"], led)["ok"])
        self.assertFalse(licences.check(["riganything"], led)["ok"])
        self.assertTrue(licences.check(["trellis2", "dinov3", "naf", "birefnet", "comfyui"], led)["ok"])
        self.assertEqual(licences.unread(led, {1, 2, 3}), [])
        self.assertTrue(all("patent_look" in e for e in led["entries"]))
        keys = [e["key"] for e in led["entries"]]
        self.assertEqual(len(keys), len(set(keys)))


class Housekeeping(unittest.TestCase):
    def test_commit_check(self):
        self.assertTrue(commit_check.problems("Adds a thing\n\nCo-Authored-By: someone <x@y>"))
        self.assertEqual(commit_check.problems("Polysmith can now find every ComfyUI and say what each can do."), [])

    def test_settings_defaults_and_default_addresses(self):
        s = settings.load(Path(tempfile.mkdtemp()) / "none.json")
        urls = [c["url"] for c in settings.all_connections(s)]
        self.assertEqual(urls[-2:], ["http://127.0.0.1:8188", "http://127.0.0.1:8000"])

    def test_a_run_leaves_its_folder(self):
        with log.run("selftest", ["selftest"], echo=False) as r:
            r.say("hello")
            r.result({"n": 1})
        for f in ("command.json", "output.log", "result.json"):
            self.assertTrue((r.folder / f).exists(), f)
        self.assertTrue(log.day_log_path().exists())

    def test_children_keep_caches_local(self):
        e = paths.env_for_children({})
        for k in ("PIP_CACHE_DIR", "UV_CACHE_DIR", "HF_HOME", "TEMP", "MPLCONFIGDIR"):
            self.assertTrue(e[k].startswith(str(paths.local())), k)


if __name__ == "__main__":
    paths.apply_env()
    unittest.main(verbosity=2)
