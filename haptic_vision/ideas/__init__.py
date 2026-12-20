"""The numbered ideas from docs/ideas.md, each one playable on its own."""

from . import aiming, combat, freeaim, gems, juggling, materials, menus, paths, ropes, terrains, wild

IDEAS = sorted(
    [*aiming.IDEAS, *paths.IDEAS, *combat.IDEAS, *menus.IDEAS, *wild.IDEAS, *gems.IDEAS, *ropes.IDEAS, *juggling.IDEAS, *terrains.IDEAS, *materials.IDEAS, *freeaim.IDEAS], key=lambda idea: idea.number
)


def find(wanted: str):
    """An idea by its number or name, or None."""
    return next((idea for idea in IDEAS if wanted.lower() in (idea.name, str(idea.number))), None)
