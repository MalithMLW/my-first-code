import logging
import os
import sys
import time
from pathlib import Path
from queue import Queue

from PySide6.QtCore import QThread, Signal

from settings import file_key

DLL_DIR = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
DLL = DLL_DIR / "libmpv-2.dll"
TEST_SECONDS = 3
TEST_TIMEOUT = 20
TEST_POLL_SECONDS = 0.05
_dll_handle = None


def load_mpv():
    global _dll_handle
    if os.name == "nt":
        if not DLL.is_file():
            raise FileNotFoundError(f"Missing {DLL.name}.")
        _dll_handle = os.add_dll_directory(str(DLL_DIR))
        # python-mpv searches for mpv-2.dll before libmpv-2.dll on PATH.
        original = os.environ.get("PATH", "")
        try:
            os.environ["PATH"] = str(DLL_DIR)
            import mpv
            return mpv
        finally:
            os.environ["PATH"] = original
    import mpv
    return mpv


def engine_fix():
    return f"Reinstall MediaPlayer or place the 64-bit DLL at {DLL} and restart."


def selftest():
    mpv = load_mpv()
    api = ".".join(map(str, mpv.MPV_VERSION))
    engine = mpv.MPV(vo="null", ao="null", hwdec="auto-safe", config=False,
                     terminal=False, idle=True)
    try:
        print(f"libmpv API {api} | {engine.mpv_version}", flush=True)
        engine.command("loadfile", "av://lavfi:testsrc=size=1920x1080:rate=30")
        deadline = time.monotonic() + TEST_TIMEOUT
        while time.monotonic() < deadline:
            position = engine.time_pos
            if position is not None and position >= TEST_SECONDS and engine.video_params:
                state = engine.hwdec_current
                print(f"Active hwdec: {state or 'unavailable'}", flush=True)
                print("PASS: 3 seconds of 1920x1080 test video.", flush=True)
                return 0
            time.sleep(TEST_POLL_SECONDS)
        raise RuntimeError("The lavfi pattern did not play for three seconds. "
                           "Use the bundled libmpv build with FFmpeg lavfi support.")
    finally:
        engine.terminate()


WATCH = ("time-pos", "duration", "demuxer-cache-state", "pause", "mute",
         "hwdec-current", "track-list", "speed", "aid", "sid")
GLOBAL = {"pause", "mute", "speed"}


class Playback(QThread):
    update = Signal(int, str, object)
    failed = Signal(str, str, str)

    def __init__(self, wid, settings):
        super().__init__()
        self.wid = str(wid)
        self.options = settings.copy()
        self.queue = Queue()
        self.entry = None
        self.observed = None
        self.token = 0
        self.resume = 0

    def send(self, action, *args):
        self.queue.put((action, args))

    def observe(self, name, value):
        self.send("event", self.observed, name, value)

    def connect_events(self, engine):
        # Copy event values while the native event is still valid.
        @engine.event_callback("start-file")
        def started(event):
            self.observed = event.data.playlist_entry_id

        @engine.event_callback("file-loaded")
        def loaded(event):
            self.observe("loaded", True)

        @engine.event_callback("end-file")
        def ended(event):
            data = event.data
            self.send("end", data.playlist_entry_id, data.reason, data.error,
                      data.playlist_insert_id)

        @engine.event_callback("shutdown")
        def shutdown(event):
            self.send("shutdown")

        for name in WATCH:
            engine.observe_property(name, self.observe)

    def run(self):
        engine = None
        try:
            try:
                mpv = load_mpv()
            except Exception as exc:
                logging.exception("Cannot load libmpv")
                self.failed.emit("Playback engine unavailable", str(exc).split(". ")[0],
                                 engine_fix())
                return
            engine = mpv.MPV(wid=self.wid, config=False, terminal=False, idle=True,
                             osc=False, input_default_bindings=False, input_vo_keyboard=False,
                             hwdec=self.options["hwdec"], volume=self.options["volume"],
                             audio_pitch_correction=True, sub_auto="exact",
                             sub_font=self.options["sub_font"], sub_codepage="windows-1252",
                             loglevel="error", log_handler=self.engine_log)
            self.connect_events(engine)
            self.update.emit(0, "ready", engine.mpv_version)
            while True:
                action, args = self.queue.get()
                if action == "exit":
                    break
                if action == "shutdown":
                    raise RuntimeError("The playback engine stopped unexpectedly.")
                try:
                    self.dispatch(engine, mpv, action, *args)
                except Exception as exc:
                    logging.exception("Playback operation failed: %s", action)
                    if action in ("prepare", "load"):
                        self.update.emit(args[0], "stopped", None)
                    fix = {
                        "prepare": "Check that the file exists and you can read it.",
                        "load": "Check the file or URL and try opening it again.",
                        "screenshot": "Play a video and choose a writable folder.",
                        "sub-add": "Select a readable subtitle file while a video is playing.",
                        "hwdec": "Try software decoding or update your graphics driver.",
                        "seek": "Try a local file or a stream that supports seeking.",
                    }.get(action, "Check that the media supports this action and try again.")
                    if action == "hwdec":
                        self.update.emit(0, "mode", self.options["hwdec"])
                    title = {
                        "prepare": "Cannot open media", "load": "Cannot open media",
                        "sub-add": "Cannot load subtitles", "hwdec": "Cannot change decoding",
                        "screenshot": "Cannot save screenshot", "seek": "Cannot seek",
                        "resume": "Cannot resume playback",
                    }.get(action, "Playback command failed")
                    self.failed.emit(title, str(exc), fix)
        except Exception as exc:
            logging.exception("Playback service stopped")
            self.failed.emit("Playback could not continue", str(exc),
                             "Restart MediaPlayer. If this persists, reinstall the application.")
        finally:
            if engine is not None:
                try:
                    engine.terminate()
                except Exception as exc:
                    logging.exception("Engine shutdown failed")
                    self.failed.emit("Could not close playback", str(exc), "Restart MediaPlayer.")

    def engine_log(self, level, component, text):
        self.send("log", component, text.strip())

    def dispatch(self, engine, mpv, action, *args):
        if action == "log":
            logging.error("mpv %s: %s", *args)
        elif action == "prepare":
            self.token, path = args
            self.entry = None
            engine.command("stop")
            key = None if "://" in path else file_key(path)
            self.update.emit(self.token, "prepared", key)
        elif action == "load":
            token, path, position = args
            if token == self.token:
                self.resume = position
                engine.pause = False
                result = engine.command("loadfile", path, "replace")
                self.entry = result["playlist_entry_id"]
        elif action == "stop":
            self.entry = None
            engine.command("stop")
        elif action == "event":
            entry, name, value = args
            if name in GLOBAL:
                self.update.emit(0, name, value)
            elif entry is not None and entry == self.entry:
                self.update.emit(self.token, name, value)
                if name == "loaded" and self.resume:
                    self.send("resume", self.token, self.resume)
                    self.resume = 0
        elif action == "resume":
            if self.token == args[0] and self.entry is not None:
                engine.command("seek", args[1], "absolute+exact")
        elif action == "end":
            entry, reason, code, redirect = args
            if entry != self.entry:
                return
            reasons = mpv.MpvEventEndFile
            if reason == reasons.REDIRECT:
                self.entry = redirect
                return
            self.entry = None
            if reason == reasons.EOF:
                self.update.emit(self.token, "eof", None)
            elif reason == reasons.ERROR:
                self.update.emit(self.token, "stopped", None)
                why = {
                    mpv.ErrorCode.UNKNOWN_FORMAT: "The format is unsupported or the file is damaged.",
                    mpv.ErrorCode.LOADING_FAILED: "The file or stream could not be read.",
                    mpv.ErrorCode.AO_INIT_FAILED: "The audio device could not start.",
                    mpv.ErrorCode.VO_INIT_FAILED: "Video output could not start.",
                }.get(code, f"The engine could not play this media (error {code}).")
                self.failed.emit("Playback failed", why,
                                 "Check the source, connection and device drivers. Try another file.")
        elif action == "fit":
            mode, = args
            engine.video_unscaled = mode == "100%"
            engine.panscan = 1 if mode == "Fill" else 0
            engine.video_aspect_override = mode if mode in ("16:9", "4:3") else "-1"
        elif action == "hwdec":
            engine.hwdec = args[0]
            self.options["hwdec"] = args[0]
            self.update.emit(0, "mode", args[0])
        elif action == "screenshot":
            engine.screenshot_dir = args[0]
            engine.command("screenshot", "subtitles")
        elif action == "set":
            name, value = args
            setattr(engine, name, value)
        else:
            engine.command(action, *args)
