# Performance (Phase 6, build F block D)

A head or a person made to sing, speak, look about and move, from words and a sound or from film. Every operation is a
new stage (a checkpoint first, nothing deleted) holding `model.glb` (the source with one animation in it),
`perform.json` (the engine kit's track file), `line.wav` (the sound, when there is one) and `measures.json`.

| Operation | What it does |
|---|---|
| `perform.sing` | a sung line to the head's shapes: words to phonemes, phonemes to the 15 visemes, vowels held for the note, consonants short at its edges, the jaw with the sound's loudness, neighbours blended, a breath before each phrase, long notes never still; the eyes alive with it |
| `perform.speak` | the same for speech (shorter vowels) |
| `perform.eyes` | the eyes alone: blinks at a living rate, small jumps of the gaze, the lids following the gaze, a look-at target |
| `perform.face` | a film of a face to the 52 shapes per frame (MediaPipe on the computer that has it), smoothed, from neutral, blinks kept sharp |
| `perform.fingers` | a film of hands to the fingers' bends, as a clip on a person in the shared bone layout |
| `perform.body` | a pass over a body's per-frame joints: smoothed (one-euro, Savitzky-Golay), set on the floor, the feet held while planted |
| `perform.gate` | the Performance set in the game engine: stills at the marked times with the word under each, and a film of the whole line with its sound by the engine's own movie writer; measured first |

## The words

`words` is a list of `{"word", "start", "end"}` (seconds), or a file holding `{"words": [...], "sound": "line.wav"}`.
With neither, `local\perform_subject.json` (this computer only) is read; with nothing there a made line with a made
sound is used, so the chain always runs. Other sound forms go through ffmpeg when it is on the computer.

Phonemes come from Polysmith's own rules. A pronouncing dictionary is used only when it is at
`local\perform\dictionary.txt` and its ledger entry (`cmudict`) has been read and allows it; until then the rules are used.

## What is measured

Every word's mouth shape within 40 ms of its time; no weight jumping more than 0.5 in a frame; the mouth shut on P, B and
M; the eyes blinking. Each fail is said by name.

## In a game

`perform.json`: `fps`, `frames`, `tracks` (shape name to one weight per frame), `eyes` (`yaw_deg`, `pitch_deg` per
frame), `marks` (named moments), `sound`. The engine kit's player (`polysmith_player.gd`) plays it with its sound on a
person set up by the kit; `person.deliver` puts the newest performance beside the delivered person. See `docs\KIT.md`.

## Not yet run

The engine (the Performance set's stills and film) and MediaPipe's film paths have not run in this build; the
processor-side measures have. `finish_test.bat` runs the sung line and its set.

## Build R, R0: the set draws through the kit's shared scene, and the mouth is judged

With the kit (always, in Polysmith's own runs) the Performance set draws through `polysmith_look_scene.gd`: the light
from its one file of presets, the head dressed by the kit's person script, the grey card (`card.png`) after the marks.
Then, on the stills as the engine drew them (before the word is written under them): R0.2 (black, clipped white inside
the outline), and the mouth (`polysmith\perform\look_perform.py`): on every open mark the opening's centre against the
face's middle (over 6% of its width fails) and its wedge, the top edge's tilt against the bottom's (over 9 degrees fails:
an open jaw pulled to one side). The teeth's run across the opening is measured and said, not judged: from a still it
reads the pale inner edge of the upper lip as teeth, so the row is left to a measure on the file (the teeth against the
lips' line).

## Build Q (2026-12-14)

The mouth is read only from a dark opening that reaches the face's middle: with lips shut at rest there is none, and the mark is not judged for the jaw.

## Build Q2 (2026-12-14)

The open jaw is carried at one size round the mouth and its lining kept behind the skin (docs\HEAD.md). On the first
subject the open marks no longer show a red shape under the lower lip. Seven marks fail on the jaw leaving the middle
(four before): the opening is narrower, and the head stands 9 degrees turned in its own file.
