"""Idea 42: a gem-matching game. Gems pour in, stack up, explode and fall."""

import math

import numpy

from ..feel import SAMPLE_RATE
from ..textures import Ground, grains
from .base import LEFT, MIDDLE, RIGHT, Idea, chime, click, clunk, failure, joined, place, rest, tap

SHARDS_FELT = Ground((150.0, 420.0), (0.003, 0.012), 0, 0, 0, 0)
SHARDS_HEARD = Ground((1200.0, 4200.0), (0.004, 0.030), 0, 0, 0, 0)
WAYS = {"left": (-1, 0), "right": (1, 0), "up": (0, 1), "down": (0, -1)}
NAMES = ("ruby", "topaz", "emerald", "sapphire", "diamond", "pearl")


def gem_touch(kind: int, where: float = MIDDLE):
    """How each gem feels under the cursor: they differ in pitch, length and number of taps."""
    quick = rest(0.045)
    return (
        lambda: tap(72, 0.05, 1.0, where),  # ruby: one deep thud
        lambda: joined(tap(130, 0.012, 0.9, where), tap(130, 0.012, 0.9, where)),  # topaz: two middle knocks
        lambda: tap(190, 0.10, 0.8, where),  # emerald: one long ring
        lambda: joined(*[part for _ in range(3) for part in (tap(310, 0.004, 0.8, where)[:1500], quick)]),  # sapphire: three ticks
        lambda: tap(330, 0.005, 0.9, where),  # diamond: one sharp tick
        lambda: joined(tap(90, 0.02, 0.8, where), tap(250, 0.02, 0.8, where)),  # pearl: low then high
    )[kind]()


class Gems(Idea):
    number, name = 42, "gems"
    summary = "Match three gems: they explode into shards, and the ones above fall and stack up."
    how = (
        "D-pad moves; each gem has its own feel. Hold cross and press a direction to swap. "
        "Triangle takes you to a gem that can be matched and taps the way to move it."
    )
    settings = {
        "columns": (6, 4, 8, "columns, spread from the left hand to the right"),
        "rows": (6, 4, 8, "rows"),
        "kinds": (5, 4, 6, "different gems; fewer is easier and makes longer chains"),
        "moves": (12, 1, 200, "matches before the game ends"),
        "fall_seconds": (0.16, 0.05, 0.6, "time to fall one row; longer falls speed up"),
        "explosion": (1.0, 0.1, 1, "strength of the explosions"),
        "stacking": (0.8, 0.1, 1, "strength of gems landing"),
    }

    def begin(self, player, out):
        self.width, self.height = self.config["columns"], self.config["rows"]
        self.deal()
        self.x, self.y = self.width // 2, self.height // 2
        self.left, self.score, self.busy = self.config["moves"], 0, player.now
        # The whole board pours in, bottom row first.
        self.show(player, out, [self.landings([(x, y, self.height - y + 2 * y) for x in range(self.width) for y in range(self.height)])])

    # --- the rules ---

    def deal(self):
        """A fresh board with nothing matched yet and at least one move."""
        while True:
            self.board = [[int(gem) for gem in column] for column in self.random.integers(self.config["kinds"], size=(self.width, self.height))]
            for x in range(self.width):
                for y in range(self.height):
                    while any(len(line) > 2 for line in self.lines_through(x, y)):
                        self.board[x][y] = int(self.random.integers(self.config["kinds"]))
            if not self.matched() and self.hint():
                return

    def gem(self, x, y):
        return self.board[x][y] if 0 <= x < self.width and 0 <= y < self.height else None

    def lines_through(self, x, y):
        """The row and the column of equal gems that this one belongs to."""
        lines = []
        for dx, dy in ((1, 0), (0, 1)):
            line = [(x, y)]
            for way in (1, -1):
                cx, cy = x + way * dx, y + way * dy
                while self.gem(cx, cy) == self.board[x][y]:
                    line.append((cx, cy))
                    cx, cy = cx + way * dx, cy + way * dy
            lines.append(line)
        return lines

    def matched(self):
        return {
            cell for x in range(self.width) for y in range(self.height) for line in self.lines_through(x, y) if len(line) > 2 for cell in line
        }

    def swap(self, x, y, way):
        dx, dy = WAYS[way]
        self.board[x][y], self.board[x + dx][y + dy] = self.board[x + dx][y + dy], self.board[x][y]

    def works(self, x, y, way):
        dx, dy = WAYS[way]
        if self.gem(x + dx, y + dy) is None:
            return False
        self.swap(x, y, way)
        good = any(len(line) > 2 for cell in ((x, y), (x + dx, y + dy)) for line in self.lines_through(*cell))
        self.swap(x, y, way)
        return good

    def hint(self):
        """(x, y, direction) of some move that works, or None."""
        return next(((x, y, way) for x in range(self.width) for y in range(self.height) for way in WAYS if self.works(x, y, way)), None)

    def clear(self, cells):
        """Remove cells and let everything drop; returns (column, new row, rows fallen) for each that moved."""
        moved = []
        for x in range(self.width):
            kept = [y for y in range(self.height) if (x, y) not in cells]
            missing = self.height - len(kept)
            moved += [(x, new, old - new) for new, old in enumerate(kept) if old != new]
            moved += [(x, len(kept) + number, missing) for number in range(missing)]
            self.board[x] = [self.board[x][y] for y in kept] + [int(gem) for gem in self.random.integers(self.config["kinds"], size=missing)]
        return moved

    # --- what it feels like ---

    def side(self, x):
        return x / (self.width - 1)

    def landings(self, moved):
        """Each gem thuds on its own column's side; the higher the stack, the higher the note."""
        gravity = self.config["fall_seconds"]
        hits = []
        for x, y, rows in moved:
            # Like a real fall: four times as far takes twice as long. Gems in a column land bottom first.
            when = gravity * math.sqrt(rows) + 0.045 * y + float(self.random.uniform(0, 0.012))
            hits.append((when, 80 + 190 * y / (self.height - 1), min(1.0, 0.45 + 0.12 * rows), self.side(x)))
        length = int((max(when for when, *_ in hits) + 0.2) * SAMPLE_RATE)
        felt, heard = numpy.zeros((length, 2)), numpy.zeros((length, 2))
        for when, hz, strength, where in hits:
            start = int(when * SAMPLE_RATE)
            for target, effect in ((felt, tap(hz, 0.014, strength, where)), (heard, tap(hz * 4, 0.02, 0.4 * strength, where))):
                part = target[start : start + len(effect)]
                part += effect[: len(part)]
        return numpy.tanh(felt) * self.config["stacking"], numpy.tanh(heard)

    def explosion(self, cells, chain):
        """A blast where the gems were, then shards flying out to both sides. Chains climb in pitch."""
        where = sum(self.side(x) for x, _ in cells) / len(cells)
        size = min(1.0, 0.55 + 0.09 * len(cells))
        climb = 2 ** (min(chain, 8) * 2 / 12)
        times = numpy.arange(int(0.42 * SAMPLE_RATE)) / SAMPLE_RATE
        spray = numpy.exp(-times / 0.10) * numpy.minimum(1, times / 0.01)
        felt, heard = numpy.zeros((len(times), 2)), numpy.zeros((len(times), 2))
        for target, hz, fade, ground, density in ((felt, 88, 0.06, SHARDS_FELT, 420), (heard, 330, 0.09, SHARDS_HEARD, 700)):
            blast = place(tap(hz * climb, fade)[:, 0], where, 1.0)
            target[: len(blast)] += blast[: len(times)]
            for hand in (LEFT, RIGHT):
                near = 1 - 0.6 * abs(where - hand)
                target += 0.35 * near * place(grains(density * size * spray, self.random, ground), hand, 1.0)
        return size * self.config["explosion"] * numpy.tanh(1.3 * felt), 0.6 * size * numpy.tanh(heard)

    def show(self, player, out, parts):
        """Play (felt, heard) pairs one after another; the d-pad waits until they are over."""
        # Pad each pair to the same length, or the sound drifts ahead of the hands.
        longest = [max(map(len, part)) for part in parts]
        felt, heard = (
            joined(*(numpy.pad(part[which], ((0, length - len(part[which])), (0, 0))) for part, length in zip(parts, longest)))
            for which in (0, 1)
        )
        out.play(felt, heard)
        self.busy = player.now + len(felt) / SAMPLE_RATE

    def resolve(self, player, out):
        parts, chain = [click()], 0
        while cells := self.matched():
            parts.append(self.explosion(cells, chain))
            chain += 1
            self.score += len(cells) * chain
            parts.append(self.landings(self.clear(cells)))
        self.left -= 1
        if self.left and not self.hint():
            out.say("no moves left, so a new board pours in")
            self.deal()
            parts.append(self.landings([(x, y, self.height + y) for x in range(self.width) for y in range(self.height)]))
        out.say(f"{chain} in a row, score {self.score}" if chain > 1 else f"score {self.score}")
        if not self.left:
            parts.append(chime())
        self.show(player, out, parts)

    def touch(self, out):
        effect = gem_touch(self.board[self.x][self.y], self.side(self.x))
        out.play(effect, 0.3 * effect)

    def step(self, player, out):
        if player.now < self.busy:
            return False
        if not self.left:
            return True
        if "triangle" in player.pressed:
            self.x, self.y, way = self.hint()
            self.touch(out)
            # The way to go: a side for left and right, high or low for up and down.
            show = {"left": (180, LEFT), "right": (180, RIGHT), "up": (330, MIDDLE), "down": (75, MIDDLE)}[way]
            arrow = joined(rest(0.4), tap(show[0], 0.015, 1.0, show[1]), tap(show[0], 0.015, 1.0, show[1]))
            out.play(arrow, 0.3 * arrow)
            out.say(f"{NAMES[self.board[self.x][self.y]]}, move it {way}")
            return False
        way = next((name for name in WAYS if name in player.pressed), None)
        if way is None:
            return False
        dx, dy = WAYS[way]
        if self.gem(self.x + dx, self.y + dy) is None:
            out.play(*clunk(0.8, {"left": LEFT, "right": RIGHT}.get(way, MIDDLE)))
        elif "cross" in player.buttons:
            if self.works(self.x, self.y, way):
                self.swap(self.x, self.y, way)
                self.resolve(player, out)
            else:
                out.play(*failure(0.6))
        else:
            self.x, self.y = self.x + dx, self.y + dy
            self.touch(out)
        return False


IDEAS = [Gems]
