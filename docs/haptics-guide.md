# How to make haptics on the DualSense

Everything learned by feel up to 2026-12-13, so it can be rebuilt elsewhere. The
code is in `haptic_vision/feel.py` (songs) and `haptic_vision/textures.py` (motions
and ground). "Confirmed" means the user said it felt good; the rest has been
played but not judged, or not played at all, as marked.

## The basics

- Over USB the controller is a 4-channel, 48 kHz sound device. Channel 3 is the
  left motor and 4 the right. Send ordinary audio there; keep 1 and 2 silent.
- Close Steam first: it can take the motors away.
- Raise the controller's own ALSA volume ("PCM Playback Volume") while playing.
- Aim most of the energy at 60-400 Hz, centred near 250 Hz. Nothing below 20 Hz.
- Build sounds from clean parts. Recordings squeezed or pitch-shifted to fit
  (the Wilhelm scream) felt "horrible".

## Songs (confirmed)

1. Move the whole song by whole octaves until the melody's middle is near 250 Hz.
2. Play each note in three layers: felt pitch at 1.0, one octave up at 0.6, two
   octaves up at 0.35.
3. Shape each note: 3 ms attack, fade to 45 percent with a 120 ms time constant,
   12 ms release, 20 ms gap. Repeats then feel like separate taps.
4. Backing in the left hand at 0.7, melody in the right at 1.0.
5. Limit gently (tanh, drive 2), then scale to full strength.
6. If one passage is far louder than the rest, level the sections (`--level`).

Command: `./haptic-vision play SONG --volume 1 --split`

## Motions (played, not yet judged in words)

| Motion | Command | Recipe |
|---|---|---|
| Swoosh | `./haptic-vision texture swoosh` | 0.9 s sweeps. Smooth noise 25 Hz wide around a moving pitch, 90 Hz at the ends and 320 Hz mid-swing. Strength peaks mid-swing. Crosses hands in the middle 60 percent. |
| Swish | `./haptic-vision texture swish` | The same in 0.4 s, back and forth. |
| Circle | `./haptic-vision texture circle` | 1.4 s a turn, noise 12 Hz wide. Left and right by balance. Near is strong and 300 Hz; far is 30 percent strength and 110 Hz. |
| Spring | `./haptic-vision texture spring` | Both hands. Squeeze 0.45 s, rising 80 to 180 Hz and getting stronger; then a snap and a wobble: pitch swings 110 Hz either side of 170 Hz, strength swings with it, about 10 swings a second slowing to 6.5, dying away with a 0.38 s time constant. |
| Ball (user: "also pretty good") | `./haptic-vision texture ball` | Short thuds (28 ms fade, pitch dropping to about 95-135 Hz). First gap 0.8 s; each bounce keeps 80 percent of the gap and strength until gaps reach 45 ms. Second ball crosses left to right. |

Crossing hands uses equal-power balance (cosine left, sine right), so the strength
does not dip in the middle. Narrow noise feels like moving air; a plain tone would
feel like a buzz.

To point in a direction, use one swoosh toward that side, or stop the circle at an
angle. Idea only; not tested.

## Sound and feel together

`./haptic-vision texture wind`: 14 s of gusts on the headset and the controller at once.
One random gust curve and one left/right curve drive both. Heard: a thin whistle at
420-1270 Hz in broad air noise. Felt: the same air at 80-280 Hz. The user
liked the biggest gust best: heard up to about 1130 Hz while felt up to about 240 Hz,
then both falling. `gusts` repeats that shape (1.3 s up, 2 s down). Sharing the curves
is what should make them feel like one thing. The headset level is kept low so a
screen reader stays clear. Headset delay may matter for sharp hits; not measured.

`./haptic-vision texture train`: each rail joint gives four hits, da-dum (front wheels, left
hand) then da-dum (rear wheels, right hand). Hits sit at 0, 12, 50 and 62 percent of
the distance between joints, so the rhythm tightens as the train speeds up from 0.6
to 1.65 joints a second. Felt hits are 95 and 220 Hz over a 62-107 Hz rumble; heard
clacks are 190, 560 and 1240 Hz. The user called this "perfect".

`train-journey` (user: "also perfect") adds: a whistle chord (heard 311, 370, 466,
554 Hz; felt 155, 185, 233 Hz); brakes as a 1750-1400 Hz squeal heard and a 210 Hz
shudder pulsing 27 times a second felt; a hiss and a last lurch at the stop.

`train-passing` (user: "also perfect"): everything shares one nearness curve and
one left-to-right curve. The whistle drops from 1.07 to 0.93 of its pitch as the
engine goes by, which is what tells you it has passed.

## Instruments (played, not yet judged)

Felt notes sit an octave below what is heard. Instruments differ by start, fade and
roughness, not pitch:

| Instrument | Start | Then |
|---|---|---|
| Piano | 110 Hz knock, 8 ms | Clear tone fading in two stages (0.18 and 0.9 s) |
| Guitar | Sharp 330 Hz snap, 4 ms | Several overtones; the high ones die first |
| Violin | Swells in over 90 ms | Stays strong; vibrato 5.6 a second, bow grip 43 a second; each stroke crosses the hands |
| Drums | Kick: 180 to 70 Hz drop, both hands | Snare: short rough burst, right. Hi-hat: 340 Hz tick, left |

Piano and guitar put the bass in the left hand and the tune in the right.

### A whole song as a band (user: "fantastic")

`./haptic-vision play SONG.mid --volume 1 --band`. The MIDI instrument number picks the feel:
0-15 piano, 24-31 guitar, 32-39 bass (round 3 ms thump that holds), 40-55 violin, the
rest brass (12 ms bite, then steady and bright). Melody right, backing left at 0.6.
Drums on the usual channel: kick in both hands, snare and hi-hat left, so they do not
cover the melody. Each side is limited on its own.

## Scenes (user: "awesome")

- **Thunderstorm:** rain is sparse 190-420 Hz grains, separate in each hand. Thunder is
  uneven 68 Hz noise rolling across the hands; a close strike adds a double crack at
  210 Hz first.
- **Car:** tones at the engine's firing rate (revs a minute / 30) and its multiples, with
  a dip and a clunk at each gear change.
- **Helicopter:** 78 and 165 Hz chopped 10.5 times a second, with one nearness curve and
  one left-to-right curve.
- **Scream:** the real recording is heard; the hands get one gliding tone at its pitch
  divided by 5.5, with its loudness. This replaces the failed layered recording.

- **Swinging on a vine or whip** (user, rough and smooth: "both of those are great"): side is
  the place in the swing. A 68-143 Hz tone (whip 95-170) whose strength follows speed squared,
  so it is nearly gone at the top. A puff of air crosses the middle. Vine creak: knocks at
  150-215 Hz whose gaps grow from 16 to 75 ms. Roughness is extra grains on top: 85-320 Hz,
  4-13 ms for bark; 170-420 Hz, 2-6 ms for braid; more and stronger under load.

- **Bouncing** (2026-12-13, not judged yet; `bouncing.py`): land with a thump, sink in while
  pitch and strength rise together, wobble on letting go, then silence in the air. Time in
  the air follows the square root of the height. Each kind is one `Spring(...)` line:

| Kind | Sinks in for | Pitch, slack to tight | Wobble after | Extra |
|---|---|---|---|---|
| Trampoline | 0.36 s | 70-175 Hz | 11 a second | Air rushes up before each landing |
| Pogo | 0.17 s | 120-290 Hz | 19 a second | Five coil clicks; hops from hand to hand |
| Jelly | 0.30 s | 60-120 Hz | 6.5 a second | Rocks between the hands, hardly any silence |

- **Rolling** (user: "that's great"): one heavy place comes round each turn, so the
  beat slows as it does (2.2 to 2.6 turns a second at first). Pitch and strength follow speed, the side
  follows the path with a small sway each turn, and it rocks back and forth to a stop. The
  barrel adds three wooden knocks a turn and light gravel; the jelly is only soft swells.

- **Dog digging** (2026-12-13, not judged yet; `digging.py`): paws take turns, 6 to 8 scoops a
  second. Each is three claw ticks, sand grains over an 80-105 Hz body, then a light spray. Bursts of
  9, 13 and 17 with sniffs between them, lower as the hole deepens; a hollow knock, then a wagging tail.
- **Drill** (not judged yet): a 235 Hz motor that sags to about 135 Hz under load, with a flutter at a seventh of
  its pitch. Sand grains while it cuts, gravel and kicks in the stony layer. Breaking through is
  one thud, then the load vanishes and the motor races.

## Triggers (user: "awesome")

Adjust them in [`haptics.toml`](../haptics.toml), then run `./haptic-vision triggers`. A wrong
value is refused with a message naming the setting and its range.

| To get | Change |
|---|---|
| A lighter bow, easier on the hand | `[bow] stiffness` to 3-4 |
| A short bow | `[bow] draw_percent` to 50 |
| A hair trigger | `[gun] wall_start = 2`, `wall_end = 3`, `stiffness = 3` |
| A heavy revolver | `[gun] wall_start = 4`, `wall_end = 8`, `stiffness = 8` |
| A slow heavy machine gun | `[machine_gun] shots_a_second = 6` |
| A minigun | `[machine_gun] shots_a_second = 25`, `kick = 0.6` |
| Triggers only, quiet hands | every `kick`, `snap` and `swish` to 0 |

Only the normal values have been felt; the variations above are suggestions.

Set with USB output report 0x02, right trigger at byte 11 and left at 22, flags 0x04
and 0x08 in byte 1. Never set flags 0x01 or 0x02: they take the motors from audio.

| Feel | Effect | With it in the hands |
|---|---|---|
| Bow | 0x21, resistance rising zone by zone from 1 to 8 | String snap at 210/222 Hz and a swish when let go after 75 percent |
| Gun | 0x25, wall from zone 3 to 6, strength 8 | Blast past 72 percent |
| Machine gun | 0x26, kickback from zone 3, 11 a second | A small blast at the same rate |

`live.py` keeps a stream open and feeds it 5 ms at a time, so effects start at once.
Use it, not `play_signal`, for anything that reacts to a player.

## Healing (result pending)

`./haptic-vision scene healing`: six clicks from left to right as the balls are set down,
then the jingle split between the hands over a soft 82 Hz glow that drifts side to side,
bells on the headset, a puff of air, and two calm heartbeats. Uses the private MIDI file.

## Aiming by feel (user: "perfect")

`./haptic-vision finder`. Three senses, one job each: the side that pulses says which way,
the speed of the pulses says how far, and the trigger says yes or no (locked stiff
until you are on target). On target is a low double beat in both hands, so it cannot
be mistaken for a searching pulse. Turning is measured around true vertical using
gravity, so tilting the controller does not count as turning.

Uses in a game, not built: aiming at an enemy, facing a door, following a path.

## Ground

The user called the sand, gravel, wood and metal walks "awesome" (2026-12-13).
Whether they can be told apart without a label is not tested yet.

Loose ground is many tiny random taps ("grains"), not a tone. Each grain is a
fading tap with a random pitch and strength, mostly small with a few big ones.
Density over time makes the step: sink in, settle, push off the toe.

| Ground | State | Recipe |
|---|---|---|
| Sand | Played: `sand-walk`, `sand-drag` | Grains 110-420 Hz, 3-10 ms, up to about 900 a second; step 0.34 s; soft 75 Hz landing at 0.5 |
| Gravel | Played: `gravel-walk` | Fewer, bigger grains: 80-300 Hz, 8-25 ms, about 130 a second; hard 65 Hz landing at 1.6 |
| Snow | Starting point, not built | Dense small grains, slower sink (about 80 ms), a low creak under them |
| Grass | Starting point, not built | Light smooth noise like a short swish, few grains, faint landing |
| Wood | Played: `wood-walk` | No grains: heel knock at 125 and 230 Hz (30 and 10 ms fades), toe knock 0.1 s later at half strength |
| Metal | Played: `metal-walk` | One sharp hit, then 310 and 326 Hz ringing together with a 220 ms fade, so they shimmer about 16 times a second |

In code, each loose surface is one `Ground(...)` line in `textures.py`; add another and
list it in `TEXTURES`. Vary every step a little so a walk does not feel mechanical.

## Reference songs

Keep a list of songs that already feel good, and check them again after any change.
(Ours is kept privately, because it names files we cannot share.)
