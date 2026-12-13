# Build S · A photo editor's tools, when one is there

One build, cut on 2026-12-12 beside Build R. Polysmith reads portraits with small rules of its own (a hair mask grown
from colour, light taken off skin by a smoothed average). A free photo editor with a command line, the Photographic
Studio (GPL-3.0, run as a separate program), reads the same pictures with stronger tools: a person cut-out that
decides, and a skin model. This build lets Polysmith use them **when they are there, and lose nothing when they are
not**.

## Rules for this build

Build F's and Build R's rules stand (public repository, no commit, nothing deleted, no PyTorch here, quick tests,
every .bat whole, logging, ledger before code, small additions to shared files, no block built blind). Added:

- **Optional, always.** Every ability here has the present rule as its other route. With no Studio the result, the
  tests and the gate are exactly what they are today. Nothing in `install.bat`, `fetch.bat` or the doctor fails for
  want of it.
- **A separate program.** The Studio is run through its command line and read through the one JSON line it prints.
  None of its code is imported or copied. Its path is the owner's and lives only in `local\settings.json`.
- **Polysmith installs nothing into it.** If an ability needs one of the Studio's optional features, the card says
  which, and that it is installed from the Studio's own Optional features page.
- **Its doubt is kept.** The Studio says how sure it was (`warnings`, `band_share`, `envelope_coverage`,
  `confidence`). A doubtful answer falls back to the rule, and the stage says which route made the result and why.
- **Other sessions are building.** R0, R1, R3 and R4 are open. New code goes in new files; a lane's own file gets one
  small switch at the call, and if that file is being edited by its session, the switch is written into this build's
  Done note for that session to place instead.

**Needs:** build F as built; a Studio at version 0.1.22 or later for S1 and S2 (the decided person cut-out); the Studio's `skin` command for S3
(not built at the time of writing).
**Read first:** this file; `docs\BUILD_REFINE.md` (rules, R1.4, R2, R3.1, R4); `polysmith\skin\delight.py`
(`model_route`: the pattern for a command named in settings); `polysmith\hair\portrait.py` (`hair_mask`);
`polysmith\skin\source.py`; `polysmith\skin\layers.py` (K8); the Studio's `docs\CLI.md` ("The contract", "Cut-outs of
people").

---

## Block S1 · The route

**Folders:** `polysmith\studio.py` (new), `polysmith\settings.py`, `polysmith\doctor.py`, `polysmith\licences.json`,
`polysmith\web\` (the Connect page's card), `tests\`, `docs\COMFYUI.md` or a new `docs\STUDIO.md`,
`docs\RESEARCH_LEDGER.md`.

- **S1.1, found, never guessed.** `local\settings.json`: `"studio": {"cli": "<path to studio-cli.bat or a python -m
  studio command>"}`. Looked for there, then on PATH, then in `search_folders`. Not found is not a fault.
- **S1.2, one way to call it.** `studio.run(args, out_dir, timeout)` adds `--json --out <the stage's own folder>`,
  runs it with the children's environment (caches and temporary files under `local\`), reads exactly one JSON object
  from standard output, sends standard error to the run's log, and returns the object. Exit 0 all worked; 1 some
  failed (read `problems`); 2 the call itself was wrong (a fault here: report it). A hang ends at the timeout and is
  said by name. Paths are always read from the JSON (`outputs[].output`), never built.
- **S1.3, what it can do.** `studio.abilities()` asks once (`schema --json`, `features list --json`, kept for the
  session): `picture.person_cutout` ready, nearly (which optional feature is missing) or not here;
  `picture.skin_split` the same (ready only when the schema lists the `skin` command).
- **S1.4, shown.** The doctor prints one line (optional; ready / nearly / not here, with the fix). The Connect page
  gets a card like a ComfyUI's.
- **S1.5, the books.** Ledger entry and `licences.json` (GPL-3.0, a separate program; the pictures belong to whoever
  made them). Each stage's record and the `.prov.json` name the route and the Studio's version.
- **S1.6, tests** with a stand-in command (a few lines of Python printing canned JSON): found and not found, exit 0,
  1 and 2, two JSON lines, no JSON, a timeout, a path with spaces.

**Done when:** with the setting absent every test and gate set gives the same numbers as before; with it present the
doctor and the Connect card say ready, and one real `find --what size` call returns through `studio.run`.

## Block S2 · The portrait's person, hair and skin, decided

**Folders:** `polysmith\picture\masks.py` (new), `polysmith\ops.py` (one op), one switch each in
`polysmith\hair\portrait.py` and `polysmith\skin\source.py`, `tests\`, `docs\HAIR.md`, `docs\START_PICTURE.md`.

- **S2.1, the reading.** Op `picture.read_person` on a head's or body's start picture: the Studio's
  `cutout --person` (the whole person, `--make mask` and `--make trimap`), `cutout --person hair --make mask`,
  `cutout --person skin --make mask`, and `find --what bodies`. Kept as one stage of the asset: four masks at the
  picture's own size, the numbers, the route. Run once per picture, then read from the stage.
- **S2.2, the check before use.** Refused (the rule used instead, and said) when the Studio warns, when
  `envelope_coverage` is under a set share, when the hair mask does not touch the region above the brows that the
  landmarks give, or when the face oval is not inside the person.
- **S2.3, hair.** `hair.portrait.hair_mask` takes the decided mask when the stage holds one. The portrait's
  background no longer has to be one plain colour. `stats`, `colour`, `outline` and `scalp_seen` are unchanged and
  read the new mask. The stage records `mask_from: studio | rule`.
- **S2.4, the start picture's checks.** `skin.source`'s `skin_showing` and `hair_over_face` are measured from the
  masks when they are there. A new check for a body's picture (R3.1's rule) from the body parts: hair on the
  shoulders, arms against the sides, something loose hanging; offered as `picture.masks.body_start_checks()` for the
  body lane to call.
- **S2.5, offered, not wired.** The same stage gives the head's bake a hair-free, background-free weight (R1.4) and
  the body lane a hair region to take off (R3.3). Those lanes are open in other sessions; this block writes the
  helper and a line in each lane's doc, and does not edit their steps.
- **S2.6, seen.** On each of the four subjects in `local\`: the rule's hair mask and the decided one drawn over the
  portrait side by side (a sheet in `local\run\`), read by the session; the Hair set's outline number with each
  mask, written down. A mask that is worse on a subject is a finding, not a failure to hide.
- **S2.7, tests:** canned masks through S1's stand-in: used when sound, refused on each of S2.2's grounds, the rule's
  numbers untouched when absent.

**Done when:** the four sheets have been read and what was seen is written in the Done note; hair likeness runs from
the decided mask on all four with the route recorded; and every test passes with the Studio absent.

## Block S3 · Skin read by a skin model (waits for the Studio's `skin` command)

**Folders:** `polysmith\skin\delight.py` (a third route), `polysmith\skin\tone.py`, `polysmith\skin\layers.py` (one
optional argument), `tests\`, `docs\SKIN.md`. Best built with or after R2.

- **S3.1, route `studio` in `skin.delight`.** The Studio's `skin PICTURE --make albedo,shading,shine,confidence`:
  the skin's own colour with shading and shine taken out by a model of skin, where the rule can only smooth. Used
  when its confidence is over the limit; otherwise the rule, and said. `shine_left` and `shadow_edges` judge the
  routes side by side, as they do now for route `model`.
- **S3.2, the tone** is measured on that colour, and the Studio's own two pigment directions for this face are passed
  to `layers.split(rgb, basis=...)` when it reports them as sound. The fixed directions stay the default.
- **S3.3, seen and judged** on the first subject: the Skin set's stills with each route, R0.2 and R0.6, the close-up
  of forehead and nose read beside the portrait.

**Done when:** the Skin set passes with route `studio` on the first subject, the stills have been read, and with the
Studio absent nothing has changed.

## Order

S1 then S2, one session, now. S3 when the Studio's command exists.
