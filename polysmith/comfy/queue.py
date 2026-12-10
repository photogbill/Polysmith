"""Sharing the card politely. ComfyUI runs one job at a time from its own queue; Polysmith:

  * sends one job per connection at a time (a slot file per connection under local\\run\\, the card lock's protocol);
  * looks at the queue first and, by default, waits while someone else's jobs are in it;
  * takes the connection's card lock file first, when the settings name one (shared with another program);
  * beats the lock while it waits for ComfyUI;
  * asks ComfyUI to put its models away after a heavy job, when the settings say so;
  * recognises out-of-memory from ComfyUI's own words and never simply retries it (the caller steps down by rule);
  * on a timeout interrupts and takes only its own request out of the queue, never anyone else's.

Phase 0 builds and tests this; generation jobs themselves start in later builds.
"""
from __future__ import annotations

import hashlib
import time
import uuid
from contextlib import ExitStack
from pathlib import Path

from .. import paths
from .api import Comfy, OutOfMemory
from .cardlock import CardBusy, CardLock


def slot_path(conn: dict) -> Path:
    h = hashlib.sha1(str(conn["url"]).encode("utf-8")).hexdigest()[:10]
    return paths.local() / "run" / f"comfy_slot_{h}.lock"


class Polite:
    def __init__(self, conn: dict, s: dict, say=print, shares_card_with: list[dict] | None = None):
        self.conn = conn
        self.c = Comfy(conn)
        cs = s.get("comfy") or {}
        self.wait_for_others = bool(cs.get("wait_for_others", True))
        self.free_after_heavy = bool(cs.get("free_after_heavy", True))
        self.wait_minutes = float(cs.get("wait_minutes", 24 * 60))
        self.say = say
        if shares_card_with is None:              # the settings name the other ComfyUIs on this card by address
            known = {c["url"]: c for c in s.get("connections") or []}
            shares_card_with = [known.get(str(u).rstrip("/"), {"url": u}) for u in conn.get("shares_card_with") or []]
        self.shares = [Comfy(x) for x in shares_card_with]
        self.holds_while_up = {Comfy(x).url for x in shares_card_with if x.get("holds_card_while_up")}
        self.poll = 5.0

    def others_on_card(self) -> str:
        """'' when no other ComfyUI that shares this card has work in its queue."""
        for o in self.shares:
            if o.url in self.holds_while_up and o.is_up(timeout=2):
                return f"{o.name} is running (it holds the card while it is up)"
            n = o.queue_count(timeout=4)
            if n:
                return f"{o.name} has {n} request(s) on the card"
        return ""

    def wait_for_queue(self, mine: str | None = None, beat=None) -> float:
        """Wait while someone else's jobs are in this ComfyUI's queue. Returns the seconds waited."""
        if not self.wait_for_others:
            return 0.0
        t0 = time.time()
        told = 0.0
        while True:
            q = self.c.queue(timeout=8)
            theirs = [x for x in q["running"] + q["pending"] if not mine or x.get("client_id") != mine]
            if not theirs:
                return time.time() - t0
            if time.time() - t0 > self.wait_minutes * 60:
                raise CardBusy(f"{self.c.name} kept other work in its queue for {self.wait_minutes:.0f} minutes")
            if time.time() - told > 300:
                self.say(f"waiting: {self.c.name} has {len(theirs)} job(s) of someone else's in its queue")
                told = time.time()
            if beat:
                beat()
            time.sleep(self.poll)

    def run(self, prompt: dict, holder: str, timeout_sec: int = 3600, heavy: bool = True) -> dict:
        """Send one job politely and wait for it. Raises OutOfMemory (never retried here), CardBusy, TimeoutError."""
        client = "polysmith-" + uuid.uuid4().hex[:12]
        with ExitStack() as stack:
            slot = CardLock(slot_path(self.conn), f"{holder} (slot)", wait_minutes=self.wait_minutes, log=self.say)
            stack.enter_context(slot)
            lock = None
            if self.conn.get("lock_file"):
                lock = CardLock(Path(self.conn["lock_file"]), f"Polysmith: {holder}", wait_minutes=self.wait_minutes,
                                log=self.say, others_busy=self.others_on_card)
                stack.enter_context(lock)
            beat = (lambda: (slot.beat(), lock.beat())) if lock else slot.beat
            self.wait_for_queue(beat=beat)
            self.say(f"sending to {self.c.name}: {holder} ({self.c.memory_line()})")
            try:
                entry = self.c.run(prompt, timeout_sec, on_wait=beat, client_id=client)
            except OutOfMemory:
                self.say(f"{self.c.name} ran out of memory on {holder}; not retried - the job steps down by rule")
                if self.free_after_heavy:
                    self.c.free()
                raise
            if heavy and self.free_after_heavy:
                self.c.free()
            return entry
