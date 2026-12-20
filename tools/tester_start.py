"""Entry point for the bundled tester app (PyInstaller runs a script, not a package)."""

import sys

from haptic_vision.tester.__main__ import main

sys.exit(main())
