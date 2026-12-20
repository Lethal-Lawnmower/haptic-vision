"""Everything the tester app offers, in groups: a title, what it is, and how to run it."""

import re
from dataclasses import dataclass
from pathlib import Path

from .. import bouncing, digging, instruments, scenes, textures
from ..ideas import IDEAS
from . import runs


@dataclass
class Entry:
    title: str
    about: str
    run: object  # run(devices, stop)
    needs_motion: bool = False  # waits for the controller to be held still first


@dataclass
class Group:
    title: str
    about: str
    entries: list


# The scream scene is left out: a squeezed recording, which felt "horrible" (docs/haptics-guide.md).
# Short descriptions of the finished pieces, from docs/commands.md and docs/effects.md. "Liked" means a blind player
# felt it and said it was good.
PIECES = {
    "sand-walk": ("Footsteps in sand", "Alternating hands. Liked."),
    "gravel-walk": ("Footsteps on gravel", "Liked."),
    "wood-walk": ("Footsteps on wood", "Liked."),
    "metal-walk": ("Footsteps on metal", "Liked."),
    "sand-drag": ("Dragging through sand", "A long stroke from the left hand to the right."),
    "swoosh": ("Swoosh", "Sweeps slowly back and forth between the hands: sword swings, dodges."),
    "swish": ("Swish", "The same, quickly."),
    "circle": ("Circle", "Goes round clockwise, then back the other way: spins, spells."),
    "spring": ("Spring", "Pressed down, let go, and wobbles to rest, four times."),
    "ball": ("Bouncing ball", "Dropped on the spot, then one that crosses from left to right. Liked."),
    "wind": ("Wind", "Felt in the hands and heard quietly in the headset. Liked."),
    "gusts": ("Gusts", "Four big swells of wind. Liked."),
    "train": ("Train ride", "Over jointed track, gathering speed. Liked."),
    "train-journey": ("Train journey", "With a whistle and a station stop. Liked."),
    "train-passing": ("Train passing", "Goes by beside you. Liked."),
    "thunderstorm": ("Thunderstorm", "Strikes close by and far away. Liked."),
    "car": ("Car changing gear", "Engine speed and shifting, without looking. Liked."),
    "helicopter": ("Helicopter", "Passing over. Liked."),
    "gems": ("Gems", "Matches explode into shards; the gems above fall and land. Liked."),
    "vines": ("Vines, rough", "Swinging from vine to vine over a gap. Liked."),
    "vines-smooth": ("Vines, smooth", "Trapezes, grappling hooks, swings. Liked."),
    "whip": ("Whip, rough", "A whip latching onto hooks. Liked."),
    "whip-smooth": ("Whip, smooth", "Energy ropes, wires. Liked."),
    "trampoline": ("Trampoline", "Thrown higher each time."),
    "pogo": ("Pogo stick", "Quick hops on a tight spring."),
    "jelly": ("Wobbly jelly", "Slimes, soft creatures, bouncy castles."),
    "jelly-roll": ("Jelly bounces, then rolls away", "Which way it went, and when it stops. Liked."),
    "barrel-roll": ("Barrel bounces, then rolls away", "Barrels, boulders, loose wheels. Liked."),
    "terrains": ("A ball rolling over eight grounds", "Gravel, boards, sand, metal grating, grass, ice, mud and a puddle. Liked."),
    "dog-dig": ("A dog digging in sand", "Liked."),
    "drill": ("Drilling through sand and stone", "How hard the ground is, and when you are through. Liked."),
    "piano": ("Piano", "Heard and felt together."),
    "guitar": ("Guitar", "Heard and felt together."),
    "violin": ("Violin", "Heard and felt together."),
    "drums": ("Drums", "Heard and felt together."),
}

IDEA_GROUPS = (
    ("Ideas: aiming", "Turn and tilt the controller to aim. The trigger always fires; you do the aiming.", {*range(1, 10), 41, 51}),
    ("Ideas: finding the way", "Walking, walls, edges and directions.", set(range(10, 18))),
    ("Ideas: combat", "Enemies passing, dodging, parrying, health and ammunition.", set(range(18, 25))),
    ("Ideas: menus and messages", "Lists, sliders, Braille and the rhythm of speech.", set(range(25, 31))),
    ("Ideas: play", "Fishing, lockpicking, water, a theremin, colours and moods.", set(range(31, 41))),
    ("Ideas: games and materials", "Gems, vines, juggling, springs, things to press, rattles and slips.", set(range(42, 51))),
)


def plain(how: str) -> str:
    """The idea's instructions without the parts about command-line options, which the app does not have."""
    sentences = re.split(r"(?<=\.)\s+", how)
    kept = [sentence for sentence in sentences if "--" not in sentence]
    return " ".join(kept)


def idea_entry(kind) -> Entry:
    about = f"{kind.summary} {plain(kind.how)} The options button or Stop ends it."
    return Entry(f"{kind.number}. {kind.name.replace('-', ' ').capitalize()}", about, runs.idea(kind), needs_motion=True)


def piece_entries(table: dict) -> list:
    found = []
    for name, make in table.items():
        if name in PIECES:
            title, about = PIECES[name]
            found.append(Entry(title, about, runs.piece(make)))
    return found


def build(library) -> list:
    """All groups. The library is asked for its own effects, so the list always matches the library in use."""
    effects = [
        Entry(name.replace("-", " ").capitalize(), about.capitalize() + ".", runs.library_effect(name))
        for name, about in library.effects()
    ]
    lasting = [
        Entry(name.replace("-", " ").capitalize(), about.capitalize() + ". It grows from nothing to full, then settles back.", runs.library_lasting(name))
        for name, about in library.lasting()
    ]
    groups = [
        Group(
            "Start here",
            "Check that the controller is ready, and which hand is which.",
            [
                Entry(
                    "Check the controller",
                    "Says whether the haptics, buttons and motion work, and if not, what to change: a USB cable instead "
                    "of Bluetooth, a sound device turned off, the wrong setting in Windows, or another program in the way.",
                    runs.check,
                ),
                Entry("Left hand, then right hand", "Two taps in the left hand, then two in the right.", runs.left_then_right),
                Entry("Trigger test", "For ten seconds both triggers stop at a firm wall that gives way.", runs.trigger_wall),
            ],
        ),
        Group("Effects for games", "Ready-made one-time effects from the game library, the same ones a mod can play.", effects),
        Group("Lasting effects for games", "Effects a game keeps playing and steers, such as an engine or rain.", lasting),
        Group(
            "Textures and scenes",
            "Longer pieces. Some are heard in the headset as well.",
            piece_entries({**textures.TEXTURES, **textures.WITH_SOUND, **scenes.SCENES, **bouncing.SCENES, **digging.SCENES}),
        ),
        Group("Instruments", "Each one heard and felt at the same time.", piece_entries(instruments.INSTRUMENTS)),
        Group(
            "Triggers",
            "The adaptive triggers. Pull either trigger.",
            [
                Entry("Bow", "Draw harder and harder, then let go to loose the arrow. Liked.", runs.trigger_stage("bow")),
                Entry("Gun", "A firm wall that gives way, and a kick. Liked.", runs.trigger_stage("gun")),
                Entry("Machine gun", "Hold the trigger down: it hammers as it fires. Liked.", runs.trigger_stage("machine_gun")),
            ],
        ),
        Group(
            "Finder",
            "Turn the controller to find hidden beacons.",
            [
                Entry(
                    "Find beacons",
                    "Pulses lead you to a beacon: the hand that pulses is the way to turn, faster means closer. "
                    "On it, the trigger opens; pull it to take the beacon. Liked.",
                    runs.find_beacons,
                    needs_motion=True,
                )
            ],
        ),
    ]
    for title, about, numbers in IDEA_GROUPS:
        groups.append(Group(title, about, [idea_entry(kind) for kind in IDEAS if kind.number in numbers]))
    songs = [Entry(path.stem.capitalize(), "A built-in song: backing in the left hand, tune in the right.", runs.song(path)) for path in sorted(runs.SONGS.glob("*.txt"))]
    groups.append(Group("Songs", "Built-in songs. Use Play a music file for your own MIDI or recordings.", songs))
    return groups


def music_file(path: Path) -> Entry:
    return Entry(path.name, "Your own music file.", runs.song(path))
