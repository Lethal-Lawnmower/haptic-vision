# Effects, and where a game could use them

Haptic Vision is a collection of feelings to learn from, not a game and not a fixed set. These are starting points: ways
vibration could be used, so that you can make your own. Find one here, feel it, then change it or build something new
that fits your game, alongside what the game already plays and says.

Commands start with `./haptic-vision`. "Liked" means a blind player felt it and said it was good. Everything else is a
starting point that nobody has judged yet. Recipes with pitches and timings are in the [haptics guide](haptics-guide.md);
connecting a game is in [making your own](making-your-own.md).

## Movement

| Feeling | Feel it | In a game |
|---|---|---|
| Swinging on a vine, rough (liked) | `scene vines` | Vines, ropes, jungle and climbing levels |
| Swinging on a vine, smooth (liked) | `scene vines-smooth` | Trapezes, grappling hooks, swings |
| Swinging on a whip, rough (liked) | `scene whip` | Whips and chains that latch onto hooks |
| Swinging on a whip, smooth (liked) | `scene whip-smooth` | Energy ropes, wires |
| Walking on sand, gravel, wood, metal (liked) | `texture sand-walk`, `gravel-walk`, `wood-walk`, `metal-walk` | Footsteps that tell you what you stand on |
| A dog digging in sand (liked) | `scene dog-dig` | Animal companions, digging up treasure, playing as the dog |
| Drilling through sand and stone (liked) | `scene drill` | Drills, mining, tunnelling machines: how hard the ground is, and when you are through |
| Dragging through sand | `texture sand-drag` | Sliding, crawling, digging |
| Swoosh, swish, circle | `texture swoosh`, `swish`, `circle` | Sword swings, dodges, spins, spells |
| Trampoline | `scene trampoline` | Trampolines, mushrooms and bounce pads that throw you higher each time |
| Pogo stick | `scene pogo` | Quick hops, pogo attacks, springs along a path |
| Wobbly jelly | `scene jelly` | Slimes, soft creatures, bouncy castles |
| Bouncing, then rolling away (liked) | `scene jelly-roll`, `barrel-roll` | Barrels, boulders, loose wheels, slimes: which way it went, and when it stops |
| A ball that follows your hands (liked) | `idea juggle` | Ball games, balancing, carrying something that can roll off, juggling |
| A ball rolling over gravel, boards, sand, metal grating, grass, ice, mud and a puddle (liked) | `scene terrains`, or `idea terrain` to roll it yourself | Anything that rolls or drives: marbles, carts, vehicles, a rolling hero |
| Spring | `texture spring` | Bounce pads, charged jumps |
| Bouncing ball (liked) | `texture ball` | Grenades, balls, dropped loot |

A swing has parts that also work alone: the catch, the weight building at the bottom, the creak at the top, the silence
in the air, the landing.

## The world

| Feeling | Feel it | In a game |
|---|---|---|
| Thunderstorm (liked) | `scene thunderstorm` | Weather; a strike close by or far away |
| Wind and gusts (liked) | `texture wind`, `gusts` | Cliffs, open doors, gliding, flying |
| Train (liked) | `texture train`, `train-journey`, `train-passing` | Riding one, or knowing which way one is passing |
| Car and gear changes (liked) | `scene car` | Engine speed and shifting without looking |
| Helicopter passing over (liked) | `scene helicopter` | Anything large going by overhead |
| Water sloshing | `idea water` | Boats, buckets, swimming |

## Weapons and triggers

| Feeling | Feel it | In a game |
|---|---|---|
| Bow, gun, machine gun (liked) | `triggers` | Draw weight, trigger walls, recoil |
| Kick that fades as ammunition runs out | `idea ammo` | Knowing when to reload |
| Parry window | `idea parry` | The trigger has a wall only while a parry works |
| Dodge warning | `idea dodge` | Which side the blow comes from, and when |
| Heartbeat | `idea health` | Low health, with silence when you are safe |

## Finding things

| Feeling | Feel it | In a game |
|---|---|---|
| Pulses that lead you to a target (liked) | `finder` | Beacons, waypoints, aiming, facing a door |
| Click into place | `idea click` | Lock-on, snapping to an object |
| Rail | `idea rail` | Staying on a path: silence means you are on it |
| Doorway | `idea doorway` | An opening in a wall you are following |
| Cliff edge | `idea cliff` | The ground goes silent on the side of the drop |
| Pathfinding | Not released yet | A proof of concept in an unreleased project guides the player along a route by touch; its author says it works really well |
| Echoes | `idea sonar` | How near things are around you |

## Puzzles, menus and music

| Feeling | Feel it | In a game |
|---|---|---|
| Gems exploding and stacking (liked) | `scene gems` | Matches, falling blocks, anything that breaks or piles up |
| List, buttons, sliders | `idea list`, `item-types`, `trigger-slider` | Menus: where you are, and what kind of item it is |
| Lockpicking, fishing | `idea lockpick`, `fishing` | Small tasks with tension on the trigger |
| A song as a band (liked) | `play SONG.mid --volume 1 --band` | Rhythm games, music you can feel |

All 45 are in [ideas.md](ideas.md).

## Fitting them in naturally

- **Match what happens.** A feeling should start with its sound and sit on the same side.
- **Let it stop.** Silence is part of the effect: weightless at the top of a swing, safe when health is full.
- **Two or three at once is the limit.** Warnings come before decoration.
- **Leave it adjustable.** Give players a strength for each kind, and a way to turn it off.
- **Keep sound and speech.** Touch adds to them.
