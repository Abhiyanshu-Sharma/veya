import os, subprocess
from PySide6.QtWidgets import QApplication, QHBoxLayout, QMainWindow, QStackedWidget, QWidget
from services.settings.settings_service import SettingsService
from ui.components.sidebar import Sidebar
from ui.pages.cli import CLIPage
from ui.pages.gui_workspace import GUIWorkspacePage
from ui.pages.overview import OverviewPage
from ui.pages.repositories import RepositoriesPage
from ui.pages.repository_details import RepositoryDetailsPage
from ui.pages.settings import SettingsPage
from ui.theme import build_global_stylesheet
from ui.dialogs.workspace_dialog import WorkspaceDialog

from datetime import datetime


class MainWindow(QMainWindow):

    def __init__(self, github_client_id):
        super().__init__()

        self.github_client_id = github_client_id
        self.settings_service = SettingsService()

        self.setWindowTitle("Veya")
        self.resize(1000, 650)

        central_widget = QWidget()
        central_widget.setObjectName("centralWidget")
        self.setCentralWidget(central_widget)

        main_layout = QHBoxLayout(central_widget)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        self.sidebar = Sidebar()
        main_layout.addWidget(self.sidebar)

        self.pages = QStackedWidget()

        self.overview_page = OverviewPage(github_client_id)
        self.repositories_page = RepositoriesPage()
        self.repository_details_page = RepositoryDetailsPage()
        self.cli_page = CLIPage()
        self.gui_workspace = GUIWorkspacePage()
        self.settings_page = SettingsPage(self.settings_service)

        self.repository_details_page.back_requested.connect(self.show_repositories)
        self.repositories_page.repository_selected.connect(self.show_repository_details)

        self.repository_details_page.gui_workspace_requested.connect(self.open_repo_gui_workspace)
        self.repository_details_page.cli_workspace_requested.connect(self.open_repo_cli_workspace)

        self.overview_page.load_github_profile()

        self.overview_page.recent_projects.repository_clicked.connect(self.show_repository_details)
        self._refresh_recent_repositories()

        self.overview_page.gui_requested.connect(
            lambda: self.pages.setCurrentWidget(self.gui_workspace)
        )
        self.overview_page.cli_requested.connect(
            lambda: self.pages.setCurrentWidget(self.cli_workspace if hasattr(self, "cli_workspace") else self.cli_page)
        )

        self.gui_workspace.back_requested.connect(
            lambda: self.pages.setCurrentWidget(self.repository_details_page)
        )
        self.cli_page.back_requested.connect(
            lambda: self.pages.setCurrentWidget(self.repository_details_page)
        )

        self.pages.addWidget(self.overview_page)
        self.pages.addWidget(self.repositories_page)
        self.pages.addWidget(self.repository_details_page)
        self.pages.addWidget(self.cli_page)
        self.pages.addWidget(self.gui_workspace)
        self.pages.addWidget(self.settings_page)

        main_layout.addWidget(self.pages)

        self.sidebar.overview_btn.clicked.connect(
            lambda: self.pages.setCurrentWidget(self.overview_page)
        )
        self.sidebar.repositories_btn.clicked.connect(self.show_repositories)
        self.sidebar.settings_btn.clicked.connect(self.show_settings)

        self.settings_page.theme_changed.connect(self.apply_theme)

        # Apply saved theme and startup page
        saved_theme = self.settings_service.get("theme", "Dark")
        self.apply_theme(saved_theme)
        self._open_startup_page()

    def apply_theme(self, theme_name):
        app = QApplication.instance()
        if app:
            app.setStyleSheet(build_global_stylesheet(theme_name))
        self.sidebar.apply_theme(theme_name)

    def _open_startup_page(self):
        startup = self.settings_service.get("startup_page", "Overview")
        if startup == "Repositories":
            self.sidebar.repositories_btn.setChecked(True)
            self.show_repositories()
        elif startup == "GUI Workspace":
            self.pages.setCurrentWidget(self.gui_workspace)
        elif startup == "CLI Workspace":
            self.pages.setCurrentWidget(self.cli_page)
        else:
            self.sidebar.overview_btn.setChecked(True)
            self.pages.setCurrentWidget(self.overview_page)

    def show_repositories(self):
        self.repositories_page.load_repositories()
        self.pages.setCurrentWidget(self.repositories_page)

    def _record_recent_repository(self, repo):
        if not repo:
            return
        full_name = repo.get("full_name") or repo.get("name")
        recent = self.settings_service.get("recent_repositories", [])
        recent = [r for r in recent if (r.get("full_name") or r.get("name")) != full_name]

        entry = dict(repo)
        entry["last_opened"] = datetime.now().isoformat()
        recent.insert(0, entry)
        recent = recent[:4]

        self.settings_service.set("recent_repositories", recent)
        self._refresh_recent_repositories()

    def _refresh_recent_repositories(self):
        recent = self.settings_service.get("recent_repositories", [])
        self.overview_page.recent_projects.set_repositories(recent)

    def show_repository_details(self, repo):
        self._record_recent_repository(repo)
        self.repository_details_page.set_repository(repo)
        self.pages.setCurrentWidget(self.repository_details_page)

    def show_settings(self):
        self.settings_page.load_values()
        self.pages.setCurrentWidget(self.settings_page)

    def show_settings(self):
        self.settings_page.load_values()
        self.pages.setCurrentWidget(self.settings_page)

    def _find_local_clone_by_remote(self, root_dir, full_name, max_depth=5):
        if not root_dir or not os.path.isdir(root_dir):
            return None

        target_suffix = f"{full_name.lower()}.git"
        target_plain = full_name.lower()
        base_depth = root_dir.rstrip(os.sep).count(os.sep)

        for current_root, dirs, _ in os.walk(root_dir):
            depth = current_root.rstrip(os.sep).count(os.sep) - base_depth
            dirs[:] = [
                d for d in dirs
                if not d.startswith(".")
                and not d.startswith("$")
                and d not in {
                    "venv", ".venv", "node_modules", "__pycache__",
                    "Veya_Workspaces", "System Volume Information", "Recovery"
                }
            ]
            if depth > max_depth:
                dirs[:] = []
                continue

            git_dir = os.path.join(current_root, ".git")
            if os.path.isdir(git_dir):
                dirs[:] = []
                res = subprocess.run(
                    ["git", "-C", current_root, "remote", "get-url", "origin"],
                    capture_output=True,
                    text=True
                )
                if res.returncode == 0:
                    remote_url = res.stdout.strip().lower()
                    if remote_url.endswith(target_suffix) or remote_url.endswith(target_plain):
                        return current_root
        return None

    def _resolve_repo_workspace(self, repo):
        repo_name = repo.get("name")
        full_name = repo.get("full_name") or repo_name
        saved_paths = self.settings_service.get("repo_workspaces", {})

        # 1. Return previously resolved path (ignoring auto-created Veya_Workspaces copies)
        local_path = saved_paths.get(full_name)
        if local_path and "Veya_Workspaces" not in local_path and os.path.isdir(local_path):
            return local_path

       # 2. Scan the entire drive root (e.g. D:\) up to 5 levels deep by Git remote URL
        veya_root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
        drive_root = os.path.splitdrive(veya_root)[0] + os.sep  # e.g. D:\
        coding_root = os.path.dirname(os.path.dirname(veya_root))

        for root in (drive_root, os.path.expanduser("~")):
            found = self._find_local_clone_by_remote(root, full_name, max_depth=5)
            if found:
                saved_paths[full_name] = found
                self.settings_service.set("repo_workspaces", saved_paths)
                return found

        # 3. Only if truly not on your PC anywhere -> clone into Veya_Workspaces
        clone_url = repo.get("clone_url")
        if clone_url:
            base_dir = os.path.join(coding_root, "Veya_Workspaces")
            os.makedirs(base_dir, exist_ok=True)
            target_dir = os.path.join(base_dir, repo_name)
            if not os.path.isdir(target_dir):
                result = subprocess.run(
                    ["git", "clone", clone_url, target_dir],
                    capture_output=True,
                    text=True
                )
                if result.returncode != 0:
                    return None
            saved_paths[full_name] = target_dir
            self.settings_service.set("repo_workspaces", saved_paths)
            return target_dir

        return None

    def open_repo_gui_workspace(self, repo):
        self._record_recent_repository(repo)
        path = self._resolve_repo_workspace(repo)
        if not path:
            return
        self.gui_workspace.set_workspace(path)
        self.pages.setCurrentWidget(self.gui_workspace)

    def open_repo_cli_workspace(self, repo):
        self._record_recent_repository(repo)
        path = self._resolve_repo_workspace(repo)
        if not path:
            return
        self.cli_page.set_workspace(path)
        self.pages.setCurrentWidget(self.cli_page)