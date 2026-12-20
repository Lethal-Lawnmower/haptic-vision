# Haptics ideas for accessibility

Brainstormed 2026-12-13 at the user's request, then all built the same day ("build them
all"). Only 42, 43 and 44 have been felt by a person so far: simulated players show that they run and, for
the ones with a goal, that they can be finished. Numbers are for picking by voice. The
user's own idea is 1.

Try one with `./haptic-vision idea 1` (a number or a name); `./haptic-vision ideas` lists them. Number 41
is 1, 3 and 7 together. The options button stops any of them. Every idea can be adjusted in
[`ideas.toml`](../ideas.toml). Code is in `haptic_vision/ideas/`, one file per group below.

Extras: `message --text "ON MY WAY"`, `voices --file recording.wav`, `film --file film.mp4`,
`conduct --song "Vs. Cynthia" --transpose 12`.

## Lock-on and aiming
1. Click into place: a crisp click in the hands and headset on reaching a target, a softer reversed one on leaving it. (User's idea.)
2. Safe dial: light ticks every few degrees as you turn, with a heavy clunk at the target.
3. Magnet: a hum that tightens and rises as you close in, then goes silent when dead centre.
4. Tuning fork: two tones that beat against each other; the wobble slows as you near and stops on target.
5. Lock strength: the trigger wall gets crisper the more central the aim, so the finger feels accuracy.
6. Up and down: high taps for above, low thuds for below, with left and right as now.
7. Moving target: the pulse leans toward where the target is heading, so you can lead it.
8. Target identity: each kind of target has its own heartbeat (light and fast, slow and heavy).
9. Target switching: flick the controller to jump to the next target; the new one knocks from its side.

## Finding the way
10. Haptic cane: sweep the controller; the trigger stops where a wall is, and each surface has its own tap.
11. Rail: no feeling while on the path; the edge you drift over turns to gravel on that side.
12. Doorway: wall texture on one side that drops out at an opening, with a breath of wind through it.
13. Compass: a small tick each time you face north, larger for the goal.
14. Sonar: press to send a swoosh out; echoes come back sooner from nearer things, on their own side.
15. Breadcrumbs: faint footprints in the hands when you cross ground you have walked before.
16. Cliff edge: the trigger goes loose and the ground falls silent in the hand nearest the drop.
17. Slope: step rhythm leans heavier in the low hand, and triggers stiffen uphill.

## Danger and combat
18. Train rule: an enemy approaches, passes and fades exactly as the passing train did.
19. Attack wind-up: the spring squeeze warns of a blow; the snap is the moment to dodge.
20. Parry window: the trigger wall appears only while a parry would work.
21. Behind you: a low rumble at the back edge of both hands, turning to the side you should spin toward.
22. Health heartbeat: faster and weaker as health drops, silent when safe.
23. Ammunition by feel: each shot's kick gets lighter, then a dry click when empty.
24. Crowd count: one tap per enemy in view, left to right, on request.

## Menus, text and information
25. List position: a detent per item, a wall at the top and bottom of the list.
26. Item types: button, slider and checkbox each have a distinct tap.
27. Slider on the trigger: pull to set volume, with notches every ten percent.
28. Braille or Morse taps: short codes for a word or number when speech is busy.
29. Voice you can feel: speech rhythm in the hands, so you know who is talking and how.
30. Map in the hands: tilt the controller over a map; rooms, doors and goals pass beneath like textures.

## Wild
31. Sculpture: trace the outline of an object by turning the controller; edges click, faces hum.
32. Fishing rod: gyro to cast, trigger as the line, the fish pulls left or right.
33. Lockpicking: turn slowly, feel each pin set, with trigger tension.
34. Water: tilt to feel it slosh between the hands.
35. Marble maze: a ball rolls as you tilt, and walls knock on the side they are.
36. Conducting: wave the controller to play the landmark songs, faster or slower.
37. Theremin: turning sets the pitch, the trigger sets the strength.
38. Painting colour as texture: red is hot and fast, blue slow and smooth.
39. Emotional weather: wind, rain or sunshine for the mood of a scene.
40. Feel a film: footsteps, doors and engines from a soundtrack, sorted to the right hands.

## Added later
42. Gems (asked for 2026-12-13: "things stacking / falling, like Bejeweled"): match three and they explode into shards; the gems above fall and stack, higher notes for higher in the stack, each on its column's side. Chains climb in pitch.
    - `./haptic-vision scene gems` plays it by itself: the pour-in, then six matches (user: "pretty awesome").
    - Under the cursor: ruby one deep thud, topaz two knocks, emerald one long ring, sapphire three ticks, diamond one sharp tick, pearl low then high (only with `kinds = 6`).
43. Vines and whip (asked for 2026-12-13: "a rope swinging feeling", like vines in Donkey Kong Country or the whip in Castlevania): cross a gap by letting go and catching.
    - Side is where you are in the swing. Your weight and the air build through the bottom and fade to nothing at the top, where the rope creaks (the whip's chain ticks instead).
    - Two light ticks on the right: a good moment to let go. Silence: you are in the air. A double brush on the right: the next one is in reach.
    - The rope is rough in the hands: coarse grains for a vine, fine ones for the whip, more of them under load (user, after the first version: "that one's good", add "granularity / rough"). Adjust with `roughness`. The user liked both, so the first version stays as `scene vines-smooth` and `whip-smooth`.
    - The trigger is the grip, and pulls hardest against the finger at the bottom. Leaning with the swing takes you higher.
    - `./haptic-vision scene vines` and `./haptic-vision scene whip` play it by themselves. To play: `./haptic-vision idea vines`; `style = 2` in `ideas.toml` is the whip.
44. Juggle (asked for 2026-12-13: "juggle / bounce / roll the ball for 45 seconds with gyro too"): the controller is a tray with a rubber ball on it.
    - Lean and it rolls: a swell each time it turns over, a bump as the valve comes round, a knock at each side.
    - Flick the front up to toss it, harder for higher. Silence in the air, a rush of air before it lands, then bounces that shrink until it rolls.
    - Flick at the landing to juggle: each catch in a row starts from a higher note. `./haptic-vision idea juggle`.
45. Terrain (asked for 2026-12-13: the ball "on gravel", "different terrains", "similar to how Astro's Playroom did it"; made from scratch, not copied): the ball from 44 on eight grounds.
    - Gravel is uneven crunch; boards knock at each gap; sand is soft hiss and slows the ball; metal grating rings fast and high; grass whispers; ice is nearly silent and the ball keeps sliding; mud sticks and pops; a puddle sprinkles.
    - Tosses land differently too: high off metal and boards, dead in mud.
    - The ground changes every 9 seconds, or choose with left and right on the D-pad. `./haptic-vision idea terrain`, or `./haptic-vision scene terrains` to just feel it.

### Stiff, springy, loose and wobbly (2026-12-14)
The user felt that a few textures were still missing, some stiffer and some "more springier, loose, wobbly". These are
small simulations (`ideas/materials.py`), not recordings: they are only felt when the hands move them. Each goes through
several kinds by itself; left and right on the D-pad choose one, and then it stays. The user tried all five (2026-12-14): "these are all feelings and textures that I wanted", and it
is the vibration and texture itself they want, not the motion control. So the textures are also in the
[game library](../native/guide.md) as plain effects that need no motion.

46. Spring: squeeze and let go, or flick. Steel rod (short, high ring), hard rubber (one dull push back), coil spring (clicking coils, long ring), jelly (slow, sags, crosses the hands), floppy ruler (fast flutter).
47. Press: ticks tied to how far the trigger moves, not to time. Ratchet, foam, stiff leather, bubble wrap, and a dry stick that snaps.
48. Rattle: shake or lean. A heavy bolt, five marbles, a box of matches, a loose hinge. Each knock is on the side it happens.
49. Slip: turn it flat, like a lying steering wheel. It grips, strains and lets go: jar lid (comes free after about 75 degrees), rusty hinge, rubber band, finger on wet glass.
50. Tug: an experiment. Lopsided vibration (quick stroke one way, slow return) that may feel like a pull or a twist. Known from research devices; whether a DualSense can do it is unknown.

Try all five with spoken names: `./haptic-vision idea spring press rattle slip tug --speak`. Options skips to the next.

### Free aim by feel (2026-12-20)
Asked for while planning aiming haptics for the Resident Evil 2 screen-reader mod. The user's aim, in their words: the
opposite of "auto walk, auto drive, auto play, auto shoot" — to show that blind players can do what sighted players do.
So nothing here aims, locks or fires for the player; it only gives information. The user also said: no heartbeat for
now, and the gyro should do the fine aiming. A steady hum when on target was tried in that mod and rejected ("the
humming gets in the way").

51. Wisp (`ideas/freeaim.py`): turn and tilt the controller to aim; the trigger always fires, hit or miss.
    - Nearing the target: a wisp of rushing air, narrower and higher the closer you are. It comes from your movement,
      so it flares as you sweep past and goes quiet when you hold still. Off the body, it is on the side to turn to.
    - On the body: the air turns into fine grit. On the weak point (top of the body, like a head): crisp ticks join it.
      Grit and ticks stay faintly while held still (`still`, 0 makes them silent too).
    - It is one continuous effect whose settings glide (about 60 ms), and the body and point are a little harder to
      leave than to enter, so the edge never flickers.
    - Spoken after each shot: "miss", or "body" / "weak point" and the time it took.
    - `./haptic-vision idea wisp --speak`.
    - First try (2026-12-20): 5 of 5 targets hit on the body (6.5, 36.8, 5.1, 15.2 and 62.2 s, 22 misses), none on
      the weak point. User: "a little hard to differentiate when you're actually on the body part". Changed: a click on
      reaching the body, a soft unclick on leaving, a crisp double tick on reaching the weak point; grit and ticks held
      still went from 0.35 to 0.5; ticks higher (320 Hz) and a little faster. Misses now print how far off they were
      (not spoken).
    - Second try, with those changes: 5 of 5 hit (15.7 s on the weak point, then 10.9, 6.2, 9.8 and 5.4 s on the
      body) with 1 miss (9 degrees high). Average time 9.6 s, down from 25.3 s; misses 1, down from 22.
      User: "That one was quite a bit better."
    - Moving targets (2026-12-20, asked for by the user: game enemies differ in size, come several at once and some move
      erratically; but keep it in front, as when facing the monitor, not a full turn). New settings: `at_once`, `sizes`,
      `target_speed` (sudden changes of direction every 0.4 to 1.8 s), `spread_degrees` now 30 by default, `near_still`,
      `high_low`, and `seed` for comparing runs on the same targets. The wisp's strength follows the movement between
      the sights and the target, so a target moving past is felt even when you hold still; its side still says which
      way to turn. Moving onto a different target gives a low double knock; a click is felt at most every 0.15 s per
      target; another target coming close gives a short brush of air on its side.
    - First moving run (6 targets, 2 at once, sizes 5.6 to 13.9 degrees, 12 degrees a second): 6 of 6 hit on the body,
      none on the weak point, 10 misses. 5 of the 10 were off mostly up or down (4 to 11.5 degrees), so a high/low cue
      (`high_low = 1`) is the next thing to compare, on the same targets (`seed`). User: "mostly solid".
      The other 5 misses were all to the left of the target (4.2 to 13.3 degrees); with so few this may be chance, but
      a left/right difference (motor strength, the side blend near the middle, gyro drift) is to be checked. In the log,
      "left" means the shot went left of the target.
    - Run B, the same targets with the wisp's pitch showing height (`high_low = 1`): 6 of 6 hit, 6 misses (was 10),
      3 to each side, so the left lean of run A did not return. The heading was 0.5 degrees off at the end, so no
      real drift. Hit times were longer (1.7 to 54 s). User: "That one didn't make a difference."
    - Next: height by sound instead of feel (`height_hum`, the user's idea: "nothing says we can't use actual audio as
      well"). A quiet, plain tone in the headset near a target, from a fifth below to a fifth above 220 Hz as the
      target is below or above the sights; silent on the body, leaning only a little toward the target's side.
    - Run C, the same targets with the height hum: 6 of 6 hit, 4 misses (A 10, B 6), none of them mostly high or low.
      Average time to hit 8.0 s (A 16.8, B 30.9). User: "so much better ... That was great." They took it for
      spatialized sound; it is only a slight left/right lean (equal-power, 0.2 to 0.8), not 3D audio. The targets
      were the same in all three runs, so part of the gain may be practice: a run without the hum would show how much.
    - The user uses Steam Audio for 3D sound, so the height hum can now be placed at the target's real direction
      around the head (`spatial = 1`, `haptic_vision/spatial.py`). Steam Audio is not included: put its Linux library
      (4.8) at `~/.local/share/haptic-vision/libphonon.so` or name it in `HAPTIC_VISION_PHONON`; without it the hum
      only leans left or right. A plain tone gave 3D sound nothing to shape (no overtones), so the hum now has
      soft overtones and a breath of air; the pitch still says the height.
    - Run D, height hum in 3D: 6 of 6 hit, 1 miss, average 6.9 s (1.8, 4.2, 2.8, 7.1, 4.7 and 20.6 s). User: both the
      3D hum and the plain one are "good and great options", the plain one for anyone who does not like Steam Audio.

## Rules that keep it usable
- One question per channel: side is where, speed is how far, trigger is yes or no.
- Silence is a signal. Reward being right with quiet, not more buzzing.
- Never more than two things at once; danger always wins.
- Every cue must be nameable without a label, and adjustable or removable in the settings.
- Haptics support speech; they do not replace it.

## Simplifications in this first version
- These are demonstrations of effects for games to borrow, not games themselves (user, 2026-12-13). [effects.md](effects.md) says where each could be used.
- 13 Compass: north is a made-up direction; the DualSense has no magnetic compass.
- 29 Voices: the three speakers are made up from rhythm and pitch, with no words.
- 40 Film: it tells sudden from steady and low from high, not a door from a gunshot.
- 10 Cane: distance is how far the trigger moves before it stops, in five steps.
- The trigger can only push back on the finger, so 16 can make it loose but not pull it down.
