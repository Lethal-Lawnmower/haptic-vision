"""Start the tester app: python -m haptic_vision.tester"""

import signal
import sys

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QMessageBox

from .. import speech
from ..portable import Headset, Library
from .window import TITLE, Window


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName(TITLE)
    try:
        library = Library()
    except OSError as error:
        QMessageBox.critical(None, TITLE, f"The haptics library could not be loaded.\n\n{error}")
        return 1
    try:
        speaker, quiet_because = speech.Speech(), ""
    except Exception as error:  # Prism is optional: everything is also written in the results box
        speaker, quiet_because = None, str(error)
    headset = Headset()
    library.start()
    window = Window(library, headset, speaker)
    if headset.problem:
        window.results.appendPlainText(f"No headset sound: {headset.problem}")
    if speaker is None:
        window.results.appendPlainText(f"Speech is off. {quiet_because} Prompts are written here instead.")
    window.show()
    # Closed from outside (logging out, or a kill): still stop cleanly, so the controller's volume is put back.
    signal.signal(signal.SIGTERM, lambda *_: app.quit())
    nudge = QTimer(interval=250, timeout=lambda: None)  # lets Python see the signal while Qt waits
    nudge.start()
    try:
        return app.exec()
    finally:
        library.stop()
        headset.close()


if __name__ == "__main__":
    sys.exit(main())
