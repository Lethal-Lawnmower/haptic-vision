"""Command-line front end. All output is plain text, one fact per line."""

import argparse
import signal
import sys
import time
from pathlib import Path

from . import band, cleanup, dualsense, feel, music, player, protocol, sound, textures, headset, instruments, scenes, trigger_demo, settings, finder, ideas, bejeweled, motors, speech, steam_controller
from .ideas import runner
from .controller import Controller, ControllerError, find_device, processes_holding

SONG_DIRECTORY = Path(__file__).resolve().parent.parent / "songs"
SOUND_DIRECTORY = SONG_DIRECTORY.parent / "sounds"
MIDI_DIRECTORY = SONG_DIRECTORY.parent / "midi"


def amplitude_from_volume(volume: float) -> int:
    if not 0 <= volume <= 1:
        raise ControllerError("Volume must be between 0 and 1.")
    return round(volume * protocol.AMPLITUDE_HARD_LIMIT)


def use_detailed(args) -> bool:
    """Whether to play real sound (DualSense, Steam Controller) and not four tones (Switch 2)."""
    if args.controller != "auto":
        return args.controller != "switch2"
    found = motors.find()
    if found and find_device() is not None:
        raise ControllerError(f"Two controllers are connected. Add --controller switch2 or --controller {found}.")
    return found is not None


def tone_note(code: int, start: float, seconds: float) -> music.Note:
    """The note that matches a Switch 2 frequency code, for playing test tones on the DualSense."""
    return music.Note(start, seconds, music.hz_to_pitch(protocol.code_to_hz(code)))


def command_info(args) -> None:
    if dualsense.find_sink() is not None:
        print("PS5 DualSense controller found on USB. Ready to play.")
    if steam_controller.find_path() is not None:
        print("Steam Controller (2026) found on USB. Support is untested: run ./haptic-vision steam-test first.")
    device = find_device()
    if device is None:
        print("No Switch 2 Pro Controller found on USB.")
        return
    print(f"Switch 2 Pro Controller found on USB bus {device.bus}, address {device.address}.")
    holders = processes_holding(device)
    if holders:
        print("In use by: " + ", ".join(holders) + ".")
        print("Those programs must be closed before this app can use the controller.")
    else:
        print("No other program has it open. Ready to play.")


def command_tone(args) -> None:
    if args.code is not None:
        code = args.code
    elif args.note:
        code = protocol.hz_to_code(music.pitch_to_hz(music.parse_note_name(args.note)))
    else:
        code = protocol.hz_to_code(args.hz)
    sides = {"left": (player.LEFT,), "right": (player.RIGHT,), "both": (player.LEFT, player.RIGHT)}[args.side]
    band_indexes = {"1": (0,), "2": (1,), "both": (0, 1)}[args.band]
    frames = player.steady_frames(code, amplitude_from_volume(args.volume), args.seconds, sides, band_indexes)
    print(
        f"Tone: frequency code {code} (about {protocol.code_to_hz(code):.0f} Hz if the pitch formula is right), "
        f"{'both sides' if args.side == 'both' else args.side + ' side'}, band {args.band}, {args.seconds:g} seconds."
    )
    if use_detailed(args):
        motors.play([tone_note(code, 0, args.seconds)], player.Settings(volume=args.volume), args.side)
        print("Done.")
        return
    with Controller(args.verbose) as controller:
        player.play(frames, controller)
    print("Done.")


def command_sweep(args) -> None:
    step = args.step if args.end >= args.start else -args.step
    codes = list(range(args.start, args.end + (1 if step > 0 else -1), step))
    amplitude = amplitude_from_volume(args.volume)
    print(f"Sweep: {len(codes)} tones of {args.dwell:g} seconds each, with a short pause between them.")
    if use_detailed(args):
        for code in codes:
            print(f"About {protocol.code_to_hz(code):.0f} Hz.", flush=True)
            motors.play([tone_note(code, 0, args.dwell)], player.Settings(volume=args.volume))
        print("Done.")
        return
    with Controller(args.verbose) as controller:
        for code in codes:
            print(f"Code {code}, about {protocol.code_to_hz(code):.0f} Hz.", flush=True)
            player.play(player.steady_frames(code, amplitude, args.dwell), controller)
            player.play(player.steady_frames(code, 0, 0.3), controller)
    print("Done.")


def song_title(path: Path) -> str:
    """The file name without its extension or 'Game - ' prefixes."""
    return path.stem.split(" - ")[-1]


def search_songs(query: str) -> list[Path]:
    """Built-in songs and files in midi/ whose names contain every word of the query."""
    words = query.lower().split()
    library = list(SONG_DIRECTORY.glob("*.txt"))
    library += [path for path in MIDI_DIRECTORY.rglob("*") if path.suffix.lower() in (".mid", ".midi")]
    library += [path for path in SOUND_DIRECTORY.glob("*") if path.suffix.lower() in sound.EXTENSIONS]
    return sorted(path for path in library if all(word in path.stem.lower() for word in words))


def find_song(name: str) -> Path:
    for candidate in (Path(name), SONG_DIRECTORY / name, SONG_DIRECTORY / f"{name}.txt"):
        if candidate.is_file():
            return candidate
    matches = search_songs(name)
    exact = [path for path in matches if song_title(path).lower() == name.lower()]
    if len(exact) == 1:
        return exact[0]
    if len(matches) == 1:
        return matches[0]
    if not matches:
        raise ControllerError(f"No song matches '{name}'. Try 'find' with a single word.")
    titles = "\n".join(song_title(path) for path in matches[:20])
    raise ControllerError(f"{len(matches)} songs match '{name}'. Be more specific. Matches:\n{titles}")


def command_find(args) -> None:
    matches = search_songs(" ".join(args.words))
    print(f"{len(matches)} songs found.")
    for path in matches:
        print(song_title(path))


def play_sound(path: Path, args) -> None:
    amplitude_from_volume(args.volume)  # validates the range
    on_dualsense = use_detailed(args)
    if args.feel and on_dualsense:
        lowest = args.transpose - 24
        versions = [
            sound.load(path, args.seconds, lowest + semitones, keep_speed=True, boost=args.boost)
            for semitones, _ in feel.LAYERS
        ]
        signal = feel.arrange_sound(versions, 1.0)
    else:
        signal = sound.load(path, args.seconds, args.transpose, args.keep_speed, args.boost)
    manner = "the real sound" if on_dualsense else "imitated with four tones, on the Switch 2 controller"
    print(f"{path.name}: {len(signal) / sound.SAMPLE_RATE:.1f} seconds, {manner}.")
    if args.dry_run:
        print("Dry run: nothing sent to the controller.")
        return
    print("Playing. Press Control+C to stop.", flush=True)
    if on_dualsense:
        motors.play_signal(signal * args.volume)
    else:
        settings = player.Settings(volume=args.volume, min_hz=args.min_hz, max_hz=args.max_hz)
        frames = sound.to_tone_frames(signal, settings)
        with Controller(args.verbose) as controller:
            player.play(frames, controller)
    print("Done.")


def play_band(path: Path, args) -> None:
    """Each part with its own instrument, felt on the DualSense and heard on the headset."""
    amplitude_from_volume(args.volume)  # validates the range
    if path.suffix.lower() not in (".mid", ".midi"):
        raise ControllerError("--band needs a MIDI file.")
    try:
        parts = band.load(str(path))
        if args.start:
            parts = band.cut(parts, lambda notes: music.from_second(notes, args.start))
        if args.seconds is not None:
            parts = band.cut(parts, lambda notes: music.first_seconds(notes, args.seconds))
        haptics, heard = band.arrange(parts, args.volume, args.transpose)
    except (ValueError, OSError, EOFError) as error:
        raise ControllerError(f"Could not play {path.name} as a band: {error}") from error
    print(f"{path.name}: {sum(map(len, parts.values()))} notes in {len(parts)} parts, as a band.")
    if args.dry_run:
        print("Dry run: nothing sent to the controller.")
        return
    motors.require()
    print("Playing. Press Control+C to stop.", flush=True)
    with headset.playing(heard):
        motors.play_signal(haptics)
    print("Done.")


def command_play(args) -> None:
    if args.max_hz is None:
        args.max_hz = 2700.0 if args.controller != "switch2" and motors.find() is not None else 1300.0
    path = find_song(args.song)
    if args.band:
        play_band(path, args)
        return
    if path.suffix.lower() in sound.EXTENSIONS:
        play_sound(path, args)
        return
    try:
        if path.suffix.lower() in (".mid", ".midi"):
            notes = cleanup.load_midi_clean(str(path)) if args.clean else music.load_midi(str(path))
        else:
            notes = music.parse_song(path.read_text())
    except (ValueError, OSError, EOFError) as error:
        raise ControllerError(f"Could not read {path.name}: {error}") from error
    if args.start:
        notes = music.from_second(notes, args.start)
    if args.seconds is not None:
        notes = music.first_seconds(notes, args.seconds)
    if not notes:
        raise ControllerError(f"{path.name} contains no notes to play.")
    settings = player.Settings(
        volume=args.volume, layout=args.layout, transpose=args.transpose, min_hz=args.min_hz, max_hz=args.max_hz
    )
    amplitude_from_volume(args.volume)  # validates the range
    if use_detailed(args):
        print(f"{path.name}: {len(notes)} notes, {max(note.end for note in notes):.1f} seconds, with detailed haptics.")
        if args.dry_run:
            print("Dry run: nothing sent to the controller.")
            return
        print("Playing. Press Control+C to stop.", flush=True)
        if args.split:
            signal = feel.arrange_split(notes, args.volume, args.transpose)
            if args.level:
                signal = feel.level_sections(signal, args.volume)
        elif args.feel:
            signal = feel.arrange(notes, args.volume, args.transpose)
        else:
            signal = dualsense.synthesise(music.add_octave_below(notes) if args.deep else notes, settings)
        if args.boost > 1 and not (args.feel or args.split):
            signal = sound.even_out(signal, args.boost / max(args.volume, 0.01)) * args.volume
        motors.play_signal(signal)
        print("Done.")
        return
    frames, cut_short = player.render(notes, settings)
    voices = player.choose_voices(notes, settings.layout)
    seconds = len(frames) * protocol.SAMPLE_PERIOD_SECONDS
    print(f"{path.name}: {len(notes)} notes, {seconds:.1f} seconds, {len(voices)} voices.")
    if cut_short:
        print(f"{cut_short} notes were cut short or dropped because only {len(voices)} can sound at once.")
    if args.dry_run:
        print("Dry run: nothing sent to the controller.")
        return
    with Controller(args.verbose) as controller:
        print("Playing. Press Control+C to stop.", flush=True)
        player.play(frames, controller)
    print("Done.")


def command_texture(args) -> None:
    amplitude_from_volume(args.volume)  # validates the range
    if args.controller == "switch2":
        raise ControllerError("Textures and scenes do not work on the Switch 2 controller.")
    print(f"{args.name}: playing. Press Control+C to stop.", flush=True)
    with_sound = {**textures.WITH_SOUND, **instruments.INSTRUMENTS, **scenes.SCENES}
    if args.name in with_sound:
        haptics, heard = with_sound[args.name](args.volume)
        motors.require()
        with headset.playing(heard):
            motors.play_signal(haptics)
    else:
        motors.play_signal(textures.TEXTURES[args.name](args.volume))
    print("Done.")


def command_triggers(args) -> None:
    if args.config and not args.config.exists():
        raise ControllerError(f"There is no settings file called {args.config}.")
    trigger_demo.run(args.config or settings.CONFIG, args.only)


def command_finder(args) -> None:
    finder.run(args.config or settings.CONFIG)


def command_bejeweled(args) -> None:
    bejeweled.run()


def command_ideas(args) -> None:
    for idea in ideas.IDEAS:
        print(f"{idea.number}, {idea.name}: {idea.summary}")


def command_idea(args) -> None:
    kinds = [ideas.find(name) for name in args.name]
    if None in kinds:
        raise ControllerError(f"No idea called '{args.name[kinds.index(None)]}'. './haptic-vision ideas' lists them all.")
    if args.config and not args.config.exists():
        raise ControllerError(f"There is no settings file called {args.config}.")
    if args.file and not args.file.is_file():
        raise ControllerError(f"There is no file called {args.file}.")
    options = {"text": args.text, "file": args.file, "songs": SONG_DIRECTORY, "transpose": args.transpose}
    if args.song:
        path = find_song(args.song)
        if path.suffix.lower() in sound.EXTENSIONS:
            raise ControllerError("--song needs notes: a MIDI or text song, not a recording.")
        try:
            midi = path.suffix.lower() in (".mid", ".midi")
            options["notes"] = music.load_midi(str(path)) if midi else music.parse_song(path.read_text())
        except (ValueError, OSError, EOFError) as error:
            raise ControllerError(f"Could not read {path.name}: {error}") from error
    speaker = speech.Speech() if args.speak else None
    for kind in kinds:
        runner.run(kind, args.config or runner.CONFIG, options, speaker)
    if speaker:
        speaker.say("All done.", wait=True)


def command_steam_test(args) -> None:
    """Short, quiet pulses that show which motor is which, and whether recorded sound works at all."""
    amplitude_from_volume(args.volume)  # validates the range
    if steam_controller.find_path() is None:
        raise ControllerError("No Steam Controller (2026) found. Plug it in with a USB-C cable and try again.")
    pulse = feel.numpy.sin(2 * feel.numpy.pi * 160 * feel.numpy.arange(feel.SAMPLE_RATE // 2) / feel.SAMPLE_RATE)
    pulse *= feel.numpy.hanning(len(pulse)) * args.volume
    for group, name in (("pads", "trackpad"), ("grips", "grip")):
        for side in ("left", "right"):
            print(f"{side.capitalize()} {name}.", flush=True)
            steam_controller.play_signal(pulse, side, group)
            time.sleep(1)
    print("All four together.", flush=True)
    steam_controller.play_signal(pulse)
    print("Done.")


def command_songs(args) -> None:
    for path in sorted(SONG_DIRECTORY.glob("*.txt")):
        print(path.stem)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="haptic-vision", description="Haptic Vision: feel music, places and games through a PS5 DualSense (or music on a Switch 2 Pro Controller) over USB."
    )
    parser.add_argument("--verbose", action="store_true", help="print the controller's replies during start-up")
    parser.add_argument(
        "--controller", choices=["auto", "switch2", "dualsense", "steam"], default="auto", help="default: whichever is connected"
    )
    commands = parser.add_subparsers(dest="command", required=True)

    info = commands.add_parser("info", help="check whether the controller is connected and free (sends nothing)")
    info.set_defaults(run=command_info)

    def add_volume(sub, default=0.4):
        sub.add_argument("--volume", type=float, default=default, help=f"0 to 1, default {default}")

    texture = commands.add_parser("texture", help="play a surface texture on the DualSense")
    texture.add_argument("name", choices=sorted([*textures.TEXTURES, *textures.WITH_SOUND]))
    add_volume(texture, 1.0)
    texture.set_defaults(run=command_texture)

    find_beacons = commands.add_parser("finder", help="find hidden beacons by turning the DualSense")
    find_beacons.add_argument("--config", type=Path, help="settings file (default haptics.toml)")
    find_beacons.set_defaults(run=command_finder)

    steam = commands.add_parser("steam-test", help="Steam Controller (2026): feel each motor in turn, quietly (untested)")
    add_volume(steam, 0.3)
    steam.set_defaults(run=command_steam_test)

    game = commands.add_parser("bejeweled", help="feel Bejeweled 3 on the DualSense (needs the Bejeweled 3 Access mod)")
    game.set_defaults(run=command_bejeweled)

    listing = commands.add_parser("ideas", help="list the numbered ideas")
    listing.set_defaults(run=command_ideas)
    idea = commands.add_parser("idea", help="try one of the numbered ideas on the DualSense")
    idea.add_argument("name", nargs="+", help="its number or name, from 'ideas'; several play one after another")
    idea.add_argument("--speak", action="store_true", help="say what is coming, through Prism (see speech.py)")
    idea.add_argument("--config", type=Path, help="settings file (default ideas.toml)")
    idea.add_argument("--text", help="message: the words to send")
    idea.add_argument("--file", type=Path, help="voices and film: a sound or film file of yours")
    idea.add_argument("--song", help="conduct: a song name, as for 'play'")
    idea.add_argument("--transpose", type=float, default=0.0, help="conduct: semitones up, usually 12 or -12")
    idea.set_defaults(run=command_idea)

    trigger = commands.add_parser("triggers", help="try the DualSense's triggers as a bow, a gun and a machine gun")
    trigger.add_argument("--config", type=Path, help="settings file (default haptics.toml)")
    trigger.add_argument("--only", nargs="+", choices=list(trigger_demo.STAGES), help="try just these")
    trigger.set_defaults(run=command_triggers)

    scene = commands.add_parser("scene", help="hear and feel a scene (headset and DualSense together)")
    scene.add_argument("name", choices=sorted(scenes.SCENES))
    add_volume(scene, 1.0)
    scene.set_defaults(run=command_texture)

    instrument = commands.add_parser("instrument", help="hear and feel an instrument (headset and DualSense together)")
    instrument.add_argument("name", choices=sorted(instruments.INSTRUMENTS))
    add_volume(instrument, 1.0)
    instrument.set_defaults(run=command_texture)

    tone = commands.add_parser("tone", help="play one steady tone")
    pitch = tone.add_mutually_exclusive_group()
    pitch.add_argument("--hz", type=float, default=320.0, help="frequency in Hz (default 320)")
    pitch.add_argument("--note", help="note name such as A4")
    pitch.add_argument("--code", type=int, help="raw frequency code, 0 to 1023")
    tone.add_argument("--seconds", type=float, default=2.0)
    tone.add_argument("--side", choices=["left", "right", "both"], default="both")
    tone.add_argument("--band", choices=["1", "2", "both"], default="1")
    add_volume(tone)
    tone.set_defaults(run=command_tone)

    sweep = commands.add_parser("sweep", help="play a series of raw frequency codes, announcing each")
    sweep.add_argument("--start", type=int, default=289, help="first code (default 289, about 80 Hz)")
    sweep.add_argument("--end", type=int, default=673, help="last code (default 673, about 1280 Hz)")
    sweep.add_argument("--step", type=int, default=48, help="code step (default 48, half an octave)")
    sweep.add_argument("--dwell", type=float, default=1.0, help="seconds per tone")
    add_volume(sweep)
    sweep.set_defaults(run=command_sweep)

    play = commands.add_parser("play", help="play a built-in song, a text song file or a MIDI file")
    play.add_argument("song", help="song name or part of one, or path to a .txt, .mid or sound file")
    play.add_argument("--layout", choices=["auto", "split", "double"], default="auto")
    play.add_argument("--seconds", type=float, help="play only this many seconds from the start")
    play.add_argument("--transpose", type=float, default=0.0, help="semitones up (negative for down)")
    play.add_argument("--keep-speed", action="store_true", help="sound files: transpose without slowing or speeding up")
    play.add_argument("--boost", type=float, default=1.0, help="raise quiet moments (sound files, and songs on the DualSense): 1 is off, 10 is strong")
    play.add_argument("--feel", action="store_true", help="on the DualSense: arrange a song or sound for touch (songs: replaces --deep and --boost)")
    play.add_argument("--start", type=float, default=0.0, help="songs: skip this many seconds")
    play.add_argument("--band", action="store_true", help="MIDI on the DualSense: each part feels like its instrument, with sound on the headset")
    play.add_argument("--level", action="store_true", help="with --split: raise quiet stretches of songs with a huge loud passage")
    play.add_argument("--clean", action="store_true", help="MIDI files: drop echo copies, hidden drums and very quiet notes")
    play.add_argument("--split", action="store_true", help="like --feel, with the backing in the left hand and the melody in the right")
    play.add_argument("--deep", action="store_true", help="songs on the DualSense: add a layer an octave lower")
    play.add_argument("--min-hz", type=float, default=60.0)
    play.add_argument("--max-hz", type=float, help="default 1300 on the Switch 2 controller, 2700 on the DualSense")
    play.add_argument("--dry-run", action="store_true", help="read the song and report on it without the controller")
    add_volume(play)
    play.set_defaults(run=command_play)

    songs = commands.add_parser("songs", help="list the built-in songs")
    songs.set_defaults(run=command_songs)

    find = commands.add_parser("find", help="search the built-in songs and the midi folder by name")
    find.add_argument("words", nargs="+")
    find.set_defaults(run=command_find)
    return parser


def raise_keyboard_interrupt(signum, frame):
    raise KeyboardInterrupt


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    # Treat a polite kill like Control+C so the motors are always silenced on the way out.
    signal.signal(signal.SIGTERM, raise_keyboard_interrupt)
    motors.chosen = args.controller if args.controller in ("dualsense", "steam") else "auto"
    try:
        args.run(args)
    except ControllerError as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("Stopped.")
        return 130
    return 0
