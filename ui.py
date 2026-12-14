import logging
import os

from PySide6.QtCore import QEvent, QPointF, QRectF, Qt, QTimer, QUrl, Slot
from PySide6.QtGui import (QActionGroup, QColor, QCursor, QDesktopServices, QIcon,
                           QKeySequence, QPainter, QPixmap, QPolygonF)
from PySide6.QtWidgets import (QApplication, QFileDialog, QFrame, QHBoxLayout,
                               QInputDialog, QLabel, QMainWindow, QMessageBox,
                               QPushButton, QSlider, QStyle, QToolButton,
                               QVBoxLayout, QWidget)

from player import Playback
from playlist import Playlist
from settings import CONFIG, MIN_SIZE


CONTROLS_HIDE_MS = 3000
POINTER_POLL_MS = 80
TIMELINE_STEPS = 10_000
SPEED_STEP = 0.25
MAX_SPEED = 4

STYLE = """
QWidget {background:#121212; color:#e6e6e6; font:10pt "Segoe UI";}
QMenuBar, QMenu, QDockWidget, QDockWidget::title, #controls {background:#1c1c1c;}
QMenuBar::item {padding:6px 12px;}
QMenu::item {padding:6px 26px;}
QMenu::item:selected, QMenuBar::item:selected, QListWidget::item:selected {background:#245432;}
QMenu::item:disabled, QPushButton:disabled {color:#898989;}
QMenu::separator {height:1px; background:#383838; margin:5px;}
QDockWidget::title {padding:9px; font-weight:bold;}
QDockWidget QWidget {background:#1c1c1c;}
QListWidget {border:0;}
QListWidget::item {padding:8px; border-radius:4px;}
QPushButton, QComboBox {background:#303030; border:0; border-radius:5px; padding:7px;}
QLineEdit {padding:6px; border:1px solid #505050;}
QToolButton, #controls QLabel {background:transparent; border:none;}
QToolButton {border-radius:5px; padding:5px;}
QToolButton:hover, QPushButton:hover, QComboBox:hover {background:#414141;}
QToolButton:checked {background:#245432;}
#play, #primary {background:#2ea043; color:white; font-weight:bold;}
#play:hover, #primary:hover {background:#348e44;}
#play {border-radius:18px;}
#primary {padding:10px 24px;}
#title {font-size:22pt; font-weight:bold;}
#hint, #decoder {color:#b1b1b1;}
QSlider {background:transparent;}
QSlider::groove:horizontal {height:4px; background:#454545; border-radius:2px;}
QSlider::sub-page:horizontal {background:#2ea043; border-radius:2px;}
QSlider::handle:horizontal {width:12px; margin:-4px 0; border-radius:6px; background:#e6e6e6;}
QToolTip {background:#242424; color:white; padding:4px; border:1px solid #484848;}
"""


def clock(seconds):
    minutes, sec = divmod(int(max(0, seconds)), 60)
    hours, minutes = divmod(minutes, 60)
    return (f"{hours}:" if hours else "") + f"{minutes:02}:{sec:02}"


def logo():
    image = QPixmap(88, 88)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor("#2ea043"))
    painter.drawRoundedRect(4, 4, 80, 80, 24, 24)
    painter.setBrush(QColor("white"))
    painter.drawPolygon(QPolygonF([QPointF(34, 24), QPointF(66, 44), QPointF(34, 64)]))
    painter.end()
    return image


def media_icon(icon):
    image = QApplication.style().standardIcon(icon).pixmap(20, 20)
    painter = QPainter(image)
    painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceIn)
    painter.fillRect(image.rect(), QColor("#e6e6e6"))
    painter.end()
    return QIcon(image)


class Timeline(QSlider):
    def __init__(self):
        super().__init__(Qt.Orientation.Horizontal)
        self.setRange(0, TIMELINE_STEPS)
        self.setFixedHeight(20)
        self.ranges = []
        self.duration = 0
        self.setEnabled(False)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        width = self.width() - 12

        def segment(start, end, color):
            p.setBrush(QColor(color))
            p.drawRoundedRect(QRectF(6 + width * start, 8, width * (end - start), 4), 2, 2)

        segment(0, 1, "#414141")
        if self.duration:
            for part in self.ranges:
                segment(max(0, part["start"] / self.duration),
                        min(1, part["end"] / self.duration), "#848484")
        fraction = self.value() / self.maximum()
        segment(0, fraction, "#2ea043")
        if self.isEnabled():
            p.setBrush(QColor("#e6e6e6"))
            p.drawEllipse(QPointF(6 + width * fraction, 10), 6, 6)
        p.end()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.setSliderDown(True)
            self.mouseMoveEvent(event)

    def mouseMoveEvent(self, event):
        if self.isSliderDown():
            fraction = (event.position().x() - 6) / max(1, self.width() - 12)
            self.setSliderPosition(round(self.maximum() * fraction))

    def mouseReleaseEvent(self, event):
        self.setSliderDown(False)

    def seconds(self):
        return self.duration * self.value() / self.maximum()


class Window(QMainWindow):
    def __init__(self, settings, errors, arguments):
        super().__init__()
        self.settings = settings
        self.errors = errors
        self.arguments = arguments
        self.engine = None
        self.token = 0
        self.key = None
        self.position = 0
        self.playing = self.paused = self.muted = self.closing = False
        self.speed = 1.0
        self.tracks = []
        self.selected = {}
        self.setWindowTitle("MediaPlayer")
        self.setWindowIcon(QIcon(logo()))
        self.setMinimumSize(*MIN_SIZE)
        self.resize(*settings.data["size"])
        self.setAcceptDrops(True)
        QApplication.instance().setStyleSheet(STYLE)
        self.queue = Playlist(self, settings.data["playlist"])
        self.queue.play.connect(self.open_item)
        self.queue.add.connect(lambda: self.files(False))
        self.queue.removed_current.connect(self.stop)
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self.queue)
        self.queue.hide()
        self.build_menus()
        body = QWidget()
        layout = QVBoxLayout(body)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.home = self.welcome()
        layout.addWidget(self.home, 1)
        self.video = QWidget()
        self.video.setAttribute(Qt.WidgetAttribute.WA_NativeWindow)
        self.video.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)
        self.video.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
        self.video.hide()
        layout.addWidget(self.video, 1)
        self.controls = self.build_controls()
        layout.addWidget(self.controls)
        self.setCentralWidget(body)
        self.hide_timer = QTimer(self, singleShot=True, interval=CONTROLS_HIDE_MS)
        self.hide_timer.timeout.connect(self.controls.hide)
        self.pointer = QTimer(self, interval=POINTER_POLL_MS)
        self.pointer.timeout.connect(self.track_mouse)
        self.shortcuts = {
            "Space": self.play_pause,
            "Left": lambda: self.send("seek", -5, "relative+exact"),
            "Right": lambda: self.send("seek", 5, "relative+exact"),
            "Ctrl+Left": lambda: self.send("seek", -30, "relative+exact"),
            "Ctrl+Right": lambda: self.send("seek", 30, "relative+exact"),
            "Up": lambda: self.volume.setValue(self.volume.value() + 5),
            "Down": lambda: self.volume.setValue(self.volume.value() - 5),
            "M": lambda: self.send("cycle", "mute"),
            "F": self.fullscreen,
            "Return": self.fullscreen,
            "Enter": self.fullscreen,
            "Esc": lambda: self.isFullScreen() and self.fullscreen(),
            "S": self.screenshot,
            "[": lambda: self.set_speed(self.speed - SPEED_STEP),
            "]": lambda: self.set_speed(self.speed + SPEED_STEP),
            "Backspace": lambda: self.set_speed(1),
            ".": lambda: self.send("frame-step"),
            ",": lambda: self.send("frame-back-step"),
            "PgDown": lambda: self.advance(1),
            "PgUp": lambda: self.advance(-1),
            "T": self.top,
            "P": self.toggle_playlist,
            "H": self.hardware,
            "Ctrl+O": self.files,
            "Ctrl+U": self.url,
        }
        QApplication.instance().installEventFilter(self)
        self.setEnabled(False)

    def eventFilter(self, obj, event):
        if (event.type() == QEvent.Type.KeyPress and self.isEnabled()
                and isinstance(obj, QWidget) and obj.window() is self
                and not QApplication.activeModalWidget() and not QApplication.activePopupWidget()):
            key = QKeySequence(event.keyCombination()).toString().removeprefix("Num+")
            if key in self.shortcuts:
                self.shortcuts[key]()
                return True
        return super().eventFilter(obj, event)

    def start(self):
        self.engine = Playback(int(self.video.winId()), self.settings.data)
        queued = Qt.ConnectionType.QueuedConnection
        self.engine.update.connect(self.receive, queued)
        self.engine.failed.connect(self.errors.show, queued)
        self.engine.finished.connect(self.shutdown, queued)
        self.engine.start()

    def welcome(self):
        panel = QWidget()
        column = QVBoxLayout(panel)
        column.setSpacing(10)
        column.addStretch()
        image = QLabel()
        image.setPixmap(logo())
        title = QLabel("MediaPlayer")
        title.setObjectName("title")
        hint = QLabel("Drop a file here or open a stream")
        hint.setObjectName("hint")
        for item in (image, title, hint):
            column.addWidget(item, 0, Qt.AlignmentFlag.AlignCenter)
        column.addSpacing(12)
        buttons = QHBoxLayout()
        buttons.addStretch()
        for label, callback in (("Open file", self.files), ("Open URL", self.url)):
            button = QPushButton(label)
            if label == "Open file":
                button.setObjectName("primary")
            button.clicked.connect(lambda checked=False, fn=callback: fn())
            buttons.addWidget(button)
        buttons.addStretch()
        column.addLayout(buttons)
        column.addStretch()
        return panel

    def build_menus(self):
        def action(menu, label, callback):
            item = menu.addAction(label)
            item.triggered.connect(lambda checked=False: callback())
            return item

        file = self.menuBar().addMenu("File")
        action(file, "Open file…\tCtrl+O", self.files)
        action(file, "Open URL…\tCtrl+U", self.url)
        action(file, "Capture screenshot…\tS", self.screenshot)
        playback = self.menuBar().addMenu("Playback")
        action(playback, "Play / pause\tSpace", self.play_pause)
        action(playback, "Stop", self.stop)
        action(playback, "Previous frame\t,", lambda: self.send("frame-back-step"))
        action(playback, "Next frame\t.", lambda: self.send("frame-step"))
        action(playback, "Playlist\tP", self.toggle_playlist)
        self.audio = self.menuBar().addMenu("Audio")
        self.subs = self.menuBar().addMenu("Subtitles")
        self.audio.aboutToShow.connect(lambda: self.track_menu("audio"))
        self.subs.aboutToShow.connect(lambda: self.track_menu("sub"))
        self.speeds = self.menuBar().addMenu("Speed")
        for step in range(1, int(MAX_SPEED / SPEED_STEP) + 1):
            speed = step * SPEED_STEP
            action(self.speeds, f"{speed:g}×", lambda s=speed: self.set_speed(s))
        video = self.menuBar().addMenu("Video")
        action(video, "Fullscreen\tF", self.fullscreen)
        self.top_action = action(video, "Always on top\tT", self.top)
        self.top_action.setCheckable(True)
        self.hw_action = action(video, "Hardware decoding (auto-safe)\tH", self.hardware)
        self.hw_action.setCheckable(True)
        self.hw_action.setChecked(self.settings.data["hwdec"] != "no")
        video.addSeparator()
        fit = QActionGroup(video)
        for mode in ("Fit", "Fill", "100%", "16:9", "4:3"):
            item = action(video, mode, lambda m=mode: self.send("fit", m))
            fit.addAction(item)
            item.setCheckable(True)
            item.setChecked(mode == "Fit")
        action(self.menuBar().addMenu("Help"), "Open log folder", self.open_logs)

    def build_controls(self):
        frame = QFrame()
        frame.setObjectName("controls")
        layout = QVBoxLayout(frame)
        layout.setContentsMargins(14, 2, 14, 10)
        layout.setSpacing(2)
        self.timeline = Timeline()
        layout.addWidget(self.timeline)
        self.timeline.sliderReleased.connect(
            lambda: self.send("seek", self.timeline.seconds(), "absolute+exact"))
        self.timeline.sliderMoved.connect(
            lambda v: self.show_time(self.timeline.duration * v / self.timeline.maximum()))
        row = QHBoxLayout()
        row.setSpacing(5)
        layout.addLayout(row)

        def tool(icon, tip, callback):
            button = QToolButton()
            if icon:
                button.setIcon(media_icon(icon))
            button.setToolTip(tip)
            button.setAccessibleName(tip)
            button.clicked.connect(lambda checked=False: callback())
            row.addWidget(button)
            return button

        icons = QStyle.StandardPixmap
        tool(icons.SP_MediaSkipBackward, "Previous (Page Up)", lambda: self.advance(-1))
        self.play_button = tool(icons.SP_MediaPlay, "Play / pause (Space)", self.play_pause)
        self.play_button.setObjectName("play")
        self.play_button.setFixedSize(36, 36)
        tool(icons.SP_MediaStop, "Stop", self.stop)
        tool(icons.SP_MediaSkipForward, "Next (Page Down)", lambda: self.advance(1))
        self.time_label = QLabel("00:00 / --:--")
        row.addWidget(self.time_label)
        row.addStretch()
        self.decoder = QLabel("Decoder: idle")
        self.decoder.setObjectName("decoder")
        row.addWidget(self.decoder)
        self.rate = tool(None, "Playback speed", self.show_speeds)
        self.rate.setText("1×")
        self.mute_button = tool(icons.SP_MediaVolume, "Mute (M)", lambda: self.send("cycle", "mute"))
        self.volume = QSlider(Qt.Orientation.Horizontal)
        self.volume.setFixedWidth(86)
        self.volume.setRange(0, 100)
        self.volume.setValue(self.settings.data["volume"])
        self.volume.valueChanged.connect(self.volume_changed)
        row.addWidget(self.volume)
        tool(None, "Playlist (P)", self.toggle_playlist).setText("☷")
        tool(None, "Fullscreen (F)", self.fullscreen).setText("⛶")
        return frame

    def show_speeds(self):
        self.speeds.popup(self.rate.mapToGlobal(self.rate.rect().topLeft()))

    def send(self, action, *args):
        if self.engine and not self.closing:
            self.engine.send(action, *args)

    def volume_changed(self, value):
        self.settings.data["volume"] = value
        self.volume.setToolTip(f"{value}%")
        self.send("set", "volume", value)

    def set_speed(self, value):
        self.speed = min(MAX_SPEED, max(SPEED_STEP, value))
        self.send("set", "speed", self.speed)

    def hardware(self):
        self.send("hwdec", "no" if self.settings.data["hwdec"] != "no" else "auto-safe")

    def track_menu(self, kind):
        menu = self.audio if kind == "audio" else self.subs
        menu.clear()
        prop = "aid" if kind == "audio" else "sid"
        if kind == "sub":
            menu.addAction("Load subtitles…", self.subtitle)
            menu.addSeparator()
        choices = [("Off", "no")] if kind == "sub" else []
        for track in self.tracks:
            if track["type"] == kind:
                parts = [str(track["id"]), track.get("lang"), track.get("title"), track.get("codec")]
                choices.append((" · ".join(str(p) for p in parts if p), track["id"]))
        if not choices:
            menu.addAction("No audio tracks").setEnabled(False)
        for label, number in choices:
            item = menu.addAction(label.replace("&", "&&"))
            item.setCheckable(True)
            selected = self.selected.get(prop) or "no"
            item.setChecked(str(selected) == str(number))
            item.triggered.connect(lambda checked=False, n=number: self.send("set", prop, n))

    def subtitle(self):
        path, _ = QFileDialog.getOpenFileName(self, "Load subtitles")
        if path:
            self.send("sub-add", path, "select")

    def screenshot(self):
        folder = QFileDialog.getExistingDirectory(self, "Save screenshot in")
        if folder:
            self.send("screenshot", folder)

    def open_logs(self):
        if not QDesktopServices.openUrl(QUrl.fromLocalFile(str(CONFIG))):
            self.errors.show("Cannot open the log folder", "Windows could not launch Explorer.",
                             f"Open {CONFIG} manually.")

    def files(self, play=True):
        paths, _ = QFileDialog.getOpenFileNames(self, "Open media")
        self.add_paths(paths, play)

    def url(self):
        url, ok = QInputDialog.getText(self, "Open URL", "Stream URL")
        if ok and url.strip():
            self.add_paths([url.strip()])

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event):
        self.add_paths([u.toLocalFile() if u.isLocalFile() else u.toString()
                        for u in event.mimeData().urls()])
        event.acceptProposedAction()

    def add_paths(self, paths, play=True):
        if paths:
            first = self.queue.append([p if "://" in p else os.path.abspath(p) for p in paths])
            if play:
                self.open_item(first)

    def toggle_playlist(self):
        self.queue.setVisible(not self.queue.isVisible())

    def fullscreen(self):
        if self.isFullScreen():
            self.pointer.stop()
            self.hide_timer.stop()
            self.controls.show()
            self.menuBar().show()
            self.queue.setVisible(self.was_docked)
            if self.was_maximized:
                self.showMaximized()
            else:
                self.showNormal()
        else:
            self.was_maximized = self.isMaximized()
            self.was_docked = self.queue.isVisible()
            self.queue.hide()
            self.menuBar().hide()
            self.showFullScreen()
            self.last_mouse = QCursor.pos()
            self.pointer.start()
            self.hide_timer.start()

    def track_mouse(self):
        # The native video child can receive movement instead of Qt.
        point = QCursor.pos()
        if point != self.last_mouse:
            self.last_mouse = point
            self.controls.show()
            self.hide_timer.start()

    def top(self):
        flag = Qt.WindowType.WindowStaysOnTopHint
        enabled = not bool(self.windowFlags() & flag)
        self.setWindowFlag(flag, enabled)
        self.top_action.setChecked(enabled)
        self.show()

    def play_pause(self):
        if self.playing:
            self.send("cycle", "pause")
        elif self.queue.list.count():
            self.open_item(self.queue.list.currentItem() or self.queue.list.item(0))
        else:
            self.files()

    def advance(self, delta, automatic=False):
        item = self.queue.adjacent(delta, automatic)
        if item:
            self.open_item(item)
        elif automatic:
            self.reset_player()

    def open_item(self, item):
        self.remember()
        self.reset_player()
        self.queue.select(item)
        self.playing = True
        self.path = item.data(Qt.ItemDataRole.UserRole)
        self.setWindowTitle(f"{item.text()} — MediaPlayer")
        self.home.hide()
        self.video.show()
        self.send("prepare", self.token, self.path)

    def stop(self):
        self.remember()
        self.send("stop")
        self.reset_player()

    def reset_player(self):
        self.token += 1
        self.key = None
        self.playing = False
        self.position = 0
        self.timeline.duration = 0
        self.timeline.ranges = []
        self.timeline.setEnabled(False)
        self.timeline.setValue(0)
        self.show_time(0)
        self.decoder.setText("Decoder: idle")
        self.tracks.clear()
        self.selected.clear()
        self.video.hide()
        self.home.show()
        self.setWindowTitle("MediaPlayer")
        self.play_icon()

    def play_icon(self):
        icons = QStyle.StandardPixmap
        icon = icons.SP_MediaPause if self.playing and not self.paused else icons.SP_MediaPlay
        self.play_button.setIcon(media_icon(icon))

    def show_time(self, seconds):
        end = clock(self.timeline.duration) if self.timeline.duration else "--:--"
        self.time_label.setText(f"{clock(seconds)} / {end}")

    @Slot(int, str, object)
    def receive(self, token, name, value):
        if self.closing or (token and token != self.token):
            return
        if name == "ready":
            logging.info("Engine ready: %s", value)
            self.setEnabled(True)
            self.add_paths(self.arguments)
        elif name == "prepared":
            self.prepare(value)
        elif name == "loaded":
            self.play_icon()
        elif name == "eof":
            self.settings.remember(self.key, 0)
            self.key = None
            self.advance(1, True)
        elif name == "stopped":
            self.reset_player()
        elif name == "duration":
            self.timeline.duration = max(0, value or 0)
            self.timeline.setEnabled(bool(self.timeline.duration))
            self.show_time(self.position)
        elif name == "time-pos" and value is not None:
            self.position = max(0, value)
            if not self.timeline.isSliderDown():
                if self.timeline.duration:
                    self.timeline.setValue(round(value / self.timeline.duration * self.timeline.maximum()))
                self.show_time(value)
        elif name == "demuxer-cache-state":
            self.timeline.ranges = (value or {}).get("seekable-ranges", [])
            self.timeline.update()
        elif name == "track-list":
            self.tracks = value or []
        elif name in ("sid", "aid"):
            self.selected[name] = value
        elif name == "pause":
            self.paused = bool(value)
            self.play_icon()
        elif name == "hwdec-current":
            state = "Software" if value == "no" else value or "idle"
            self.decoder.setText(f"Decoder: {state}")
        elif name == "mode":
            self.settings.data["hwdec"] = value
            self.hw_action.setChecked(value != "no")
        elif name == "speed" and value:
            self.speed = float(value)
            self.rate.setText(f"{self.speed:g}×")
        elif name == "mute":
            self.muted = bool(value)
            icons = QStyle.StandardPixmap
            icon = icons.SP_MediaVolumeMuted if value else icons.SP_MediaVolume
            self.mute_button.setIcon(media_icon(icon))

    def closeEvent(self, event):
        if self.closing:
            event.ignore()
            return
        self.closing = True
        self.remember()
        if not self.isFullScreen() and not self.isMaximized():
            self.settings.data["size"] = [self.width(), self.height()]
        self.settings.data["playlist"] = self.queue.paths()
        try:
            self.settings.save()
        except OSError as exc:
            self.errors.show("Settings were not saved", str(exc), f"Check write access to {CONFIG}.")
        if self.engine and self.engine.isRunning():
            event.ignore()
            self.setEnabled(False)
            self.engine.send("exit")
        else:
            event.accept()

    @Slot()
    def shutdown(self):
        if QApplication.activeModalWidget():
            QTimer.singleShot(100, self.shutdown)
        elif self.closing:
            QApplication.instance().exit(0)
        else:
            QApplication.instance().exit(1)

    def remember(self):
        if self.position > 0:
            self.settings.remember(self.key, self.position)

    def prepare(self, key):
        self.key = key
        position = self.settings.data["positions"].get(key, 0)
        if position:
            reply = QMessageBox.question(self, "Resume playback",
                                         f"Continue from {clock(position)}?")
            if reply != QMessageBox.StandardButton.Yes:
                self.settings.remember(key, 0)
                position = 0
        self.send("load", self.token, self.path, position)
