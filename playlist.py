import random
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QDockWidget, QHBoxLayout,
                               QListWidget, QListWidgetItem, QPushButton, QVBoxLayout,
                               QWidget)


class Playlist(QDockWidget):
    play = Signal(object)
    add = Signal()
    removed_current = Signal()

    def __init__(self, parent, paths):
        super().__init__("Playlist", parent)
        self.setFeatures(QDockWidget.DockWidgetFeature.DockWidgetClosable)
        self.setAllowedAreas(Qt.DockWidgetArea.RightDockWidgetArea)
        body = QWidget()
        layout = QVBoxLayout(body)
        self.list = QListWidget()
        self.list.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.list.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.list.itemDoubleClicked.connect(self.play.emit)
        self.active = None
        layout.addWidget(self.list)
        row = QHBoxLayout()
        for label, handler in (("+ Add", self.add.emit), ("Remove", self.remove),
                               ("Shuffle", self.shuffle)):
            button = QPushButton(label)
            button.clicked.connect(lambda checked=False, fn=handler: fn())
            row.addWidget(button)
        layout.addLayout(row)
        self.repeat = QComboBox()
        self.repeat.addItems(["Repeat off", "Repeat one", "Repeat all"])
        layout.addWidget(self.repeat)
        self.setWidget(body)
        self.append(paths)

    def append(self, paths):
        first = self.list.count()
        for path in paths:
            item = QListWidgetItem(path if "://" in path else Path(path).name)
            item.setToolTip(path)
            item.setData(Qt.ItemDataRole.UserRole, path)
            self.list.addItem(item)
        return self.list.item(first)

    def paths(self):
        return [self.list.item(i).data(Qt.ItemDataRole.UserRole)
                for i in range(self.list.count())]

    def select(self, item):
        if self.active is not None:
            font = self.active.font()
            font.setBold(False)
            self.active.setFont(font)
        self.active = item
        if item is not None:
            font = item.font()
            font.setBold(True)
            item.setFont(font)
            self.list.setCurrentItem(item)

    def remove(self):
        item = self.list.currentItem()
        if item is None:
            return
        if item is self.active:
            self.removed_current.emit()
            self.select(None)
        self.list.takeItem(self.list.row(item))

    def shuffle(self):
        items = [self.list.takeItem(0) for _ in range(self.list.count())]
        if self.active is not None:
            items.remove(self.active)
        random.shuffle(items)
        if self.active is not None:
            items.insert(0, self.active)
        for item in items:
            self.list.addItem(item)
        self.list.setCurrentItem(self.active or self.list.item(0))

    def adjacent(self, delta, automatic=False):
        count = self.list.count()
        if not count:
            return None
        if self.active is None:
            return self.list.currentItem() or self.list.item(0)
        if automatic and self.repeat.currentIndex() == 1:
            return self.active
        target = self.list.row(self.active) + delta
        if automatic and target >= count and self.repeat.currentIndex() != 2:
            return None
        return self.list.item(target % count)
