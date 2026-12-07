from datetime import datetime
from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QPushButton, QScrollArea, QVBoxLayout, QWidget,)

from services.github.repo_summary_service import RepoSummaryService
from services.settings.settings_service import SettingsService
from ui.components.language_pie_chart import LanguagePieChart
from ui.components.summary_modal import SummaryModal
from ui.components.technical_pdf_modal import TechnicalPdfModal

class _LanguageBreakdownWorker(QThread):
    finished = Signal(str, list)

    def __init__(self, summary_service, repo):
        super().__init__()
        self.summary_service = summary_service
        self.repo = repo

    def run(self):
        repo_key = self.repo.get("full_name") or self.repo.get("name", "")
        try:
            inspection = self.summary_service.inspect_repository(self.repo)
            breakdown = self.summary_service._compute_language_percentages(
                inspection.get("languages_map", {}),
                inspection.get("paths", []),
                self.repo.get("language") or "Unknown",
            )
            self.finished.emit(repo_key, breakdown)
        except Exception:
            fallback = [{"language": self.repo.get("language") or "Unknown", "percent": 100.0}]
            self.finished.emit(repo_key, fallback)

class ClickableSummaryCard(QFrame):
    clicked = Signal()

    def __init__(self, title, description, parent=None):
        super().__init__(parent)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setStyleSheet("""
            QFrame {
                background-color: #161B22;
                border: 1px solid #30363D;
                border-radius: 8px;
            }
            QFrame:hover {
                border: 1px solid #58A6FF;
            }
            QLabel#summaryTitle {
                font-size: 15px;
                font-weight: bold;
                color: #E6EDF3;
                background: transparent;
                border: none;
            }
            QLabel#summaryDescription {
                font-size: 13px;
                color: #8B949E;
                background: transparent;
                border: none;
            }
        """)

        card_layout = QVBoxLayout(self)
        card_layout.setContentsMargins(16, 14, 16, 14)
        card_layout.setSpacing(8)

        title_label = QLabel(title)
        title_label.setObjectName("summaryTitle")

        description_label = QLabel(description)
        description_label.setObjectName("summaryDescription")
        description_label.setWordWrap(True)

        card_layout.addWidget(title_label)
        card_layout.addWidget(description_label)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mousePressEvent(event)


class RepositoryDetailsPage(QWidget):

    back_requested = Signal()
    gui_workspace_requested = Signal(dict)
    cli_workspace_requested = Signal(dict)

    def __init__(self, parent=None):
        super().__init__(parent)

        self.current_repo = None
        self.summary_service = RepoSummaryService()
        self.settings_service = SettingsService()

        outer_layout = QVBoxLayout(self)
        outer_layout.setContentsMargins(0, 0, 0, 0)

        scroll_area = QScrollArea()
        scroll_area.setWidgetResizable(True)
        scroll_area.setFrameShape(QFrame.Shape.NoFrame)
        scroll_area.setStyleSheet("QScrollArea { background: transparent; border: none; }")
        outer_layout.addWidget(scroll_area)

        scroll_content = QWidget()
        scroll_content.setStyleSheet("background: transparent;")
        layout = QVBoxLayout(scroll_content)
        layout.setContentsMargins(32, 28, 32, 28)
        layout.setSpacing(20)
        layout.setAlignment(Qt.AlignmentFlag.AlignTop)

        self.repository_name = QLabel("Repository Name")
        self.repository_name.setStyleSheet("""
            font-size: 28px;
            font-weight: bold;
            color: #E6EDF3;
        """)

        self.repository_description = QLabel("Repository description")
        self.repository_description.setStyleSheet("""
            font-size: 14px;
            color: #8B949E;
        """)
        self.repository_description.setWordWrap(True)

        self.back_button = QPushButton("←  Repositories")
        self.back_button.clicked.connect(self.back_requested.emit)
        self.back_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.back_button.setStyleSheet("""
            QPushButton {
                background: transparent;
                border: none;
                color: #8B949E;
                font-size: 13px;
                text-align: left;
                padding: 0px;
            }

            QPushButton:hover {
                color: #E6EDF3;
            }
        """)

        layout.addWidget(
            self.back_button,
            alignment=Qt.AlignmentFlag.AlignLeft
        )

        layout.addWidget(self.repository_name)
        layout.addWidget(self.repository_description)

        self.metadata_container = QFrame()
        self.metadata_container.setStyleSheet("""
            QFrame {
                background-color: #161B22;
                border: 1px solid #30363D;
                border-radius: 8px;
            }

            QLabel#metadataTitle {
                font-size: 12px;
                color: #8B949E;
                background: transparent;
                border: none;
            }

            QLabel#metadataValue {
                font-size: 14px;
                font-weight: bold;
                color: #E6EDF3;
                background: transparent;
                border: none;
            }
        """)

        self.metadata_layout = QHBoxLayout(self.metadata_container)
        self.metadata_layout.setContentsMargins(16, 12, 16, 12)
        self.metadata_layout.setSpacing(30)

        layout.addWidget(self.metadata_container)
        self.visibility_value = self.create_metadata_item("Visibility", "Loading...")
        self.branch_value = self.create_metadata_item("Default branch", "Loading...")
        self.language_value = self.create_metadata_item("Language", "Loading...")
        self.updated_value = self.create_metadata_item("Last updated", "Loading...")

        # Language Breakdown card (above Workspace)
        self.language_chart_card = QFrame()
        self.language_chart_card.setStyleSheet("""
            QFrame {
                background-color: #161B22;
                border: 1px solid #30363D;
                border-radius: 8px;
            }
        """)
        self.language_chart_layout = QVBoxLayout(self.language_chart_card)
        self.language_chart_layout.setContentsMargins(18, 14, 18, 14)

        self.language_chart = LanguagePieChart([{"language": "Python", "percent": 100.0}])
        self.language_chart_layout.addWidget(self.language_chart)
        layout.addWidget(self.language_chart_card)

        # Workspace section
        self.workspace_heading = QLabel("Workspace")
        self.workspace_heading.setStyleSheet("""
            font-size: 20px;
            font-weight: bold;
            color: #E6EDF3;
        """)
        layout.addWidget(self.workspace_heading)

        self.workspace_layout = QHBoxLayout()
        self.workspace_layout.setSpacing(16)

        self.gui_card = ClickableSummaryCard(
            "GUI",
            "Open the graphical repository workspace."
        )
        self.gui_card.clicked.connect(
            lambda: self.gui_workspace_requested.emit(self.current_repo) if self.current_repo else None
        )

        self.cli_card = ClickableSummaryCard(
            "CLI",
            "Open the command-line repository workspace."
        )
        self.cli_card.clicked.connect(
            lambda: self.cli_workspace_requested.emit(self.current_repo) if self.current_repo else None
        )

        self.workspace_layout.addWidget(self.gui_card)
        self.workspace_layout.addWidget(self.cli_card)
        layout.addLayout(self.workspace_layout)

        # Repository Summary section
        self.summary_heading = QLabel("Repository Summary")
        self.summary_heading.setStyleSheet("""
            font-size: 20px;
            font-weight: bold;
            color: #E6EDF3;
        """)
        layout.addWidget(self.summary_heading)

        self.simple_summary_card = ClickableSummaryCard(
            "Simple Summary",
            "A readable overview of what this repository does, "
            "its purpose, and its main components."
        )
        self.simple_summary_card.clicked.connect(self.open_simple_summary)
        layout.addWidget(self.simple_summary_card)

        self.technical_summary_card = ClickableSummaryCard(
            "Technical Summary",
            "Generate a detailed technical PDF with language charts, "
            "architecture layers, entry points, and module structure."
        )
        self.technical_summary_card.clicked.connect(self.open_technical_summary)
        layout.addWidget(self.technical_summary_card)

        scroll_area.setWidget(scroll_content)

    def set_repository(self, repo):
        self.current_repo = repo
        self.repository_name.setText(repo["name"])

        description = repo.get("description")
        self.repository_description.setText(
            description if description else "No description provided."
        )

        self.visibility_value.setText(
            "Public" if repo.get("private") is False else "Private"
        )

        self.branch_value.setText(
            repo.get("default_branch") or "Not available"
        )

        primary_lang = repo.get("language") or "Not detected"
        self.language_value.setText(primary_lang)

        updated_at = repo.get("updated_at")
        if updated_at:
            updated_date = datetime.fromisoformat(
                updated_at.replace("Z", "+00:00")
            ).strftime("%d %b %Y")
        else:
            updated_date = "Not available"

        self.updated_value.setText(updated_date)

        # Render immediate single-language placeholder, then fetch exact breakdown async
        self._set_chart_data([{"language": repo.get("language") or "Unknown", "percent": 100.0}])
        self._lang_worker = _LanguageBreakdownWorker(self.summary_service, repo)
        self._lang_worker.finished.connect(self._on_language_breakdown_ready)
        self._lang_worker.start()

    def _set_chart_data(self, breakdown):
        new_chart = LanguagePieChart(breakdown)
        self.language_chart_layout.replaceWidget(self.language_chart, new_chart)
        self.language_chart.deleteLater()
        self.language_chart = new_chart

    def _on_language_breakdown_ready(self, repo_key, breakdown):
        if not self.current_repo:
            return
        active_key = self.current_repo.get("full_name") or self.current_repo.get("name", "")
        if repo_key == active_key and breakdown:
            self._set_chart_data(breakdown)

    def create_metadata_item(self, title, value):
        item_layout = QVBoxLayout()

        title_label = QLabel(title, self.metadata_container)
        value_label = QLabel(value, self.metadata_container)

        title_label.setObjectName("metadataTitle")
        value_label.setObjectName("metadataValue")

        item_layout.addWidget(title_label)
        item_layout.addWidget(value_label)

        self.metadata_layout.addLayout(item_layout)
        return value_label

    def open_simple_summary(self):
        if not self.current_repo:
            return
        current_theme = self.settings_service.get("theme", "Dark")
        modal = SummaryModal(
            summary_service=self.summary_service,
            repo=self.current_repo,
            mode="simple",
            theme_name=current_theme,
            parent=self,
        )
        modal.exec()

    def open_technical_summary(self):
        if not self.current_repo:
            return
        current_theme = self.settings_service.get("theme", "Dark")
        modal = TechnicalPdfModal(
            summary_service=self.summary_service,
            repo=self.current_repo,
            theme_name=current_theme,
            parent=self,
        )
        modal.exec()