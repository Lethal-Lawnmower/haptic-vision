"""Ideas 25 to 30: lists, controls, short messages, voices and maps."""

import math

import numpy

from .. import sound, triggers
from ..controller import ControllerError
from ..scenes import follow_pitch
from ..textures import rushing_air, sides, smooth_step
from .base import LEFT, MIDDLE, RIGHT, Idea, Scene, chime, click, clunk, joined, place, rest, tap

RATE = 48000


class ListPosition(Idea):
    number, name = 25, "list"
    summary = "A notch for each item, pitched by its place in the list, and a wall at both ends."
    how = "D-pad up and down to move. Cross chooses and ends."
    settings = {"items": (8, 2, 50, "items in the list")}

    def begin(self, player, out):
        self.at = 0

    def step(self, player, out):
        last = self.config["items"] - 1
        for button, way in (("up", -1), ("down", 1)):
            if button not in player.pressed:
                continue
            if not 0 <= self.at + way <= last:
                out.play(*clunk())
                continue
            self.at += way
            hz = 280 - 150 * self.at / last  # lower down the list is lower in pitch
            out.play(tap(hz, 0.009, 0.7), tap(hz * 4, 0.006, 0.35))
        if "cross" in player.pressed:
            out.say(f"chose item {self.at + 1} of {last + 1}")
            out.play(*click())
            return True
        return False


class ItemTypes(Idea):
    number, name = 26, "item-types"
    summary = "A button is one solid press, a checkbox is full or hollow, a slider is a ratchet across the hands."
    how = "D-pad left and right to move, cross to use the item. Circle leaves."
    ITEMS = ("button", "checkbox", "slider")

    def begin(self, player, out):
        self.at, self.checked, self.level = 0, False, 5
        self.feel(out)

    def feel(self, out):
        kind = self.ITEMS[self.at]
        if kind == "button":
            felt = tap(110, 0.03, 0.9)
        elif kind == "checkbox":
            # Two sides of a box; a ticked one has something solid inside.
            inside = tap(95, 0.03, 1.0) if self.checked else rest(0.18)
            felt = joined(tap(300, 0.004, 0.6, LEFT), inside, tap(300, 0.004, 0.6, RIGHT))
        else:
            # Ticks run from the left as far as the slider is set, then a stop.
            ticks = [tap(250, 0.003, 0.5, number / 10)[: int(0.035 * RATE)] for number in range(self.level)]
            felt = joined(*ticks, tap(120, 0.02, 0.9, self.level / 10))
        out.play(felt, 0.3 * felt)

    def step(self, player, out):
        for button, way in (("left", -1), ("right", 1)):
            if button in player.pressed:
                if 0 <= self.at + way < len(self.ITEMS):
                    self.at += way
                    self.feel(out)
                else:
                    out.play(*clunk(0.7))
        if "cross" in player.pressed:
            if self.ITEMS[self.at] == "button":
                out.play(*click())
            else:
                self.checked = not self.checked if self.ITEMS[self.at] == "checkbox" else self.checked
                self.level = self.level % 10 + 1 if self.ITEMS[self.at] == "slider" else self.level
                self.feel(out)
        return "circle" in player.pressed


class TriggerSlider(Idea):
    number, name = 27, "trigger-slider"
    summary = "Pull to set a value: a notch every ten percent, a heavier one at half and at the ends."
    how = "Pull the right trigger to the value you want and press cross to keep it."

    def begin(self, player, out):
        self.level = 0
        out.lock(triggers.resistance([1, 1, 2, 2, 3, 3, 4, 4, 5, 5]))  # pushes back, so it holds a place easily

    def step(self, player, out):
        # Past the halfway point to the next notch, plus a little, so it never flickers.
        if abs(player.right * 10 - self.level) > 0.6:
            self.level = round(player.right * 10)
            heavy = self.level in (0, 5, 10)
            out.play(tap(110, 0.025, 1.0) if heavy else tap(270, 0.005, 0.6), tap(440 if heavy else 1200, 0.006, 0.3))
        if "cross" in player.pressed:
            out.say(f"set to {self.level * 10} percent")
            out.play(*click())
            return True
        return False


MORSE = dict(
    zip(
        "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789",
        ".- -... -.-. -.. . ..-. --. .... .. .--- -.- .-.. -- -. --- .--. --.- .-. ... - ..- ...- .-- -..- -.-- --.. "
        "----- .---- ..--- ...-- ....- ..... -.... --... ---.. ----.".split(),
    )
)
# Braille dots: 1 2 3 down the left, 4 5 6 down the right.
BRAILLE = dict(
    zip(
        "ABCDEFGHIJKLMNOPQRSTUVWXYZ",
        "1 12 14 145 15 124 1245 125 24 245 13 123 134 1345 135 1234 12345 1235 234 2345 136 1236 2456 1346 13456 1356".split(),
    )
)
NUMBER_SIGN = "3456"


def braille_cells(text: str) -> list[str | None]:
    """The dots of each cell (None for a space), with a number sign before digits."""
    cells, counting = [], False
    for letter in text.upper():
        if letter.isdigit():
            if not counting:
                cells.append(NUMBER_SIGN)
            counting = True
            cells.append(BRAILLE["JABCDEFGHI"[int(letter)]])
            continue
        if counting and letter in "ABCDEFGHIJ":
            cells.append("56")  # letter sign, so it is not read as another digit
        counting = False
        if letter == " ":
            cells.append(None)
        elif letter in BRAILLE:
            cells.append(BRAILLE[letter])
        else:
            raise ControllerError(f"'{letter}' has no code here. Use letters, numbers and spaces.")
    return cells


class ShortMessages(Scene):
    number, name = 28, "message"
    summary = "Short words in Braille (three rows, left and right dots) or Morse."
    how = "Just feel. --text chooses the words; the style setting chooses Braille or Morse."
    settings = {"style": (2, 1, 2, "1 for Morse, 2 for Braille"), "speed": (1.0, 0.3, 4, "higher is faster")}

    def script(self):
        text = self.options.get("text") or "HELLO"
        felt = self.braille(text) if self.config["style"] == 2 else self.morse(text)
        yield f"message: {text}", felt, 0.3 * felt

    def beat(self, effect, seconds):
        """The effect, then quiet until `seconds` have passed."""
        count = int(seconds / self.config["speed"] * RATE)
        out = numpy.zeros((count, 2))
        out[: min(count, len(effect))] = effect[:count]
        return out

    def braille(self, text):
        parts = []
        for cell in braille_cells(text):
            if cell is None:
                parts.append(self.beat(rest(0.01), 0.9))
                continue
            for left, right in ("14", "25", "36"):
                strong = [tap(170, 0.02, 1.0, side) for dot, side in ((left, LEFT), (right, RIGHT)) if dot in cell]
                # An empty row still gets a faint tick, so rows can be counted.
                parts.append(self.beat(sum(strong) if strong else tap(330, 0.003, 0.22), 0.24))
            parts.append(self.beat(rest(0.01), 0.4))
        return joined(*parts)

    def morse(self, text):
        unit, parts = 0.11, []
        for letter in text.upper():
            if letter == " ":
                parts.append(self.beat(rest(0.01), 4 * unit))
                continue
            if letter not in MORSE:
                raise ControllerError(f"'{letter}' has no code here. Use letters, numbers and spaces.")
            for mark in MORSE[letter]:
                length = (1 if mark == "." else 3) * unit
                times = numpy.arange(int(length / self.config["speed"] * RATE)) / RATE
                edge = numpy.minimum(1, numpy.minimum(times, times[::-1]) / 0.004)
                parts += [place(numpy.sin(2 * numpy.pi * 190 * times) * edge, MIDDLE, 0.9), rest(unit / self.config["speed"])]
            parts.append(self.beat(rest(0.01), 2 * unit))
        return joined(*parts)


class VoicesYouCanFeel(Scene):
    number, name = 29, "voices"
    summary = "The rhythm and tune of speech in the hands; each speaker has their own pitch and side."
    how = "Just feel: a calm deep voice, an excited high one, a whisper. --file uses a recording of yours."
    #           title, Hz, syllables a second, rise at the end, how lively, side, breathy
    SPEAKERS = (
        ("a calm, deep voice, on the left", 95, 3.2, -0.12, 0.08, 0.15, False),
        ("an excited, high voice asking a question, on the right", 210, 6.0, 0.45, 0.25, 0.85, False),
        ("a whisper, in the middle", 240, 3.8, -0.05, 0.05, 0.5, True),
    )

    def speak(self, hz, rate, rise, lively, where, breathy):
        count = 9
        starts = numpy.cumsum(self.random.uniform(0.75, 1.3, count) / rate)
        seconds = starts[-1] + 0.5
        times = numpy.arange(int(seconds * RATE)) / RATE
        level = numpy.zeros(len(times))
        for number, start in enumerate(starts):
            since = numpy.clip(times - start, 0, None)
            stress = 1.0 if number % 3 == 0 else 0.6
            level = numpy.maximum(level, stress * numpy.minimum(1, since / 0.025) * numpy.exp(-since * rate / 0.75) * (times > start))
        tune = numpy.interp(times, starts, hz * (1 + lively * self.random.uniform(-1, 1, count)))
        tune *= 1 + rise * smooth_step(times, seconds * 0.65, seconds * 0.9)
        if breathy:
            mono, heard = rushing_air(tune, 60, self.random) * level * 0.6, rushing_air(tune * 5, 700, self.random) * level * 0.2
        else:
            phase = 2 * numpy.pi * numpy.cumsum(tune) / RATE
            mono = (numpy.sin(phase) + 0.4 * numpy.sin(2 * phase)) * level
            heard = sum(numpy.sin(n * phase) / n for n in range(1, 9)) * level * 0.4
        balance = sides(numpy.array([where]))
        return place(mono, where, 0.95), heard[:, None] * balance

    def script(self):
        if self.options.get("file"):
            voice = sound.load(self.options["file"], 60, boost=4)
            line, level = follow_pitch(voice, 70.0, 420.0)
            hz = numpy.clip(line, 70, 420)
            level = numpy.where(level > 0.06, level**0.7, 0)
            yield "your recording", place(numpy.sin(2 * numpy.pi * numpy.cumsum(hz) / RATE) * level, MIDDLE, 0.95), 0.6 * place(voice, MIDDLE, 1.0)
            return
        for title, *manner in self.SPEAKERS:
            yield title, *self.speak(*manner)


class MapInHands(Idea):
    number, name = 30, "map"
    summary = "Tilt to glide over a small map. Rooms have their own texture, walls knock, doors breathe."
    how = "Tilt to move over the map. Find the goal, which beats, and pull the trigger."
    settings = {"tilt_degrees": (25.0, 8, 60, "tilt that moves at full speed"), "rooms_a_second": (0.9, 0.2, 4, "full speed")}
    # Three rooms by three. Doors join neighbouring rooms.
    ROOMS = (("stone", "wood", "carpet"), ("wood", "water", "stone"), ("carpet", "stone", "wood"))
    FEEL = {"stone": (300, 0.004), "wood": (140, 0.02), "carpet": (90, 0.012), "water": (200, 0.05)}
    DOORS = frozenset({((0, 0), (1, 0)), ((1, 0), (1, 1)), ((1, 1), (2, 1)), ((2, 1), (2, 2)), ((0, 0), (0, 1)), ((0, 1), (0, 2)), ((2, 0), (2, 1)), ((0, 2), (1, 2))})

    def begin(self, player, out):
        self.x, self.y = 0.5, 0.5  # bottom left room; x to the right, y away from you
        self.goal = [(2, 2), (1, 2), (2, 0)][int(self.random.integers(3))]
        self.level = (player.lean, player.nose)
        self.travelled, self.next_beat, self.knocked = 0.0, 0.0, -1.0

    def room(self):
        return min(2, int(self.x)), min(2, int(self.y))

    def blocked(self, here, there):
        return not all(0 <= part <= 2 for part in there) or (min(here, there), max(here, there)) not in self.DOORS

    def step(self, player, out):
        scale = self.config["rooms_a_second"] * player.step / self.config["tilt_degrees"]
        lean, nose = player.lean - self.level[0], player.nose - self.level[1]
        moves = []
        for tilt in (lean, -nose):  # lowering the front glides forward
            easy = math.copysign(max(0.0, abs(tilt) - 3), tilt)  # a steady hand stays put
            moves.append(max(-1.0, min(1.0, easy / self.config["tilt_degrees"])) * self.config["tilt_degrees"] * scale)
        for axis, move in enumerate(moves):
            here = self.room()
            place_now = [self.x, self.y]
            place_now[axis] += move
            there = tuple(math.floor(value) for value in place_now)
            if there != here and self.blocked(here, there):
                if player.now - self.knocked > 0.35 and abs(move) > 0:
                    self.knocked = player.now
                    side = (RIGHT if move > 0 else LEFT) if axis == 0 else MIDDLE
                    hz = 120 if axis == 0 or move < 0 else 210  # walls ahead knock higher than walls behind
                    out.play(tap(hz, 0.03, 1.0, side), tap(hz * 3, 0.02, 0.5, side))
                continue
            self.x, self.y = place_now
            if there != here:
                out.play(0.8 * tap(80, 0.06, 0.8), None)
                puff = rushing_air(numpy.full(int(0.3 * RATE), 220.0), 50, self.random) * numpy.hanning(int(0.3 * RATE))
                out.play(place(puff, MIDDLE, 0.6), 0.3 * place(puff, MIDDLE, 0.6))
                column, row = there
                out.say(f"{self.ROOMS[row][column]} room, column {column + 1}, row {row + 1}")
            self.travelled += abs(move)
        if self.travelled > 0.07:
            self.travelled = 0.0
            column, row = self.room()
            hz, fade = self.FEEL[self.ROOMS[row][column]]
            out.play(tap(hz, fade, 0.45, (self.x % 1) * 0.6 + 0.2), None)
        if self.room() == self.goal:
            if player.now > self.next_beat:
                self.next_beat = player.now + 0.7
                out.play(joined(tap(85, 0.03, 0.9), tap(85, 0.03, 0.6)), tap(660, 0.05, 0.3))
            if player.pull > 0.6:
                out.play(*chime())
                return True
        return False


IDEAS = [ListPosition, ItemTypes, TriggerSlider, ShortMessages, VoicesYouCanFeel, MapInHands]
