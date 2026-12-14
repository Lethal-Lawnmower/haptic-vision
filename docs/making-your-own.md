# Making your own sounds and ideas, and hooking into games

Written 2026-12-13. Recipes for particular feelings are in
[haptics-guide.md](haptics-guide.md); this is how to build and connect new ones.

## The three parts
1. An **effect** is a short piece of vibration: 48,000 numbers a second, from -1 to 1, in
   two columns (left hand, right hand). An effect is often made as a pair: one version to
   feel and a higher one to hear.
2. An **idea** is a small program that watches the controller and decides which effects to play.
3. The **runner** connects an idea to the real controller. You rarely need to change it.

## Making an effect
Import the building blocks from `haptic_vision/ideas/base.py`:

| Block | What it gives |
|---|---|
| `tap(hz, fade, strength, side)` | One hit. Low hz is a thud, high is a tick. A short fade is dry, a long one rings. |
| `place(mono, side, strength)` | Puts any one-column effect in a hand. |
| `joined(a, b)` | One after another. |
| `layered(a, b)` | At the same time. |
| `rest(seconds)` | Silence between parts. |
| `air(random, seconds, hz, breadth, side)` | A soft puff. |
| `click()`, `unclick()`, `clunk()`, `chime()`, `failure()` | Ready-made (feel, sound) pairs. |

Side is 0 for left, 0.5 for both, 1 for right. From `haptic_vision/textures.py`, `struck`
makes hits from several pitches, `grains` makes sand, gravel and shards, and `rushing_air`
makes wind.

What has worked so far:
- Keep what is felt between about 60 and 330 Hz. Make the heard version about 4 times higher.
- A hit needs a start of a few thousandths of a second at most, or it turns to mush.
- Make things differ by pitch, length and number of taps, not only by strength.
- Leave gaps. Silence makes the next hit feel stronger.
- Two or three things at once is the limit.

## Making an idea
Put this in a new file, `haptic_vision/ideas/mine.py`:

```python
from .base import LEFT, RIGHT, Idea, chime, tap


class Knock(Idea):
    number, name = 46, "knock"
    summary = "Each trigger knocks in its own hand."
    how = "Pull a trigger. Circle leaves."
    settings = {"pitch": (140.0, 60, 330, "higher is sharper")}  # normal, lowest, highest, note

    def begin(self, player, out):
        self.was = (False, False)

    def step(self, player, out):
        now = (player.left > 0.5, player.right > 0.5)
        for before, after, side in zip(self.was, now, (LEFT, RIGHT)):
            if after and not before:
                out.play(tap(self.config["pitch"], 0.03, 1.0, side))
        self.was = now
        if "circle" in player.pressed:
            out.play(*chime())
            return True  # finished
        return False


IDEAS = [Knock]
```

Then:
1. In `haptic_vision/ideas/__init__.py`, add `mine` to the import and `*mine.IDEAS` to the list.
2. Add its settings to `ideas.toml`: a `[knock]` line, then `pitch = 140.0`.
3. In `tests/test_ideas.py`, raise the count in `test_every_number_is_there_once`.
4. Run the tests: `.venv/bin/python -m unittest discover -s tests`. One test tries every
   idea with random handling, and another checks that `ideas.toml` matches the code. To
   write a fresh `ideas.toml`, which **replaces your changed values**:
   `.venv/bin/python -c "from haptic_vision.ideas import runner; runner.CONFIG.write_text(runner.normal_file())"`
5. Try it: `./haptic-vision idea knock`.

`step` runs up to about 250 times a second, so it must be quick. `player` has: `heading`, `nose`
and `lean` in degrees; `turn_speed` and `nose_speed`; `left` and `right` trigger pulls from
0 to 1; `stick`; `buttons` held; `pressed` just now; and the time, `now`.

`out` can do four things:
- `out.play(felt, heard)`: an effect, now.
- `out.drone(hz, strength, side, wobble)`: a steady tone that stays until changed.
- `out.lock(effect)`: a trigger effect from `triggers.py`. `OFF`, `LOCKED` and `GUN` are ready-made.
- `out.say(text)`: a line of text in the terminal. It is not speech.

For something that only plays, use `Scene` instead of `Idea` and write `script()`; see
`Colours` in `wild.py`.

## Hooking into a game
The game has to tell you what happened. That normally means a mod, a script interface or a
log file. Reading the picture on screen is a last resort.

**From a game or mod in C, C++ or C#, on Windows or Linux:** use the library in [native/](../native/README.md). The ways
below are for Linux.

**From Python:** keep one stream open and play into it.

```python
from haptic_vision.live import LiveHaptics
from haptic_vision.ideas.base import tap

with LiveHaptics() as haptics:
    haptics.play(tap(160, 0.014, 0.8, 0.2))
```

**From any other language:** start
[examples/from_another_program.py](../examples/from_another_program.py) from the mod, wait
for it to print `ready`, then write one line per event: name, side, strength. For example
`land 0.2 0.8`. Add your own events to `EVENTS` in that file.

**Gems for Bejeweled:** `ideas/gems.py` holds its own board, so it is a design to copy, not
a plug-in. From the game you need: which cells were cleared, how far each gem fell and
where it landed, the chain number, and the gem under the cursor. `explosion(cells, chain)`,
`landings(moved)` and `gem_touch(kind, side)` turn those into effects.

Things to know:
- The DualSense must be on a USB cable. Over Bluetooth this method has no motor sound channels.
- Steam takes the motors. Close it, or turn off its controller support for that game.
- The game must not send its own vibration or trigger effects, or the two will fight.
- Adaptive triggers must be released at the end; `with Triggers() as controls:` does that.
- Project rule: if a mod speaks, it speaks through Prism. Haptics support speech; they do not replace it.
- The first real game is [Bejeweled 3](bejeweled.md), still being tested. The example has not been tried with a real controller.
