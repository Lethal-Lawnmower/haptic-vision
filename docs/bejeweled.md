# Bejeweled 3 (first version, 2026-12-13)

From version 0.3, Bejeweled 3 Access plays these effects itself, so most players do not need this program. It is
still the better way on Linux, where the mod alone can be very weak.

1. In the mod's `settings.ini`, set `haptics=program`.
2. Run `./haptic-vision bejeweled` and leave it running.
3. Start Bejeweled 3 from Steam. It can also be started first.

| In the game | In your hands |
|---|---|
| Move the cursor | The gem's own feel, on its column's side; special gems shimmer |
| Select, let go | Click, softer unclick |
| Match | Explosion and shards; each chain step is higher |
| Special gem goes off | Deep blast; a star runs outward, a hypercube crackles |
| Special gem made | Three quick rising taps |
| Gems land | Thuds on their own side, higher notes higher in the stack |
| Wrong swap | Two dull falling notes |

Strengths are under `[bejeweled]` in `haptics.toml`. The mod sends the events; its messages are
listed in the mod's `src/mod/haptics.cpp`. Offline tests pass. The user played it
with Steam open and said the haptics were "great" (2026-12-13). (Steam Input shows an empty configuration for this game.)
