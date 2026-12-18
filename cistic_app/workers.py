"""Pomocné vlákno pro dlouhé úlohy."""
from PyQt6.QtCore import QThread, pyqtSignal


class Task(QThread):
    progress = pyqtSignal(str, int, int)
    result = pyqtSignal(object)

    def __init__(self, fn):
        super().__init__()
        self.fn = fn
        self._cancel = False

    def cancel(self):
        self._cancel = True

    def run(self):
        try:
            self.result.emit(self.fn(lambda m, a, b: self.progress.emit(m, a, b), lambda: self._cancel))
        except Exception as e:  # noqa
            self.result.emit(e)
