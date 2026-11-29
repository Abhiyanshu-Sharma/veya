from datetime import datetime
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)


class RecentRepoRow(QFrame):

    clicked = Signal(dict)

    def __init__(self, repo, parent=None):
        super().__init__(parent)
        self.repo = repo
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setStyleSheet("""
            QFrame {
                background-color: #0D1117;
                border: 1px solid #30363D;
                border-radius: 8px;
            }
            QFrame:hover {
                border: 1px solid #58A6FF;
            }
            QLabel {
                background: transparent;
                border: none;
            }
        """)

        row = QHBoxLayout(self)
        row.setContentsMargins(14, 10, 14, 10)
        row.setSpacing(12)

        name_label = QLabel(repo.get("name", "Repository"))
        name_label.setStyleSheet("font-size: 13px; font-weight: bold; color: #E6EDF3;")

        language = repo.get("language") or ""
        lang_label = QLabel(language)
        lang_label.setStyleSheet("font-size: 12px; color: #8B949E;")

        opened_at = repo.get("last_opened")
        time_text = self._format_opened(opened_at)
        time_label = QLabel(time_text)
        time_label.setStyleSheet("font-size: 12px; color: #8B949E;")

        row.addWidget(name_label)
        if language:
            row.addWidget(lang_label)
        row.addStretch()
        if time_text:
            row.addWidget(time_label)

    def _format_opened(self, iso_str):
        if not iso_str:
            return ""
        try:
            dt = datetime.fromisoformat(iso_str)
            return dt.strftime("%d %b, %I:%M %p")
        except ValueError:
            return ""

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self.repo)
        super().mousePressEvent(event)


class RecentProjects(QWidget):

    repository_clicked = Signal(dict)

    def __init__(self, parent=None):
        super().__init__(parent)

        self.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Maximum
        )

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)

        recent_title = QLabel("Recently working on")
        recent_title.setStyleSheet("""
            font-size: 16px;
            font-weight: bold;
            color: #E6EDF3;
            background-color: transparent;
        """)
        layout.addWidget(recent_title)

        self.recent_container = QFrame()
        self.recent_container.setStyleSheet("""
            QFrame {
                background-color: #161B22;
                border: 1px solid #30363D;
                border-radius: 10px;
            }
        """)

        self.recent_layout = QVBoxLayout(self.recent_container)
        self.recent_layout.setContentsMargins(14, 12, 14, 12)
        self.recent_layout.setSpacing(8)

        layout.addWidget(self.recent_container)
        self.set_repositories([])

    def set_repositories(self, repos):
        while self.recent_layout.count():
            item = self.recent_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        if not repos:
            empty_label = QLabel("Your recently opened repositories will appear here.")
            empty_label.setStyleSheet("""
                color: #8B949E;
                font-size: 13px;
                background-color: transparent;
                border: none;
            """)
            self.recent_layout.addWidget(empty_label)
            return

        for repo in repos:
            row = RecentRepoRow(repo)
            row.clicked.connect(self.repository_clicked.emit)
            self.recent_layout.addWidget(row)