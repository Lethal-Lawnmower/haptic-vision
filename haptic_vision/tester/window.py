"""The tester app's window: groups, a list to choose from, Play and Stop.

Plain standard controls only, so screen readers (NVDA and Narrator on Windows, Orca and Linda on Linux) read them as
usual. Each list item carries its description, so it is read with the name. Spoken prompts during the motion ideas
("Hold the controller still", "Go", hits and misses) go through Prism, the same as the rest of the project.
"""

import threading
import traceback
from pathlib import Path

from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPlainTextEdit,
    QPushButton,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from .. import sound
from ..controller import ControllerError
from . import catalogue, runs

TITLE = "Haptic Vision Tester"
MUSIC_FILTER = "Music (*.mid *.midi " + " ".join("*" + ending for ending in sound.EXTENSIONS) + ");;All files (*)"


class Messages(QObject):
    """Carries text from the worker thread to the window."""

    show = Signal(str)
    finished = Signal(str)


class Window(QWidget):
    def __init__(self, library, headset, speech):
        super().__init__()
        self.library, self.headset, self.speech = library, headset, speech
        self.messages = Messages()
        self.messages.show.connect(self._show)
        self.messages.finished.connect(self._finished)
        self.devices = runs.Devices(library, headset, say=self.say, show=self.messages.show.emit)
        self.groups = catalogue.build(library)
        self.worker, self.stop = None, threading.Event()
        self.setWindowTitle(TITLE)
        self.resize(760, 620)
        self._lay_out()
        self._choose_group(0)
        self.status_timer = QTimer(self, interval=1000, timeout=self._check_controller)  # also speaks changes
        self.status_timer.start()
        self._connected = None
        self._check_controller()

    # ---- Layout ----

    def _lay_out(self) -> None:
        self.controller_label = QLabel("Looking for the controller.")
        self.controller_label.setWordWrap(True)

        self.group_box = QComboBox()
        self.group_box.addItems([group.title for group in self.groups])
        self.group_box.currentIndexChanged.connect(self._choose_group)
        group_label = QLabel("&Group:")
        group_label.setBuddy(self.group_box)

        self.entry_list = QListWidget()
        self.entry_list.currentRowChanged.connect(self._choose_entry)
        self.entry_list.itemActivated.connect(lambda _item: self.play())
        list_label = QLabel("&Haptics:")
        list_label.setBuddy(self.entry_list)

        self.about = QPlainTextEdit(readOnly=True)
        self.about.setMaximumHeight(110)
        self.about.setAccessibleName("About")
        about_label = QLabel("&About:")
        about_label.setBuddy(self.about)

        self.play_button = QPushButton("&Play")
        self.play_button.clicked.connect(self.play)
        self.stop_button = QPushButton("&Stop (Escape)")
        self.stop_button.clicked.connect(self.stop_playing)
        self.file_button = QPushButton("Play a &music file...")
        self.file_button.clicked.connect(self.play_file)
        buttons = QHBoxLayout()
        for button in (self.play_button, self.stop_button, self.file_button):
            buttons.addWidget(button)

        self.strength = self._slider("S&trength in the hands", 100, self._set_strength)
        self.loudness = self._slider("Headset &loudness", 50, self._set_loudness)

        self.results = QPlainTextEdit(readOnly=True)
        self.results.setAccessibleName("Results")
        results_label = QLabel("&Results:")
        results_label.setBuddy(self.results)

        layout = QVBoxLayout(self)
        layout.addWidget(self.controller_label)
        for label, widget in ((group_label, self.group_box), (list_label, self.entry_list), (about_label, self.about)):
            layout.addWidget(label)
            layout.addWidget(widget)
        layout.addLayout(buttons)
        for label, slider in (self.strength, self.loudness):
            row = QHBoxLayout()
            row.addWidget(label)
            row.addWidget(slider)
            layout.addLayout(row)
        layout.addWidget(results_label)
        layout.addWidget(self.results)
        QShortcut(QKeySequence(Qt.Key.Key_Escape), self, activated=self.stop_playing)

    def _slider(self, words: str, value: int, changed):
        slider = QSlider(Qt.Orientation.Horizontal, minimum=0, maximum=100, value=value, singleStep=5, pageStep=10)
        slider.setAccessibleName(words.replace("&", ""))
        slider.valueChanged.connect(changed)
        label = QLabel(words + ":")
        label.setBuddy(slider)
        return label, slider

    # ---- Choosing ----

    def _choose_group(self, index: int) -> None:
        group = self.groups[index]
        self.entry_list.clear()
        for entry in group.entries:
            item = QListWidgetItem(entry.title)
            item.setData(Qt.ItemDataRole.AccessibleDescriptionRole, entry.about)
            item.setToolTip(entry.about)
            self.entry_list.addItem(item)
        self.group_box.setToolTip(group.about)
        self.group_box.setAccessibleDescription(group.about)
        self.entry_list.setCurrentRow(0)

    def _choose_entry(self, row: int) -> None:
        entries = self.groups[self.group_box.currentIndex()].entries
        self.about.setPlainText(entries[row].about if 0 <= row < len(entries) else "")

    def _set_strength(self, value: int) -> None:
        self.library.master(value / 100)

    def _set_loudness(self, value: int) -> None:
        self.headset.level = value / 100

    # ---- Playing ----

    def play(self) -> None:
        row = self.entry_list.currentRow()
        entries = self.groups[self.group_box.currentIndex()].entries
        if 0 <= row < len(entries):
            self._start(entries[row])

    def play_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Play a music file", str(Path.home()), MUSIC_FILTER)
        if path:
            self._start(catalogue.music_file(Path(path)))

    def _start(self, entry) -> None:
        self.stop_playing(quietly=True)
        self.stop = threading.Event()
        self._show(f"Playing: {entry.title}")
        self.worker = threading.Thread(target=self._work, args=(entry, self.stop), daemon=True)
        self.worker.start()

    def _work(self, entry, stop) -> None:
        ending = ""
        try:
            entry.run(self.devices, stop)
        except ControllerError as error:
            ending = str(error)
        except Exception as error:  # shown, not hidden: this is a tester
            ending = f"Something went wrong: {error}"
            traceback.print_exc()
        self.messages.finished.emit(ending)

    def stop_playing(self, quietly: bool = False) -> None:
        worker = self.worker
        if worker is not None and worker.is_alive():
            self.stop.set()
            worker.join(timeout=3)
        self.library.end_all(0.05)
        self.headset.clear()
        if not quietly:
            self._show("Stopped.")

    def _finished(self, ending: str) -> None:
        if ending:
            self._show(ending)
            self.say(ending)

    # ---- Telling the player ----

    def say(self, text: str) -> None:
        """Speak through Prism when it is there. Also shown in the results, so nothing is lost without it."""
        self.messages.show.emit(text)
        if self.speech is not None:
            try:
                self.speech.say(text)
            except Exception:
                self.speech = None

    def _show(self, text: str) -> None:
        self.results.appendPlainText(text)

    def _check_controller(self) -> None:
        """Once a second: the controller's state, with the library's own reason when it is not ready."""
        if self.library.ready():
            text = "DualSense ready."
            if runs.DEFAULT_OUTPUT in self.library.status():
                text += " Windows also sends its normal sound to the controller: see Start here, Check the controller."
        else:
            reason = self.library.status().removeprefix("haptics: ").strip()
            if not reason or reason == "not started" or reason.startswith("playing on"):
                reason = "looking for it"
            text = f"DualSense not ready: {reason}."
        if text == self._connected:
            return
        first = self._connected is None
        self._connected = text
        self.controller_label.setText(text)
        self._show(text)
        if not first:  # a change while open, such as the cable coming out: say it
            self.say(text)

    def closeEvent(self, event) -> None:
        self.stop_playing(quietly=True)
        super().closeEvent(event)
