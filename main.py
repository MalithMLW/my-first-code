import logging
import os
import sys
import threading
from logging.handlers import RotatingFileHandler

from PySide6.QtCore import QObject, Qt, QtMsgType, Signal, Slot, qInstallMessageHandler
from PySide6.QtWidgets import QApplication, QMessageBox

from player import engine_fix, selftest
from settings import CONFIG, Settings


class Errors(QObject):
    message = Signal(str, str, str)

    def __init__(self):
        super().__init__()
        self.message.connect(self.show, Qt.ConnectionType.QueuedConnection)

    @Slot(str, str, str)
    def show(self, title, why, fix):
        logging.error("%s: %s | %s", title, why, fix)
        box = QMessageBox(QApplication.activeWindow())
        box.setIcon(QMessageBox.Icon.Warning)
        box.setWindowTitle("MediaPlayer")
        box.setTextFormat(Qt.TextFormat.PlainText)
        box.setText(title)
        box.setInformativeText(f"{why}\n\n{fix}")
        box.exec()

    def exception(self, kind, value, tb):
        logging.error("Unhandled error", exc_info=(kind, value, tb))
        self.message.emit("Something went wrong", str(value) or kind.__name__,
                          "Try again. If this continues, open Help → Open log folder.")

    def qt_message(self, kind, context, message):
        if kind in (QtMsgType.QtCriticalMsg, QtMsgType.QtFatalMsg):
            self.message.emit("Display error", message,
                              "Restart MediaPlayer and update your graphics driver.")
        elif kind == QtMsgType.QtWarningMsg:
            logging.warning("Qt: %s", message)
        else:
            logging.info("Qt: %s", message)


def configure_log():
    CONFIG.mkdir(parents=True, exist_ok=True)
    handler = RotatingFileHandler(CONFIG / "player.log", maxBytes=2 * 1024 * 1024,
                                  backupCount=3, encoding="utf-8")
    logging.basicConfig(handlers=[handler], level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(message)s", force=True)


def attach_output():
    # A windowed PyInstaller executable has no Python stdout by default.
    if sys.stdout is None and os.name == "nt":
        import ctypes
        import msvcrt
        from ctypes import wintypes
        kernel = ctypes.WinDLL("kernel32")
        kernel.GetStdHandle.restype = wintypes.HANDLE
        stdout = -11
        handle = kernel.GetStdHandle(stdout)
        if not handle or handle == ctypes.c_void_p(-1).value:
            kernel.AttachConsole(-1)
            handle = kernel.GetStdHandle(stdout)
        if handle and handle != ctypes.c_void_p(-1).value:
            fd = msvcrt.open_osfhandle(handle, os.O_WRONLY)
            sys.stdout = os.fdopen(fd, "w", encoding="utf-8", errors="replace")
        else:
            sys.stdout = open(CONFIG / "selftest.log", "w", encoding="utf-8")


def main():
    if sys.argv[1:] == ["--selftest"]:
        try:
            configure_log()
            attach_output()
            return selftest()
        except Exception as exc:
            reason = str(exc).split(". ")[0]
            message = f"FAIL: {reason}. {engine_fix()}"
            logging.exception("Self-test failed")
            if sys.stdout:
                print(message, flush=True)
            return 1

    app = QApplication(sys.argv)
    app.setApplicationName("MediaPlayer")
    errors = Errors()
    sys.excepthook = errors.exception
    threading.excepthook = lambda e: errors.exception(e.exc_type, e.exc_value, e.exc_traceback)
    qInstallMessageHandler(errors.qt_message)
    try:
        configure_log()
        settings = Settings()
    except OSError as exc:
        errors.show("Cannot open settings", str(exc), f"Check write access to {CONFIG}.")
        return 1
    try:
        from ui import Window
        window = Window(settings, errors, sys.argv[1:])
        if settings.recovered:
            errors.show("Settings were reset", "The settings file was unreadable.",
                        f"Review the backup at {CONFIG / 'settings.json.bak'} if needed.")
        window.show()
        window.start()
        return app.exec()
    except Exception as exc:
        logging.exception("Startup failed")
        errors.show("Cannot start MediaPlayer", str(exc), "Reinstall the application and try again.")
        return 1


if __name__ == "__main__":
    sys.exit(main())
