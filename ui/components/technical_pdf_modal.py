import base64
from datetime import datetime
from PySide6.QtCore import QBuffer, QIODevice, QRectF, Qt, QThread, Signal
from PySide6.QtGui import (
    QColor,
    QFont,
    QImage,
    QPageLayout,
    QPageSize,
    QPainter,
    QPainterPath,
    QPdfWriter,
    QPen,
    QTextDocument,
)
from PySide6.QtWidgets import (
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QTextBrowser,
    QVBoxLayout,
)

from ui.components.language_pie_chart import get_language_color


class _TechnicalPdfWorker(QThread):
    finished = Signal(dict)
    failed = Signal(str)

    def __init__(self, summary_service, repo):
        super().__init__()
        self.summary_service = summary_service
        self.repo = repo

    def run(self):
        try:
            inspection = self.summary_service.inspect_repository(self.repo)
            tech_data = self.summary_service.generate_technical_data(self.repo)
            tech_data["all_paths"] = inspection.get("paths", [])
            tech_data["languages_map"] = inspection.get("languages_map", {})
            self.finished.emit(tech_data)
        except Exception as exc:
            self.failed.emit(str(exc))


def _render_ring_chart_base64(breakdown, dark_mode=True):
    """Renders a high-DPI (2x) glowing ring chart + legend into a base64 PNG for HTML/PDF."""
    scale = 2
    width, height = 560, 200
    img = QImage(width * scale, height * scale, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(Qt.GlobalColor.transparent)

    painter = QPainter(img)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.scale(scale, scale)

    bg_card = QColor("#161B22") if dark_mode else QColor("#F6F8FA")
    border_card = QColor("#30363D") if dark_mode else QColor("#D0D7DE")
    track_col = QColor("#21262D") if dark_mode else QColor("#EAEEF2")
    text_primary = QColor("#E6EDF3") if dark_mode else QColor("#1F2328")
    text_muted = QColor("#8B949E") if dark_mode else QColor("#656D76")

    card_rect = QRectF(1, 1, width - 2, height - 2)
    painter.setBrush(bg_card)
    painter.setPen(QPen(border_card, 1.2))
    painter.drawRoundedRect(card_rect, 10, 10)

    ring_size = 144.0
    outer_rect = QRectF(28.0, (height - ring_size) / 2.0, ring_size, ring_size)
    inner_size = ring_size * 0.70
    inner_rect = QRectF(
        outer_rect.center().x() - inner_size / 2.0,
        outer_rect.center().y() - inner_size / 2.0,
        inner_size,
        inner_size,
    )

    track_outer = QPainterPath()
    track_outer.addEllipse(outer_rect)
    track_inner = QPainterPath()
    track_inner.addEllipse(inner_rect)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(track_col)
    painter.drawPath(track_outer.subtracted(track_inner))

    items = breakdown or [{"language": "Unknown", "percent": 100.0}]
    total = sum(x.get("percent", 0) for x in items) or 100.0
    gap_deg = 2.2 if len(items) > 1 else 0.0
    start_deg = 90.0

    for idx, item in enumerate(items):
        pct = item.get("percent", 0)
        raw_span = (pct / total) * 360.0
        draw_span = max(0.8, raw_span - gap_deg)
        draw_start = start_deg - (gap_deg / 2.0)

        outer_p = QPainterPath()
        outer_p.moveTo(outer_rect.center())
        outer_p.arcTo(outer_rect, draw_start, -draw_span)
        outer_p.closeSubpath()

        hole_p = QPainterPath()
        hole_p.addEllipse(inner_rect)
        slice_path = outer_p.subtracted(hole_p)

        color = QColor(get_language_color(item.get("language", ""), idx))
        painter.setBrush(color)
        painter.setPen(QPen(color.lighter(125), 0.8))
        painter.drawPath(slice_path)

        start_deg -= raw_span

    primary = items[0]
    pct_font = QFont("Segoe UI", 14, QFont.Weight.Bold)
    painter.setFont(pct_font)
    painter.setPen(text_primary)
    painter.drawText(
        QRectF(inner_rect.left(), inner_rect.center().y() - 18, inner_rect.width(), 22),
        Qt.AlignmentFlag.AlignCenter,
        f"{primary.get('percent', 0):.1f}%",
    )

    lang_font = QFont("Segoe UI", 9)
    painter.setFont(lang_font)
    painter.setPen(text_muted)
    painter.drawText(
        QRectF(inner_rect.left() + 4, inner_rect.center().y() + 4, inner_rect.width() - 8, 16),
        Qt.AlignmentFlag.AlignCenter,
        primary.get("language", ""),
    )

    legend_x = 205.0
    legend_w = width - legend_x - 24.0
    visible_items = items[:6]
    row_h = 24.0
    start_y = max(22.0, (height - len(visible_items) * row_h) / 2.0)

    name_font = QFont("Segoe UI", 10, QFont.Weight.DemiBold)
    val_font = QFont("Segoe UI", 10)

    for idx, item in enumerate(visible_items):
        y = start_y + idx * row_h
        col = QColor(get_language_color(item.get("language", ""), idx))

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(col)
        painter.drawEllipse(QRectF(legend_x, y + 6, 9, 9))

        painter.setFont(name_font)
        painter.setPen(text_primary)
        painter.drawText(
            QRectF(legend_x + 18, y, legend_w - 80, row_h),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
            item.get("language", "Unknown"),
        )

        painter.setFont(val_font)
        painter.setPen(text_muted)
        painter.drawText(
            QRectF(legend_x + legend_w - 75, y, 75, row_h),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight,
            f"{item.get('percent', 0):.1f}%",
        )

    painter.end()

    buf = QBuffer()
    buf.open(QIODevice.OpenModeFlag.WriteOnly)
    img.save(buf, "PNG")
    return base64.b64encode(buf.data().data()).decode("ascii")


def _escape(text):
    return (
        str(text or "")
        .replace("&", "&")
        .replace("<", "<")
        .replace(">", ">")
    )


def _format_bytes(num_bytes):
    if num_bytes < 1024:
        return f"{num_bytes} B"
    if num_bytes < 1024 * 1024:
        return f"{num_bytes / 1024:.1f} KB"
    return f"{num_bytes / (1024 * 1024):.2f} MB"

def _build_ascii_tree_html(paths, repo_name, accent_color, fg_color, muted_color, max_lines=160):
    """Builds a clean, color-coded ASCII directory tree from flat repository file paths."""
    root = {}
    for raw_path in paths:
        parts = [p for p in raw_path.split("/") if p]
        node = root
        for part in parts:
            node = node.setdefault(part, {})

    lines = [f"<span style='color:{accent_color}; font-weight:700;'>{_escape(repo_name)}/</span>"]
    counter = [0]

    def walk(node, prefix=""):
        # Sort directories first, then files alphabetically
        entries = sorted(node.items(), key=lambda kv: (len(kv[1]) == 0, kv[0].lower()))
        for idx, (name, children) in enumerate(entries):
            if counter[0] >= max_lines:
                return
            is_last = idx == len(entries) - 1
            connector = "└── " if is_last else "├── "
            counter[0] += 1

            if children:
                lines.append(
                    f"<span style='color:{muted_color};'>{prefix}{connector}</span>"
                    f"<span style='color:{accent_color}; font-weight:700;'>{_escape(name)}/</span>"
                )
                extension = "    " if is_last else "│   "
                walk(children, prefix + extension)
            else:
                lines.append(
                    f"<span style='color:{muted_color};'>{prefix}{connector}</span>"
                    f"<span style='color:{fg_color};'>{_escape(name)}</span>"
                )

    walk(root)
    if counter[0] >= max_lines and len(paths) > max_lines:
        lines.append(f"<span style='color:{muted_color};'>└── ... ({len(paths) - max_lines} more files)</span>")

    return "\n".join(lines)

def build_technical_report_html(data, dark_mode=True):
    """Generates a detailed, print-ready HTML technical document for preview & PDF export."""
    chart_b64 = _render_ring_chart_base64(data.get("language_breakdown", []), dark_mode=dark_mode)

    bg = "#0D1117" if dark_mode else "#FFFFFF"
    card_bg = "#161B22" if dark_mode else "#F6F8FA"
    border = "#30363D" if dark_mode else "#D0D7DE"
    fg = "#E6EDF3" if dark_mode else "#1F2328"
    muted = "#8B949E" if dark_mode else "#57606A"
    accent = "#58A6FF" if dark_mode else "#0969DA"
    code_bg = "#1F242C" if dark_mode else "#EFF1F3"

    repo_name = _escape(data.get("name", "Repository"))
    full_name = _escape(data.get("full_name", repo_name))
    project_kind = _escape(data.get("project_kind", "Software Project"))
    visibility = _escape(data.get("visibility", "Public"))
    branch = _escape(data.get("default_branch", "main"))
    updated = _escape(data.get("last_updated", "Unknown"))
    total_files = data.get("total_files", 0)
    generated_on = datetime.now().strftime("%d %b %Y, %I:%M %p")

    all_paths = data.get("all_paths") or []
    test_files = [p for p in all_paths if "test" in p.lower()]
    doc_files = [p for p in all_paths if p.lower().endswith((".md", ".rst", ".txt"))]
    languages_map = data.get("languages_map") or {}

    highlights = data.get("highlights") or []
    highlights_html = ""
    if highlights:
        items = "".join(f"<li style='margin-bottom:6px;'>{_escape(h)}</li>" for h in highlights)
        highlights_html = f"""
        <div style="margin-top:12px;">
            <div style="font-size:11px; font-weight:700; color:{muted}; text-transform:uppercase; letter-spacing:0.5px; margin-bottom:6px;">
                Key Functional Capabilities
            </div>
            <ul style="margin:0; padding-left:18px; color:{fg}; font-size:13px; line-height:1.5;">
                {items}
            </ul>
        </div>
        """

    lang_rows = ""
    for item in data.get("language_breakdown") or []:
        lang = item.get("language", "Unknown")
        pct = item.get("percent", 0)
        byte_sz = _format_bytes(languages_map[lang]) if lang in languages_map else "—"
        lang_rows += f"""
        <tr>
            <td style="padding:7px 10px; border-bottom:1px solid {border}; font-weight:600; color:{fg};">{_escape(lang)}</td>
            <td style="padding:7px 10px; border-bottom:1px solid {border}; color:{muted}; text-align:right;">{byte_sz}</td>
            <td style="padding:7px 10px; border-bottom:1px solid {border}; color:{accent}; font-weight:600; text-align:right;">{pct:.1f}%</td>
        </tr>
        """

    entry_points = data.get("entry_points") or []
    ep_html = (
        "".join(
            f"<div style='font-family:Consolas,monospace; font-size:12px; color:{fg}; padding:3px 0;'>• {_escape(ep)}</div>"
            for ep in entry_points
        )
        if entry_points
        else f"<div style='font-size:12px; color:{muted};'>No standard entry point file detected.</div>"
    )

    deps = data.get("dependencies") or []
    manifest_name = data.get("manifest_name")
    manifest_badge = f" ({_escape(manifest_name)})" if manifest_name else ""
    deps_html = (
        "  •  ".join(
            f"<code style='background:{code_bg}; padding:2px 6px; border-radius:4px; font-size:11.5px;'>{_escape(d)}</code>"
            for d in deps
        )
        if deps
        else f"<span style='font-size:12px; color:{muted};'>No external package manifest detected.</span>"
    )

    module_rows = ""
    for mod in data.get("module_guide") or []:
        key_files = ", ".join(
            f"<code style='background:{code_bg}; padding:1px 5px; border-radius:3px; font-size:10.5px;'>{_escape(f)}</code>"
            for f in (mod.get("key_files") or [])
        ) or f"<span style='color:{muted};'>—</span>"

        module_rows += f"""
        <tr>
            <td style="padding:9px 10px; border-bottom:1px solid {border}; font-family:Consolas,monospace; font-size:12px; font-weight:700; color:{accent}; vertical-align:top; white-space:nowrap;">
                {_escape(mod.get('folder', ''))}
            </td>
            <td style="padding:9px 8px; border-bottom:1px solid {border}; font-size:11.5px; color:{muted}; text-align:center; vertical-align:top; white-space:nowrap;">
                {mod.get('file_count', 0)}
            </td>
            <td style="padding:9px 10px; border-bottom:1px solid {border}; font-size:12px; color:{fg}; line-height:1.45; vertical-align:top;">
                {_escape(mod.get('role', ''))}
            </td>
            <td style="padding:9px 10px; border-bottom:1px solid {border}; font-size:11px; color:{fg}; line-height:1.6; vertical-align:top;">
                {key_files}
            </td>
        </tr>
        """

    modules_html = f"""
    <table width="100%" cellspacing="0" cellpadding="0" style="background:{card_bg}; border:1px solid {border}; border-radius:8px; margin-top:8px;">
        <thead>
            <tr>
                <th width="22%" style="padding:8px 10px; border-bottom:1px solid {border}; text-align:left; font-size:11px; color:{muted}; text-transform:uppercase;">Module</th>
                <th width="8%" style="padding:8px 8px; border-bottom:1px solid {border}; text-align:center; font-size:11px; color:{muted}; text-transform:uppercase;">Files</th>
                <th width="36%" style="padding:8px 10px; border-bottom:1px solid {border}; text-align:left; font-size:11px; color:{muted}; text-transform:uppercase;">Responsibility</th>
                <th width="34%" style="padding:8px 10px; border-bottom:1px solid {border}; text-align:left; font-size:11px; color:{muted}; text-transform:uppercase;">Primary Source Files</th>
            </tr>
        </thead>
        <tbody>
            {module_rows}
        </tbody>
    </table>
    """

        # Visual ASCII Directory Tree
    file_list_html = ""
    if all_paths:
        tree_html = _build_ascii_tree_html(all_paths, repo_name, accent, fg, muted)
        file_list_html = f"""
        <h2 style="font-size:15px; color:{fg}; border-bottom:1px solid {border}; padding-bottom:6px; margin-top:24px;">
            5. Repository Project Tree ({len(all_paths)} Files)
        </h2>
        <div style="background:{card_bg}; border:1px solid {border}; border-radius:8px; padding:14px 16px;">
            <pre style="margin:0; font-family:Consolas, 'Courier New', monospace; font-size:11px; line-height:1.55; white-space:pre;">{tree_html}</pre>
        </div>
        """

    # Section 6: Actionable Onboarding & Engineering Takeaways
    primary_ep = entry_points[0] if entry_points else "the root directory"
    manifest_note = (
        f"Install dependencies via <code>{_escape(manifest_name)}</code> before running."
        if manifest_name
        else "Review project configuration files to set up the local runtime environment."
    )
    test_note = (
        f"Run the <b>{len(test_files)} existing test file(s)</b> under <code>tests/</code> to establish a baseline before modifying core modules."
        if test_files
        else "No automated test suite was detected; verify changes manually against the primary entry points."
    )
    top_modules = [m.get("folder", "") for m in (data.get("module_guide") or []) if m.get("folder") != "/ (Root)"][:3]
    module_flow = " → ".join(f"<code>{_escape(m)}</code>" for m in top_modules) if top_modules else "core project files"

    conclusion_html = f"""
    <h2 style="font-size:15px; color:{fg}; border-bottom:1px solid {border}; padding-bottom:6px; margin-top:24px;">
        6. Developer Onboarding & Quick-Start Notes
    </h2>
    <div style="background:{card_bg}; border:1px solid {border}; border-radius:8px; padding:14px 16px; font-size:12.5px; line-height:1.6; color:{fg};">
        <div style="margin-bottom:6px;">
            <b>1. Execution Starting Point:</b> Begin code exploration at <code>{_escape(primary_ep)}</code>, then trace data and control flow across {module_flow}.
        </div>
        <div style="margin-bottom:6px;">
            <b>2. Environment Setup:</b> {manifest_note}
        </div>
        <div>
            <b>3. Verification & Testing:</b> {test_note}
        </div>
    </div>
    <div style="margin-top:16px; padding-top:10px; border-top:1px solid {border}; font-size:11px; color:{muted}; text-align:center;">
        End of Technical Brief  •  {repo_name} ({branch})  •  Generated by Veya
    </div>
    """

    return f"""
    <html>
    <body style="background-color:{bg}; color:{fg}; font-family:'Segoe UI', Arial, sans-serif; margin:0; padding:24px;">
        <div style="background:{card_bg}; border:1px solid {border}; border-radius:10px; padding:18px 20px; margin-bottom:20px;">
            <div style="font-size:11px; font-weight:700; color:{accent}; text-transform:uppercase; letter-spacing:0.8px;">
                Technical Architecture & Onboarding Brief
            </div>
            <h1 style="margin:6px 0 4px 0; font-size:22px; color:{fg};">{repo_name}</h1>
            <div style="font-size:12px; color:{muted};">
                {full_name}  •  {project_kind}  •  Generated via Veya on {generated_on}
            </div>

            <table width="100%" cellspacing="0" cellpadding="0" style="margin-top:14px; border-top:1px solid {border}; padding-top:12px;">
                <tr>
                    <td width="20%">
                        <div style="font-size:11px; color:{muted};">Visibility</div>
                        <div style="font-size:13px; font-weight:700; color:{fg};">{visibility}</div>
                    </td>
                    <td width="20%">
                        <div style="font-size:11px; color:{muted};">Default Branch</div>
                        <div style="font-size:13px; font-weight:700; color:{fg};">{branch}</div>
                    </td>
                    <td width="20%">
                        <div style="font-size:11px; color:{muted};">Total Files</div>
                        <div style="font-size:13px; font-weight:700; color:{fg};">{total_files}</div>
                    </td>
                    <td width="20%">
                        <div style="font-size:11px; color:{muted};">Test Suites</div>
                        <div style="font-size:13px; font-weight:700; color:{fg};">{len(test_files)} files</div>
                    </td>
                    <td width="20%">
                        <div style="font-size:11px; color:{muted};">Last Updated</div>
                        <div style="font-size:13px; font-weight:700; color:{fg};">{updated}</div>
                    </td>
                </tr>
            </table>
        </div>

        <h2 style="font-size:15px; color:{fg}; border-bottom:1px solid {border}; padding-bottom:6px;">
            1. Architectural Overview & Scope
        </h2>
        <p style="font-size:13px; line-height:1.55; color:{fg}; margin-top:8px;">
            {_escape(data.get("overview", ""))}
        </p>
        <p style="font-size:12.5px; line-height:1.5; color:{muted};">
            This repository is structured as a <b>{project_kind.lower()}</b> comprising <b>{total_files} tracked files</b>,
            including <b>{len(test_files)} test file(s)</b> and <b>{len(doc_files)} documentation file(s)</b>.
        </p>
        {highlights_html}

        <h2 style="font-size:15px; color:{fg}; border-bottom:1px solid {border}; padding-bottom:6px; margin-top:22px;">
            2. Language Composition & Codebase Distribution
        </h2>
        <div style="margin:12px 0; text-align:center;">
            <img src="data:image/png;base64,{chart_b64}" width="520" />
        </div>
        <table width="100%" cellspacing="0" cellpadding="0" style="background:{card_bg}; border:1px solid {border}; border-radius:8px; font-size:12.5px;">
            <thead>
                <tr>
                    <th style="padding:8px 10px; border-bottom:1px solid {border}; text-align:left; color:{muted};">Language</th>
                    <th style="padding:8px 10px; border-bottom:1px solid {border}; text-align:right; color:{muted};">Code Volume</th>
                    <th style="padding:8px 10px; border-bottom:1px solid {border}; text-align:right; color:{muted};">Share</th>
                </tr>
            </thead>
            <tbody>
                {lang_rows}
            </tbody>
        </table>

        <h2 style="font-size:15px; color:{fg}; border-bottom:1px solid {border}; padding-bottom:6px; margin-top:22px;">
            3. Execution Entry Points & Dependency Stack
        </h2>
        <table width="100%" cellspacing="0" cellpadding="0" style="margin-top:8px;">
            <tr>
                <td width="48%" valign="top" style="background:{card_bg}; border:1px solid {border}; border-radius:8px; padding:12px;">
                    <div style="font-size:11px; font-weight:700; color:{muted}; text-transform:uppercase; margin-bottom:6px;">
                        Detected Entry Points
                    </div>
                    {ep_html}
                </td>
                <td width="4%"></td>
                <td width="48%" valign="top" style="background:{card_bg}; border:1px solid {border}; border-radius:8px; padding:12px;">
                    <div style="font-size:11px; font-weight:700; color:{muted}; text-transform:uppercase; margin-bottom:6px;">
                        Dependencies & Libraries{manifest_badge}
                    </div>
                    <div style="line-height:1.7;">{deps_html}</div>
                </td>
            </tr>
        </table>

        <h2 style="font-size:15px; color:{fg}; border-bottom:1px solid {border}; padding-bottom:6px; margin-top:22px;">
            4. Module & Directory Architecture
        </h2>
        {modules_html}

        {file_list_html}

        {conclusion_html}
    </body>
    </html>
    """


class TechnicalPdfModal(QDialog):

    def __init__(self, summary_service, repo, theme_name="Dark", parent=None):
        super().__init__(parent)
        self.summary_service = summary_service
        self.repo = repo
        self.theme_name = theme_name
        self._tech_data = None

        repo_name = repo.get("name", "Repository")
        self.setWindowTitle(f"{repo_name} — Technical Summary PDF")
        self.resize(820, 680)
        self.setStyleSheet("""
            QDialog {
                background-color: #0D1117;
                color: #E6EDF3;
            }
        """)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(14)

        top_bar = QHBoxLayout()
        title_box = QVBoxLayout()
        title_box.setSpacing(2)

        title_lbl = QLabel(f"{repo_name} — Technical Architecture PDF")
        title_lbl.setStyleSheet("font-size: 16px; font-weight: bold; color: #E6EDF3;")

        self.subtitle_lbl = QLabel("Generating detailed repository brief & language chart...")
        self.subtitle_lbl.setStyleSheet("font-size: 12px; color: #8B949E;")

        title_box.addWidget(title_lbl)
        title_box.addWidget(self.subtitle_lbl)
        top_bar.addLayout(title_box)
        top_bar.addStretch()

        self.download_btn = QPushButton("Download PDF")
        self.download_btn.setEnabled(False)
        self.download_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.download_btn.setStyleSheet("""
            QPushButton {
                background-color: #238636;
                color: #FFFFFF;
                border: 1px solid #2EA043;
                border-radius: 6px;
                padding: 8px 16px;
                font-size: 13px;
                font-weight: 600;
            }
            QPushButton:hover:enabled {
                background-color: #2EA043;
            }
            QPushButton:disabled {
                background-color: #21262D;
                color: #8B949E;
                border-color: #30363D;
            }
        """)
        self.download_btn.clicked.connect(self._download_pdf)
        top_bar.addWidget(self.download_btn)

        close_btn = QPushButton("Close")
        close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        close_btn.setStyleSheet("""
            QPushButton {
                background-color: #21262D;
                color: #E6EDF3;
                border: 1px solid #30363D;
                border-radius: 6px;
                padding: 8px 14px;
                font-size: 13px;
            }
            QPushButton:hover {
                background-color: #30363D;
            }
        """)
        close_btn.clicked.connect(self.close)
        top_bar.addWidget(close_btn)

        layout.addLayout(top_bar)

        self.preview_browser = QTextBrowser()
        self.preview_browser.setOpenExternalLinks(True)
        self.preview_browser.setStyleSheet("""
            QTextBrowser {
                background-color: #0D1117;
                border: 1px solid #30363D;
                border-radius: 8px;
                padding: 4px;
            }
        """)
        self.preview_browser.setHtml(
            "<div style='color:#8B949E; font-family:Segoe UI; padding:40px; text-align:center;'>"
            "Analyzing repository tree, dependencies, and language distribution..."
            "</div>"
        )
        layout.addWidget(self.preview_browser, 1)

        self._worker = _TechnicalPdfWorker(self.summary_service, self.repo)
        self._worker.finished.connect(self._on_data_ready)
        self._worker.failed.connect(self._on_data_failed)
        self._worker.start()

    def _on_data_ready(self, data):
        self._tech_data = data
        self.subtitle_lbl.setText(
            f"{data.get('project_kind', 'Project')}  •  {data.get('total_files', 0)} files analyzed"
        )
        dark_preview = self.theme_name.lower() != "light"
        preview_html = build_technical_report_html(data, dark_mode=dark_preview)
        self.preview_browser.setHtml(preview_html)
        self.download_btn.setEnabled(True)

    def _on_data_failed(self, err):
        self.subtitle_lbl.setText("Failed to generate technical summary")
        self.preview_browser.setHtml(
            f"<div style='color:#F85149; font-family:Segoe UI; padding:30px;'>Error: {_escape(err)}</div>"
        )

    def _download_pdf(self):
        if not self._tech_data:
            return

        repo_name = self.repo.get("name", "repository")
        default_filename = f"{repo_name}-technical-summary.pdf"
        file_path, _ = QFileDialog.getSaveFileName(
            self,
            "Save Technical Summary PDF",
            default_filename,
            "PDF Files (*.pdf)",
        )
        if not file_path:
            return

        try:
            print_html = build_technical_report_html(self._tech_data, dark_mode=False)

            writer = QPdfWriter(file_path)
            writer.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
            writer.setPageOrientation(QPageLayout.Orientation.Portrait)
            writer.setResolution(150)

            doc = QTextDocument()
            doc.setHtml(print_html)
            doc.print_(writer)

            QMessageBox.information(
                self,
                "PDF Downloaded",
                f"Technical summary PDF saved successfully to:\n{file_path}",
            )
        except Exception as exc:
            QMessageBox.warning(
                self,
                "Download Failed",
                f"Could not save PDF:\n{exc}",
            )