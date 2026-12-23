from __future__ import annotations

import sys
from pathlib import Path
from typing import Optional

from PySide6.QtCore import Qt, QRectF, QTimer, Signal, QSize, QUrl
from PySide6.QtGui import QAction, QColor, QIcon, QImage, QPainter, QPen, QPixmap, QKeySequence, QShortcut, QTransform, QDesktopServices
from PySide6.QtWidgets import (
    QApplication,
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListView,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSplitter,
    QStatusBar,
    QToolBar,
    QVBoxLayout,
    QWidget,
    QDialogButtonBox,
)

from image_insert import FILTER, InsertImageDialog
from pdf_engine import EditOperation, FindOccurrence, ParagraphRegion, PdfEngine, TextSpan


APP_NAME = "Quick PDF Edit by HTCONG"
APP_VERSION = "2.10"
DEFAULT_ZOOM = 1.70
MIN_ZOOM = 0.60
MAX_ZOOM = 4.00


def resource_path(relative: str) -> str:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return str(base / relative)



def source_code_url() -> str:
    path = Path(resource_path("SOURCE_CODE_URL.txt"))
    try:
        value = path.read_text(encoding="utf-8").strip()
    except Exception:
        return ""
    if not value or value.startswith("REPLACE_WITH_"):
        return ""
    return value


class AboutDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"About {APP_NAME}")
        self.setMinimumWidth(600)
        root = QVBoxLayout(self)
        root.setContentsMargins(22, 20, 22, 18)
        root.setSpacing(12)

        header = QHBoxLayout()
        icon_label = QLabel()
        icon = QPixmap(resource_path("assets/icon.png"))
        if not icon.isNull():
            icon_label.setPixmap(icon.scaled(88, 88, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
        header.addWidget(icon_label)

        info = QLabel(
            f"<div style='font-size:20px;font-weight:700'>{APP_NAME}</div>"
            f"<div style='margin-top:4px'>Version {APP_VERSION}</div>"
            "<div style='margin-top:8px'>Free and open-source software</div><div>Copyright © 2026 HTCONG</div>"
            "<div>Licensed under GNU AGPL v3.0 only</div>"
            "<div style='margin-top:8px'>No warranty is provided.</div>"
        )
        info.setTextFormat(Qt.TextFormat.RichText)
        header.addWidget(info, 1)
        root.addLayout(header)

        src = source_code_url()
        if src:
            src_label = QLabel(f"Source code: <a href='{src}'>{src}</a>")
            src_label.setOpenExternalLinks(True)
        else:
            src_label = QLabel("Source code URL is not configured in this build.")
            src_label.setStyleSheet("color:#b91c1c;font-weight:600;")
        src_label.setWordWrap(True)
        root.addWidget(src_label)

        note = QLabel(
            "Uses PyMuPDF / MuPDF, PySide6 / Qt, fontTools, Python and PyInstaller. "
            "Third-party components retain their respective licenses. "
            "This is an independent personal project developed by HTCONG and is not affiliated with, sponsored by, endorsed by, or developed on behalf of the author\'s employer or any other organization. It is not affiliated with Adobe."
        )
        note.setWordWrap(True)
        note.setStyleSheet("color:#475569;")
        root.addWidget(note)

        buttons = QHBoxLayout()
        btn_license = QPushButton("View AGPL License")
        btn_license.clicked.connect(lambda: self._open_local(resource_path("LICENSE.txt")))
        buttons.addWidget(btn_license)
        btn_notices = QPushButton("Third-Party Notices")
        btn_notices.clicked.connect(lambda: self._open_local(resource_path("legal/THIRD_PARTY_NOTICES.txt")))
        buttons.addWidget(btn_notices)
        if src:
            btn_source = QPushButton("Open Source Code")
            btn_source.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(src)))
            buttons.addWidget(btn_source)
        buttons.addStretch(1)
        root.addLayout(buttons)

        close_box = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        close_box.rejected.connect(self.reject)
        root.addWidget(close_box)

    @staticmethod
    def _open_local(filename: str):
        p = Path(filename)
        if p.exists():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(p)))
        else:
            QMessageBox.warning(None, "File not found", f"Could not locate:\n{p}")


class PdfPageView(QLabel):
    pdfClicked = Signal(float, float)
    paragraphRectChanged = Signal(float, float)  # right, bottom in PDF points

    def __init__(self):
        super().__init__()
        self.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        self.setMouseTracking(True)
        self.zoom = DEFAULT_ZOOM
        self.selection_rect: Optional[tuple[float, float, float, float]] = None
        self.selection_status = "normal"
        self.selection_resizable = False
        self.resize_limits: Optional[tuple[float, float, float, float]] = None
        self._resize_handle: Optional[str] = None
        self._handle_px = 9.0

    def _screen_rect(self) -> Optional[QRectF]:
        if not self.selection_rect:
            return None
        x0, y0, x1, y1 = self.selection_rect
        return QRectF(
            x0 * self.zoom,
            y0 * self.zoom,
            max(1.0, (x1 - x0) * self.zoom),
            max(1.0, (y1 - y0) * self.zoom),
        )

    def _hit_resize_handle(self, px: float, py: float) -> Optional[str]:
        if not self.selection_resizable:
            return None
        r = self._screen_rect()
        if r is None:
            return None
        t = self._handle_px + 3.0
        in_y = r.top() - t <= py <= r.bottom() + t
        in_x = r.left() - t <= px <= r.right() + t
        near_right = abs(px - r.right()) <= t and in_y
        near_bottom = abs(py - r.bottom()) <= t and in_x
        if near_right and near_bottom:
            return "corner"
        if near_right:
            return "right"
        if near_bottom:
            return "bottom"
        return None

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            p = event.position()
            handle = self._hit_resize_handle(p.x(), p.y())
            if handle:
                self._resize_handle = handle
                event.accept()
                return
            self.pdfClicked.emit(p.x() / self.zoom, p.y() / self.zoom)
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        p = event.position()
        if self._resize_handle and self.selection_rect:
            x0, y0, x1, y1 = self.selection_rect
            pdf_x = p.x() / self.zoom
            pdf_y = p.y() / self.zoom

            if self.resize_limits:
                min_right, max_right, min_bottom, max_bottom = self.resize_limits
            else:
                min_right, max_right = x0 + 20.0, 100000.0
                min_bottom, max_bottom = y0 + 8.0, 100000.0

            if self._resize_handle in ("right", "corner"):
                x1 = min(max(pdf_x, min_right), max_right)
            if self._resize_handle in ("bottom", "corner"):
                y1 = min(max(pdf_y, min_bottom), max_bottom)

            self.selection_rect = (x0, y0, x1, y1)
            self.paragraphRectChanged.emit(float(x1), float(y1))
            self.update()
            event.accept()
            return

        handle = self._hit_resize_handle(p.x(), p.y())
        if handle == "right":
            self.setCursor(Qt.CursorShape.SizeHorCursor)
        elif handle == "bottom":
            self.setCursor(Qt.CursorShape.SizeVerCursor)
        elif handle == "corner":
            self.setCursor(Qt.CursorShape.SizeFDiagCursor)
        else:
            self.unsetCursor()
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self._resize_handle:
            self._resize_handle = None
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def leaveEvent(self, event):
        if not self._resize_handle:
            self.unsetCursor()
        super().leaveEvent(event)

    def set_selection_rect(
        self,
        rect: Optional[tuple[float, float, float, float]],
        status: str = "normal",
        resizable: bool = False,
        resize_limits: Optional[tuple[float, float, float, float]] = None,
    ):
        self.selection_rect = rect
        self.selection_status = status
        self.selection_resizable = bool(resizable and rect is not None)
        self.resize_limits = resize_limits
        self._resize_handle = None
        if not self.selection_resizable:
            self.unsetCursor()
        self.update()

    def paintEvent(self, event):
        super().paintEvent(event)
        r = self._screen_rect()
        if r is None:
            return

        if self.selection_status == "safe":
            border = QColor(22, 163, 74, 230)
            fill = QColor(22, 163, 74, 18)
        elif self.selection_status == "tight":
            border = QColor(217, 119, 6, 235)
            fill = QColor(217, 119, 6, 20)
        elif self.selection_status == "overlap":
            border = QColor(220, 38, 38, 235)
            fill = QColor(220, 38, 38, 22)
        else:
            border = QColor(37, 99, 235, 220)
            fill = QColor(37, 99, 235, 20)

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.fillRect(r, fill)
        pen = QPen(border)
        pen.setWidth(2)
        painter.setPen(pen)
        painter.drawRect(r)

        if self.selection_resizable:
            hs = self._handle_px
            painter.setPen(QPen(QColor(255, 255, 255), 1))
            painter.setBrush(border)
            for cx, cy in (
                (r.right(), r.center().y()),
                (r.center().x(), r.bottom()),
                (r.right(), r.bottom()),
            ):
                painter.drawRect(QRectF(cx - hs / 2, cy - hs / 2, hs, hs))

        painter.end()


class PdfMergeDialog(QDialog):
    """Small, isolated utility for combining saved PDF files.

    It intentionally works on files from disk instead of the editor's in-memory
    document. This keeps the V2.4/V2.5 text-editing engine unchanged and avoids
    accidentally merging unsaved edits. Save edited PDFs first, then add them here.
    """

    def __init__(self, engine: PdfEngine, parent=None):
        super().__init__(parent)
        self.engine = engine
        self.setWindowTitle("Merge PDF Files")
        self.resize(780, 560)
        self.setMinimumSize(640, 440)

        root = QVBoxLayout(self)
        root.setContentsMargins(14, 14, 14, 14)
        root.setSpacing(10)

        title = QLabel("MERGE PDF FILES")
        title.setStyleSheet("font-size: 19px; font-weight: 700;")
        root.addWidget(title)

        note = QLabel(
            "Add two or more saved PDF files. Files are merged from top to bottom. "
            "Drag items to reorder them, or use Move Up / Move Down. Page size, orientation, "
            "vector content, selectable text, links, annotations and form widgets are preserved where supported."
        )
        note.setWordWrap(True)
        note.setStyleSheet("color: #475569;")
        root.addWidget(note)

        self.list_files = QListWidget()
        self.list_files.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.list_files.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.list_files.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.list_files.setAlternatingRowColors(True)
        root.addWidget(self.list_files, 1)

        row1 = QHBoxLayout()
        self.btn_add = QPushButton("Add PDF Files...")
        self.btn_add.clicked.connect(self.add_files)
        row1.addWidget(self.btn_add)

        self.btn_remove = QPushButton("Remove")
        self.btn_remove.clicked.connect(self.remove_selected)
        row1.addWidget(self.btn_remove)

        self.btn_up = QPushButton("Move Up")
        self.btn_up.clicked.connect(self.move_up)
        row1.addWidget(self.btn_up)

        self.btn_down = QPushButton("Move Down")
        self.btn_down.clicked.connect(self.move_down)
        row1.addWidget(self.btn_down)

        self.btn_clear = QPushButton("Clear")
        self.btn_clear.clicked.connect(self.clear_files)
        row1.addWidget(self.btn_clear)
        root.addLayout(row1)

        self.summary = QLabel("No PDF files added.")
        self.summary.setStyleSheet("color: #334155;")
        root.addWidget(self.summary)

        save_note = QLabel(
            "Tip: if a PDF is currently being edited, use Save As first and merge the saved copy."
        )
        save_note.setWordWrap(True)
        save_note.setStyleSheet("color: #64748b;")
        root.addWidget(save_note)

        row2 = QHBoxLayout()
        row2.addStretch(1)
        btn_cancel = QPushButton("Cancel")
        btn_cancel.clicked.connect(self.reject)
        row2.addWidget(btn_cancel)

        self.btn_merge = QPushButton("Merge & Save As...")
        self.btn_merge.setMinimumHeight(38)
        self.btn_merge.setStyleSheet("font-weight: 600;")
        self.btn_merge.clicked.connect(self.merge_and_save)
        row2.addWidget(self.btn_merge)
        root.addLayout(row2)

        self.list_files.model().rowsMoved.connect(lambda *args: self.update_summary())
        self.update_summary()

    def _item_path(self, item: QListWidgetItem) -> str:
        return str(item.data(Qt.ItemDataRole.UserRole) or "")

    def add_files(self):
        filenames, _ = QFileDialog.getOpenFileNames(
            self,
            "Add PDF Files",
            "",
            "PDF Files (*.pdf)",
        )
        if not filenames:
            return

        errors = []
        for filename in filenames:
            try:
                info = self.engine.inspect_merge_source(filename)
                item = QListWidgetItem(
                    f"{Path(filename).name}    ({info['page_count']} page{'s' if info['page_count'] != 1 else ''})"
                )
                item.setData(Qt.ItemDataRole.UserRole, str(Path(filename).resolve()))
                item.setToolTip(str(Path(filename).resolve()))
                self.list_files.addItem(item)
            except Exception as exc:
                errors.append(f"{Path(filename).name}: {exc}")

        self.update_summary()
        if errors:
            QMessageBox.warning(
                self,
                "Some PDF files could not be added",
                "\n".join(errors),
            )

    def remove_selected(self):
        row = self.list_files.currentRow()
        if row >= 0:
            self.list_files.takeItem(row)
        self.update_summary()

    def move_up(self):
        row = self.list_files.currentRow()
        if row > 0:
            item = self.list_files.takeItem(row)
            self.list_files.insertItem(row - 1, item)
            self.list_files.setCurrentRow(row - 1)
        self.update_summary()

    def move_down(self):
        row = self.list_files.currentRow()
        if 0 <= row < self.list_files.count() - 1:
            item = self.list_files.takeItem(row)
            self.list_files.insertItem(row + 1, item)
            self.list_files.setCurrentRow(row + 1)
        self.update_summary()

    def clear_files(self):
        self.list_files.clear()
        self.update_summary()

    def update_summary(self):
        count = self.list_files.count()
        total_pages = 0
        for i in range(count):
            item = self.list_files.item(i)
            pages = item.data(Qt.ItemDataRole.UserRole + 1)
            if isinstance(pages, int):
                total_pages += pages
            else:
                try:
                    info = self.engine.inspect_merge_source(self._item_path(item))
                    pages = int(info["page_count"])
                    item.setData(Qt.ItemDataRole.UserRole + 1, pages)
                    total_pages += pages
                except Exception:
                    pass
        if count == 0:
            self.summary.setText("No PDF files added.")
        else:
            self.summary.setText(f"{count} file(s) • {total_pages} total page(s)")
        self.btn_merge.setEnabled(count >= 2)
        self.btn_remove.setEnabled(count > 0)
        self.btn_clear.setEnabled(count > 0)
        self.btn_up.setEnabled(count > 1)
        self.btn_down.setEnabled(count > 1)

    def merge_and_save(self):
        if self.list_files.count() < 2:
            QMessageBox.information(self, "Merge PDFs", "Please add at least two PDF files.")
            return

        sources = [self._item_path(self.list_files.item(i)) for i in range(self.list_files.count())]
        first = Path(sources[0])
        default = str(first.parent / "Merged_PDF.pdf")
        filename, _ = QFileDialog.getSaveFileName(
            self,
            "Save Merged PDF As",
            default,
            "PDF Files (*.pdf)",
        )
        if not filename:
            return

        try:
            out, pages = self.engine.merge_files(sources, filename)
            QMessageBox.information(
                self,
                "Merge completed",
                f"Merged {len(sources)} PDF files ({pages} pages).\n\nSaved as:\n{out}",
            )
            self.accept()
        except Exception as exc:
            QMessageBox.critical(self, "Merge failed", str(exc))


class PdfExtractDialog(QDialog):
    """Extract arbitrary pages from one saved PDF into one new PDF.

    Examples accepted by the page selector:
      1-3
      1,3,7
      1-3,5,7-9
      7,3,1     (output order follows the typed order)

    The utility works on a saved PDF from disk and does not touch the editor's
    in-memory document. This keeps the text-editing engine isolated and stable.
    """

    def __init__(self, engine: PdfEngine, parent=None):
        super().__init__(parent)
        self.engine = engine
        self.source_path: Optional[Path] = None
        self.page_count = 0

        self.setWindowTitle("Extract / Split PDF Pages")
        self.resize(760, 470)
        self.setMinimumSize(660, 430)

        root = QVBoxLayout(self)
        root.setContentsMargins(14, 14, 14, 14)
        root.setSpacing(10)

        title = QLabel("EXTRACT / SPLIT PDF PAGES")
        title.setStyleSheet("font-size: 19px; font-weight: 700;")
        root.addWidget(title)

        note = QLabel(
            "Choose one saved PDF, then enter the pages you want to keep. "
            "The selected pages are copied into one new PDF in exactly the order entered. "
            "Examples: 1-3  |  1,3,7  |  1-3,5,7-9."
        )
        note.setWordWrap(True)
        note.setStyleSheet("color: #475569;")
        root.addWidget(note)

        file_row = QHBoxLayout()
        self.source_edit = QLineEdit()
        self.source_edit.setReadOnly(True)
        self.source_edit.setPlaceholderText("Choose a source PDF...")
        file_row.addWidget(self.source_edit, 1)
        self.btn_browse = QPushButton("Choose PDF...")
        self.btn_browse.clicked.connect(self.choose_source)
        file_row.addWidget(self.btn_browse)
        root.addLayout(file_row)

        self.source_info = QLabel("No source PDF selected.")
        self.source_info.setStyleSheet("color: #334155;")
        root.addWidget(self.source_info)

        selector_label = QLabel("Pages to extract:")
        selector_label.setStyleSheet("font-weight: 600;")
        root.addWidget(selector_label)

        self.pages_edit = QLineEdit()
        self.pages_edit.setPlaceholderText("Example: 1,3,7  or  1-3,5,7-9")
        self.pages_edit.setMinimumHeight(36)
        self.pages_edit.textChanged.connect(self.update_selection_summary)
        root.addWidget(self.pages_edit)

        examples = QLabel(
            "Syntax: use commas for separate pages and a hyphen for a range. "
            "You can combine both. Output order follows the order typed."
        )
        examples.setWordWrap(True)
        examples.setStyleSheet("color: #64748b;")
        root.addWidget(examples)

        self.selection_summary = QLabel("Select a PDF and enter page numbers.")
        self.selection_summary.setWordWrap(True)
        self.selection_summary.setStyleSheet("color: #334155;")
        root.addWidget(self.selection_summary)

        disk_note = QLabel(
            "Tip: this tool works on the saved PDF file on disk. If the PDF is currently being edited, use Save As first."
        )
        disk_note.setWordWrap(True)
        disk_note.setStyleSheet("color: #64748b;")
        root.addWidget(disk_note)

        root.addStretch(1)

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.reject)
        buttons.addWidget(cancel)

        self.btn_extract = QPushButton("Extract & Save As...")
        self.btn_extract.setMinimumHeight(38)
        self.btn_extract.setStyleSheet("font-weight: 600;")
        self.btn_extract.clicked.connect(self.extract_and_save)
        buttons.addWidget(self.btn_extract)
        root.addLayout(buttons)

        self.btn_extract.setEnabled(False)

        # Convenience only: prefill the currently opened disk PDF if available.
        if self.engine.path and Path(self.engine.path).exists():
            self.set_source(str(self.engine.path))

    def set_source(self, filename: str):
        try:
            info = self.engine.inspect_extract_source(filename)
            self.source_path = Path(info["path"])
            self.page_count = int(info["page_count"])
            self.source_edit.setText(str(self.source_path))
            self.source_edit.setToolTip(str(self.source_path))
            self.source_info.setText(
                f"{self.source_path.name}  •  {self.page_count} page{'s' if self.page_count != 1 else ''}"
            )
            self.update_selection_summary()
        except Exception as exc:
            self.source_path = None
            self.page_count = 0
            self.source_edit.clear()
            self.source_info.setText("No source PDF selected.")
            self.update_selection_summary()
            QMessageBox.critical(self, "Open source PDF failed", str(exc))

    def choose_source(self):
        start = ""
        if self.source_path:
            start = str(self.source_path.parent)
        filename, _ = QFileDialog.getOpenFileName(
            self,
            "Choose Source PDF",
            start,
            "PDF Files (*.pdf)",
        )
        if filename:
            self.set_source(filename)

    def update_selection_summary(self):
        text = self.pages_edit.text().strip()
        self.btn_extract.setEnabled(False)

        if not self.source_path or self.page_count < 1:
            self.selection_summary.setText("Select a source PDF first.")
            self.selection_summary.setStyleSheet("color: #334155;")
            return

        if not text:
            self.selection_summary.setText(
                f"Source has {self.page_count} pages. Enter the pages you want to extract."
            )
            self.selection_summary.setStyleSheet("color: #334155;")
            return

        try:
            pages = self.engine.parse_page_selection(text, self.page_count)
            if not pages:
                raise ValueError("No pages selected.")
            preview = ", ".join(str(p) for p in pages[:30])
            if len(pages) > 30:
                preview += ", ..."
            self.selection_summary.setText(
                f"Ready: {len(pages)} page{'s' if len(pages) != 1 else ''} → [{preview}]"
            )
            self.selection_summary.setStyleSheet("color: #15803d;")
            self.btn_extract.setEnabled(True)
        except Exception as exc:
            self.selection_summary.setText(f"Invalid page selection: {exc}")
            self.selection_summary.setStyleSheet("color: #b91c1c;")

    def extract_and_save(self):
        if not self.source_path:
            QMessageBox.information(self, "Extract Pages", "Please choose a source PDF first.")
            return

        try:
            pages = self.engine.parse_page_selection(self.pages_edit.text(), self.page_count)
        except Exception as exc:
            QMessageBox.warning(self, "Invalid page selection", str(exc))
            return

        default = str(self.source_path.parent / f"{self.source_path.stem}_extracted.pdf")
        filename, _ = QFileDialog.getSaveFileName(
            self,
            "Save Extracted PDF As",
            default,
            "PDF Files (*.pdf)",
        )
        if not filename:
            return

        try:
            out, count = self.engine.extract_pages(
                str(self.source_path),
                pages,
                filename,
            )
            page_text = ", ".join(str(p) for p in pages[:24])
            if len(pages) > 24:
                page_text += ", ..."
            QMessageBox.information(
                self,
                "Extract completed",
                f"Created a {count}-page PDF from source page(s): {page_text}\n\nSaved as:\n{out}",
            )
            self.accept()
        except Exception as exc:
            QMessageBox.critical(self, "Extract failed", str(exc))

class PdfPageOrganizerDialog(QDialog):
    """Thumbnail-based page organizer for saved PDF files.

    The organizer is deliberately isolated from the text editor. It operates on
    saved PDF files from disk and creates a new PDF using native page copying.
    Thumbnails are previews only and are never used in the output document.
    """

    def __init__(self, engine: PdfEngine, parent=None):
        super().__init__(parent)
        self.engine = engine
        self.setWindowTitle("Page Organizer")
        self.resize(1120, 780)
        self.setMinimumSize(860, 620)

        root = QVBoxLayout(self)
        root.setContentsMargins(14, 14, 14, 14)
        root.setSpacing(10)

        title = QLabel("PAGE ORGANIZER")
        title.setStyleSheet("font-size: 20px; font-weight: 700;")
        root.addWidget(title)

        note = QLabel(
            "Open a PDF to load all of its pages as thumbnails. Drag thumbnails to reorder them. "
            "You can delete, rotate, duplicate, or insert all pages from another PDF at any position. "
            "Save As creates one new PDF without rasterizing the original pages."
        )
        note.setWordWrap(True)
        note.setStyleSheet("color: #475569;")
        root.addWidget(note)

        self.pages = QListWidget()
        self.pages.setViewMode(QListView.ViewMode.IconMode)
        self.pages.setResizeMode(QListView.ResizeMode.Adjust)
        self.pages.setMovement(QListView.Movement.Snap)
        self.pages.setIconSize(QSize(150, 195))
        self.pages.setGridSize(QSize(190, 255))
        self.pages.setSpacing(8)
        self.pages.setWordWrap(True)
        self.pages.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.pages.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.pages.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.pages.setDragEnabled(True)
        self.pages.setAcceptDrops(True)
        self.pages.setDropIndicatorShown(True)
        self.pages.setAlternatingRowColors(False)
        root.addWidget(self.pages, 1)

        row1 = QHBoxLayout()
        self.btn_open = QPushButton("Open PDF...")
        self.btn_open.clicked.connect(self.open_primary_pdf)
        row1.addWidget(self.btn_open)

        self.btn_add = QPushButton("Add PDF...")
        self.btn_add.clicked.connect(self.add_pdf_files)
        row1.addWidget(self.btn_add)

        self.btn_delete = QPushButton("Delete")
        self.btn_delete.clicked.connect(self.delete_selected)
        row1.addWidget(self.btn_delete)

        self.btn_duplicate = QPushButton("Duplicate")
        self.btn_duplicate.clicked.connect(self.duplicate_selected)
        row1.addWidget(self.btn_duplicate)

        row1.addStretch(1)

        self.btn_rotate_left = QPushButton("Rotate Left")
        self.btn_rotate_left.clicked.connect(lambda: self.rotate_selected(-90))
        row1.addWidget(self.btn_rotate_left)

        self.btn_rotate_right = QPushButton("Rotate Right")
        self.btn_rotate_right.clicked.connect(lambda: self.rotate_selected(90))
        row1.addWidget(self.btn_rotate_right)
        root.addLayout(row1)

        row2 = QHBoxLayout()
        self.btn_select_all = QPushButton("Select All")
        self.btn_select_all.clicked.connect(self.pages.selectAll)
        row2.addWidget(self.btn_select_all)

        self.btn_clear = QPushButton("Clear")
        self.btn_clear.clicked.connect(self.clear_pages)
        row2.addWidget(self.btn_clear)

        row2.addStretch(1)
        self.summary = QLabel("No pages loaded.")
        self.summary.setStyleSheet("color: #334155;")
        row2.addWidget(self.summary)
        root.addLayout(row2)

        tip = QLabel(
            "Tip: Add PDF inserts the added pages immediately after the last selected thumbnail. "
            "If no page is selected, the added pages are appended at the end. "
            "Use Ctrl/Shift-click to select multiple pages."
        )
        tip.setWordWrap(True)
        tip.setStyleSheet("color: #64748b;")
        root.addWidget(tip)

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.reject)
        buttons.addWidget(cancel)

        self.btn_save = QPushButton("Save As PDF...")
        self.btn_save.setMinimumHeight(40)
        self.btn_save.setStyleSheet("font-weight: 600;")
        self.btn_save.clicked.connect(self.save_organized_pdf)
        buttons.addWidget(self.btn_save)
        root.addLayout(buttons)

        self.pages.itemSelectionChanged.connect(self.update_controls)
        self.pages.model().rowsMoved.connect(lambda *args: self.after_structure_change())
        self.update_controls()

    @staticmethod
    def _ref_from_item(item: QListWidgetItem) -> dict:
        ref = item.data(Qt.ItemDataRole.UserRole)
        return dict(ref) if isinstance(ref, dict) else {}

    @staticmethod
    def _thumb_from_item(item: QListWidgetItem) -> bytes:
        data = item.data(Qt.ItemDataRole.UserRole + 1)
        return bytes(data) if isinstance(data, (bytes, bytearray)) else b""

    def _make_item(self, ref: dict, png_bytes: bytes) -> QListWidgetItem:
        item = QListWidgetItem()
        item.setData(Qt.ItemDataRole.UserRole, dict(ref))
        item.setData(Qt.ItemDataRole.UserRole + 1, bytes(png_bytes))
        item.setTextAlignment(Qt.AlignmentFlag.AlignHCenter)
        self._refresh_item_visual(item)
        return item

    def _refresh_item_visual(self, item: QListWidgetItem):
        ref = self._ref_from_item(item)
        data = self._thumb_from_item(item)
        pix = QPixmap()
        if data:
            pix.loadFromData(data, "PNG")
        delta = int(ref.get("rotation_delta", 0)) % 360
        if not pix.isNull() and delta:
            transform = QTransform().rotate(float(delta))
            pix = pix.transformed(transform, Qt.TransformationMode.SmoothTransformation)
        if not pix.isNull():
            item.setIcon(QIcon(pix))

    def _selected_rows(self) -> list[int]:
        return sorted({self.pages.row(item) for item in self.pages.selectedItems() if self.pages.row(item) >= 0})

    def _load_pdf_items(self, filename: str) -> list[QListWidgetItem]:
        info = self.engine.inspect_organizer_source(filename)
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            thumbs = self.engine.render_organizer_thumbnails(info["path"])
        finally:
            QApplication.restoreOverrideCursor()

        items: list[QListWidgetItem] = []
        for t in thumbs:
            ref = {
                "source_path": info["path"],
                "source_name": info["name"],
                "page_index": int(t["page_index"]),
                "rotation_delta": 0,
            }
            items.append(self._make_item(ref, t["png"]))
        return items

    def open_primary_pdf(self):
        start = ""
        if self.pages.count() > 0:
            first = self._ref_from_item(self.pages.item(0))
            p = Path(str(first.get("source_path", "")))
            if p.exists():
                start = str(p.parent)
        elif self.engine.path and Path(self.engine.path).exists():
            start = str(Path(self.engine.path).parent)

        filename, _ = QFileDialog.getOpenFileName(self, "Open PDF in Page Organizer", start, "PDF Files (*.pdf)")
        if not filename:
            return

        if self.pages.count() > 0:
            reply = QMessageBox.question(
                self,
                "Replace current pages?",
                "Opening a new primary PDF will clear the current Page Organizer list. Continue?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if reply != QMessageBox.StandardButton.Yes:
                return

        try:
            items = self._load_pdf_items(filename)
            self.pages.clear()
            for item in items:
                self.pages.addItem(item)
            self.after_structure_change()
        except Exception as exc:
            QMessageBox.critical(self, "Open PDF failed", str(exc))

    def add_pdf_files(self):
        start = ""
        if self.pages.count() > 0:
            ref = self._ref_from_item(self.pages.item(0))
            p = Path(str(ref.get("source_path", "")))
            if p.exists():
                start = str(p.parent)
        filenames, _ = QFileDialog.getOpenFileNames(self, "Add PDF Pages", start, "PDF Files (*.pdf)")
        if not filenames:
            return

        rows = self._selected_rows()
        insert_at = (rows[-1] + 1) if rows else self.pages.count()
        errors: list[str] = []
        inserted: list[QListWidgetItem] = []

        for filename in filenames:
            try:
                items = self._load_pdf_items(filename)
                for item in items:
                    self.pages.insertItem(insert_at, item)
                    inserted.append(item)
                    insert_at += 1
            except Exception as exc:
                errors.append(f"{Path(filename).name}: {exc}")

        self.pages.clearSelection()
        for item in inserted:
            item.setSelected(True)
        self.after_structure_change()

        if errors:
            QMessageBox.warning(self, "Some PDF files could not be added", "\n".join(errors))

    def delete_selected(self):
        rows = self._selected_rows()
        if not rows:
            return
        for row in reversed(rows):
            self.pages.takeItem(row)
        self.after_structure_change()

    def duplicate_selected(self):
        rows = self._selected_rows()
        if not rows:
            return

        new_items: list[QListWidgetItem] = []
        # Descending insertion keeps every duplicate immediately after its source.
        for row in reversed(rows):
            source = self.pages.item(row)
            duplicate = self._make_item(self._ref_from_item(source), self._thumb_from_item(source))
            self.pages.insertItem(row + 1, duplicate)
            new_items.append(duplicate)

        self.pages.clearSelection()
        for item in new_items:
            item.setSelected(True)
        self.after_structure_change()

    def rotate_selected(self, delta: int):
        items = self.pages.selectedItems()
        if not items:
            return
        for item in items:
            ref = self._ref_from_item(item)
            ref["rotation_delta"] = (int(ref.get("rotation_delta", 0)) + int(delta)) % 360
            item.setData(Qt.ItemDataRole.UserRole, ref)
            self._refresh_item_visual(item)
        self.after_structure_change()

    def clear_pages(self):
        if self.pages.count() < 1:
            return
        reply = QMessageBox.question(
            self,
            "Clear Page Organizer?",
            "Remove all pages from Page Organizer?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply == QMessageBox.StandardButton.Yes:
            self.pages.clear()
            self.after_structure_change()

    def after_structure_change(self):
        self.update_labels()
        self.update_controls()

    def update_labels(self):
        for row in range(self.pages.count()):
            item = self.pages.item(row)
            ref = self._ref_from_item(item)
            src_name = str(ref.get("source_name") or Path(str(ref.get("source_path", ""))).name)
            source_page = int(ref.get("page_index", 0)) + 1
            delta = int(ref.get("rotation_delta", 0)) % 360
            rotation_line = f"\nRotate {delta}°" if delta else ""
            item.setText(f"{row + 1}\n{src_name}\np.{source_page}{rotation_line}")
            item.setToolTip(
                f"Output page {row + 1}\nSource: {ref.get('source_path', '')}\n"
                f"Source page: {source_page}\nRotation adjustment: {delta}°"
            )

    def update_controls(self):
        count = self.pages.count()
        selected = len(self.pages.selectedItems())
        sources = {
            str(self._ref_from_item(self.pages.item(i)).get("source_path", ""))
            for i in range(count)
        }
        sources.discard("")
        if count:
            self.summary.setText(
                f"{count} output page{'s' if count != 1 else ''} • "
                f"{len(sources)} source file{'s' if len(sources) != 1 else ''}"
            )
        else:
            self.summary.setText("No pages loaded.")

        self.btn_delete.setEnabled(selected > 0)
        self.btn_duplicate.setEnabled(selected > 0)
        self.btn_rotate_left.setEnabled(selected > 0)
        self.btn_rotate_right.setEnabled(selected > 0)
        self.btn_select_all.setEnabled(count > 0)
        self.btn_clear.setEnabled(count > 0)
        self.btn_save.setEnabled(count > 0)

    def save_organized_pdf(self):
        if self.pages.count() < 1:
            QMessageBox.information(self, "Page Organizer", "There are no pages to save.")
            return

        refs = [self._ref_from_item(self.pages.item(i)) for i in range(self.pages.count())]
        first = Path(str(refs[0].get("source_path", "")))
        if first.exists():
            default = str(first.parent / f"{first.stem}_organized.pdf")
        else:
            default = "organized.pdf"

        filename, _ = QFileDialog.getSaveFileName(
            self,
            "Save Organized PDF As",
            default,
            "PDF Files (*.pdf)",
        )
        if not filename:
            return

        try:
            out, pages = self.engine.organize_pages(refs, filename)
            QMessageBox.information(
                self,
                "Page Organizer completed",
                f"Created a {pages}-page PDF.\n\nSaved as:\n{out}",
            )
            self.accept()
        except Exception as exc:
            QMessageBox.critical(self, "Page Organizer failed", str(exc))


class PdfFindReplaceDialog(QDialog):
    """Exact-text Find & Replace that reuses the stable single-line edit engine."""

    def __init__(self, engine: PdfEngine, parent=None):
        super().__init__(parent)
        self.engine = engine
        self.host = parent
        self.occurrences: list[FindOccurrence] = []

        self.setWindowTitle("Find & Replace Text")
        self.resize(820, 620)
        self.setMinimumSize(680, 500)

        root = QVBoxLayout(self)
        root.setContentsMargins(14, 14, 14, 14)
        root.setSpacing(10)

        title = QLabel("FIND & REPLACE TEXT")
        title.setStyleSheet("font-size: 19px; font-weight: 700;")
        root.addWidget(title)

        note = QLabel(
            "Exact, case-sensitive search for single-line text. Select the occurrences you want to replace. "
            "Each replacement uses the same font, size, baseline and collision-checking engine as normal Edit Text."
        )
        note.setWordWrap(True)
        note.setStyleSheet("color: #475569;")
        root.addWidget(note)

        form = QFormLayout()
        self.find_text = QLineEdit()
        self.find_text.setPlaceholderText("Text to find")
        self.find_text.returnPressed.connect(self.find_all)
        form.addRow("Find:", self.find_text)

        self.replace_text = QLineEdit()
        self.replace_text.setPlaceholderText("Replacement text")
        form.addRow("Replace with:", self.replace_text)
        root.addLayout(form)

        row = QHBoxLayout()
        self.btn_find = QPushButton("Find All")
        self.btn_find.clicked.connect(self.find_all)
        row.addWidget(self.btn_find)
        self.btn_all = QPushButton("Select All")
        self.btn_all.clicked.connect(lambda: self.set_all_checked(True))
        row.addWidget(self.btn_all)
        self.btn_none = QPushButton("Select None")
        self.btn_none.clicked.connect(lambda: self.set_all_checked(False))
        row.addWidget(self.btn_none)
        row.addStretch(1)
        root.addLayout(row)

        self.list_results = QListWidget()
        self.list_results.setAlternatingRowColors(True)
        self.list_results.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.list_results.currentItemChanged.connect(self.on_result_selected)
        root.addWidget(self.list_results, 1)

        self.summary = QLabel("Open a PDF, enter exact text, then click Find All.")
        self.summary.setWordWrap(True)
        self.summary.setStyleSheet("color: #475569;")
        root.addWidget(self.summary)

        bottom = QHBoxLayout()
        self.btn_replace = QPushButton("Replace Selected")
        self.btn_replace.setMinimumHeight(40)
        self.btn_replace.clicked.connect(self.replace_selected)
        bottom.addWidget(self.btn_replace, 2)
        self.btn_close = QPushButton("Close")
        self.btn_close.clicked.connect(self.accept)
        bottom.addWidget(self.btn_close, 1)
        root.addLayout(bottom)

        self.update_controls()
        self.find_text.setFocus()

    def update_controls(self):
        has_results = bool(self.occurrences)
        self.btn_all.setEnabled(has_results)
        self.btn_none.setEnabled(has_results)
        self.btn_replace.setEnabled(has_results)

    def find_all(self):
        query = self.find_text.text()
        try:
            self.occurrences = self.engine.find_exact_text(query)
        except Exception as exc:
            QMessageBox.warning(self, "Find failed", str(exc))
            return

        self.list_results.clear()
        for index, occ in enumerate(self.occurrences):
            item = QListWidgetItem(f"Page {occ.page_index + 1}  —  {occ.context}")
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Unchecked)
            item.setData(Qt.ItemDataRole.UserRole, index)
            item.setToolTip(
                f"Page {occ.page_index + 1}\n"
                f"Font size: {occ.span.font_size:.3f} pt\n"
                f"Position: x={occ.span.bbox[0]:.1f}, y={occ.span.bbox[1]:.1f}"
            )
            self.list_results.addItem(item)

        count = len(self.occurrences)
        if count:
            self.summary.setText(
                f"Found {count} exact occurrence(s). Nothing is selected by default. "
                "Check only the items you want to replace, or use Select All."
            )
            self.list_results.setCurrentRow(0)
        else:
            self.summary.setText(
                "No exact single-line occurrence was found. Search is case-sensitive and intentionally skips mixed-format matches."
            )
            if self.host and hasattr(self.host, "clear_find_highlight"):
                self.host.clear_find_highlight()
        self.update_controls()

    def set_all_checked(self, checked: bool):
        state = Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked
        for row in range(self.list_results.count()):
            self.list_results.item(row).setCheckState(state)

    def checked_occurrences(self) -> list[FindOccurrence]:
        selected: list[FindOccurrence] = []
        for row in range(self.list_results.count()):
            item = self.list_results.item(row)
            if item.checkState() != Qt.CheckState.Checked:
                continue
            index = item.data(Qt.ItemDataRole.UserRole)
            if isinstance(index, int) and 0 <= index < len(self.occurrences):
                selected.append(self.occurrences[index])
        return selected

    def on_result_selected(self, current, previous=None):
        if current is None:
            return
        index = current.data(Qt.ItemDataRole.UserRole)
        if not isinstance(index, int) or not (0 <= index < len(self.occurrences)):
            return
        if self.host and hasattr(self.host, "highlight_find_occurrence"):
            self.host.highlight_find_occurrence(self.occurrences[index])

    def replace_selected(self):
        selected = self.checked_occurrences()
        if not selected:
            QMessageBox.information(self, "Select occurrences", "Check at least one occurrence to replace.")
            return

        replacement = self.replace_text.text()
        if "\n" in replacement or "\r" in replacement:
            QMessageBox.warning(
                self,
                "Single-line replacement only",
                "Find & Replace keeps the stable single-line edit engine. Line breaks are not allowed here."
            )
            return
        if replacement == self.find_text.text():
            QMessageBox.information(self, "No change", "Find text and replacement text are identical.")
            return

        # Several checked matches can belong to the same PDF formatting run.
        # Combine them into one EditOperation so the surrounding text is redrawn
        # naturally and shorter replacements do not leave artificial gaps.
        groups: dict[tuple, list[FindOccurrence]] = {}
        for occ in selected:
            es = occ.edit_span
            key = (
                es.page_index,
                round(es.bbox[0], 3), round(es.bbox[1], 3),
                round(es.bbox[2], 3), round(es.bbox[3], 3),
                es.text,
            )
            groups.setdefault(key, []).append(occ)

        operations: list[EditOperation] = []
        unsafe: list[str] = []
        for group in groups.values():
            edit_span = group[0].edit_span
            new_run_text = edit_span.text
            # Replace from right to left so stored character indexes remain valid.
            for occ in sorted(group, key=lambda x: x.match_start, reverse=True):
                new_run_text = (
                    new_run_text[:occ.match_start]
                    + replacement
                    + new_run_text[occ.match_end:]
                )

            op = self.engine.make_operation(edit_span, new_run_text, edit_span.font_size)
            layout = self.engine.analyze_find_replace_operation(op)
            if layout.status == "overlap":
                if layout.page_overflow > 0.01:
                    unsafe.append(
                        f"Page {edit_span.page_index + 1}: exceeds page edge by {layout.page_overflow:.1f} pt"
                    )
                else:
                    unsafe.append(
                        f"Page {edit_span.page_index + 1}: overlaps nearby text by {layout.collision_overlap:.1f} pt"
                    )
            operations.append(op)

        if unsafe:
            shown = "\n".join(f"• {x}" for x in unsafe[:8])
            if len(unsafe) > 8:
                shown += f"\n• …and {len(unsafe) - 8} more"
            QMessageBox.warning(
                self,
                "Unsafe replacement blocked",
                "No replacements were applied because one or more selected items would create a layout conflict:\n\n"
                + shown
                + "\n\nUse normal Edit Text for those occurrences so you can preview and adjust them individually."
            )
            return

        try:
            self.engine.commit_many(operations)
            first_page = selected[0].page_index
            if self.host and hasattr(self.host, "after_find_replace"):
                self.host.after_find_replace(first_page, len(selected))
            QMessageBox.information(
                self,
                "Replace completed",
                f"Replaced {len(selected)} occurrence(s) using {len(operations)} text edit operation(s). "
                "Undo / Redo remain available in the main window."
            )
            self.find_all()
        except Exception as exc:
            QMessageBox.critical(self, "Replace failed", str(exc))

    def closeEvent(self, event):
        if self.host and hasattr(self.host, "clear_find_highlight"):
            self.host.clear_find_highlight()
        super().closeEvent(event)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.engine = PdfEngine()
        self.current_page = 0
        self.zoom = DEFAULT_ZOOM
        self.selected_span: Optional[TextSpan] = None
        self.paragraph_region: Optional[ParagraphRegion] = None
        self.paragraph_box: Optional[tuple[float, float, float, float]] = None
        self.last_preview_op: Optional[EditOperation] = None
        self._loading_fields = False
        self._layout_safe = False

        self.setWindowTitle(f"{APP_NAME} — V{APP_VERSION}")
        icon = resource_path("assets/icon.ico")
        if Path(icon).exists():
            self.setWindowIcon(QIcon(icon))

        self.resize(1580, 940)
        self.setMinimumSize(1160, 720)
        self._build_ui()

        self.preview_timer = QTimer(self)
        self.preview_timer.setSingleShot(True)
        self.preview_timer.setInterval(180)
        self.preview_timer.timeout.connect(self.render_preview)

        QShortcut(QKeySequence("Ctrl+Return"), self, activated=self.apply_edit)
        QShortcut(QKeySequence("Ctrl+Enter"), self, activated=self.apply_edit)

        self._update_actions()

    # ---------- UI ----------
    def _build_ui(self):
        toolbar = QToolBar("Main")
        toolbar.setMovable(False)
        self.addToolBar(toolbar)

        self.act_open = QAction("Open PDF", self)
        self.act_open.setShortcut("Ctrl+O")
        self.act_open.triggered.connect(self.open_pdf)
        toolbar.addAction(self.act_open)

        self.act_save = QAction("Save As", self)
        self.act_save.setShortcut("Ctrl+Shift+S")
        self.act_save.triggered.connect(self.save_as)
        toolbar.addAction(self.act_save)

        self.act_image = QAction("Insert Image", self)
        self.act_image.setShortcut("Ctrl+I")
        self.act_image.setToolTip("Insert an image on the current page (Ctrl+I)")
        self.act_image.triggered.connect(self.insert_image)
        toolbar.addAction(self.act_image)

        self.act_find_replace = QAction("Find & Replace", self)
        self.act_find_replace.setShortcut("Ctrl+F")
        self.act_find_replace.triggered.connect(self.open_find_replace_dialog)
        toolbar.addAction(self.act_find_replace)

        self.act_merge = QAction("Merge PDFs", self)
        self.act_merge.setShortcut("Ctrl+M")
        self.act_merge.triggered.connect(self.open_merge_dialog)
        toolbar.addAction(self.act_merge)

        self.act_extract = QAction("Extract Pages", self)
        self.act_extract.setShortcut("Ctrl+Shift+E")
        self.act_extract.triggered.connect(self.open_extract_dialog)
        toolbar.addAction(self.act_extract)

        self.act_organize = QAction("Page Organizer", self)
        self.act_organize.setShortcut("Ctrl+Shift+O")
        self.act_organize.triggered.connect(self.open_page_organizer_dialog)
        toolbar.addAction(self.act_organize)

        toolbar.addSeparator()
        self.act_undo = QAction("Undo", self)
        self.act_undo.setShortcut("Ctrl+Z")
        self.act_undo.triggered.connect(self.undo)
        toolbar.addAction(self.act_undo)

        self.act_redo = QAction("Redo", self)
        self.act_redo.setShortcut("Ctrl+Y")
        self.act_redo.triggered.connect(self.redo)
        toolbar.addAction(self.act_redo)

        toolbar.addSeparator()
        self.act_prev = QAction("Previous", self)
        self.act_prev.setShortcut("PgUp")
        self.act_prev.triggered.connect(self.previous_page)
        toolbar.addAction(self.act_prev)

        self.act_next = QAction("Next", self)
        self.act_next.setShortcut("PgDown")
        self.act_next.triggered.connect(self.next_page)
        toolbar.addAction(self.act_next)

        toolbar.addSeparator()
        self.act_zoom_out = QAction("Zoom -", self)
        self.act_zoom_out.setShortcut("Ctrl+-")
        self.act_zoom_out.triggered.connect(self.zoom_out)
        toolbar.addAction(self.act_zoom_out)

        self.act_zoom_in = QAction("Zoom +", self)
        self.act_zoom_in.setShortcut("Ctrl+=")
        self.act_zoom_in.triggered.connect(self.zoom_in)
        toolbar.addAction(self.act_zoom_in)

        toolbar.addSeparator()
        self.act_about = QAction("About", self)
        self.act_about.triggered.connect(self.open_about_dialog)
        toolbar.addAction(self.act_about)

        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(8, 8, 8, 8)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setChildrenCollapsible(False)
        root.addWidget(splitter, 1)

        viewer = QWidget()
        viewer_layout = QVBoxLayout(viewer)
        viewer_layout.setContentsMargins(0, 0, 0, 0)

        top = QHBoxLayout()
        self.page_info = QLabel("No PDF")
        top.addWidget(self.page_info)
        top.addStretch(1)
        self.zoom_info = QLabel("")
        top.addWidget(self.zoom_info)
        viewer_layout.addLayout(top)

        self.page_view = PdfPageView()
        self.page_view.pdfClicked.connect(self.on_pdf_clicked)
        self.page_view.paragraphRectChanged.connect(self.on_paragraph_rect_changed)
        self.scroll = QScrollArea()
        self.scroll.setWidget(self.page_view)
        self.scroll.setWidgetResizable(False)
        self.scroll.setAlignment(Qt.AlignmentFlag.AlignCenter)
        viewer_layout.addWidget(self.scroll, 1)
        splitter.addWidget(viewer)

        panel = QWidget()
        panel.setMinimumWidth(510)
        panel_layout = QVBoxLayout(panel)
        panel_layout.setContentsMargins(14, 0, 4, 0)
        panel_layout.setSpacing(10)

        title = QLabel("EDIT TEXT")
        title.setStyleSheet("font-size: 20px; font-weight: 700;")
        panel_layout.addWidget(title)

        subtitle = QLabel(
            "Click text to edit it, or choose Insert Image (Ctrl+I) to place a picture on this page."
        )
        subtitle.setWordWrap(True)
        subtitle.setStyleSheet("color: #4b5563;")
        panel_layout.addWidget(subtitle)

        form = QFormLayout()
        form.setVerticalSpacing(9)

        self.edit_mode = QComboBox()
        self.edit_mode.addItems(["Single Line", "Paragraph / Multiline"])
        self.edit_mode.currentIndexChanged.connect(self.on_edit_mode_changed)
        form.addRow("Edit mode:", self.edit_mode)

        self.original_text = QPlainTextEdit()
        self.original_text.setReadOnly(True)
        self.original_text.setPlaceholderText("Click text in the PDF")
        self.original_text.setMinimumHeight(150)
        form.addRow("Original text:", self.original_text)

        self.new_text = QPlainTextEdit()
        self.new_text.setPlaceholderText("Type replacement text here")
        self.new_text.setMinimumHeight(220)
        self.new_text.textChanged.connect(self.schedule_preview)
        form.addRow("New text:", self.new_text)

        self.font_family = QLineEdit()
        self.font_family.setReadOnly(True)
        form.addRow("Font:", self.font_family)

        self.font_source = QLineEdit()
        self.font_source.setReadOnly(True)
        form.addRow("Font source:", self.font_source)

        self.font_size = QDoubleSpinBox()
        self.font_size.setRange(3.0, 96.0)
        self.font_size.setDecimals(3)
        self.font_size.setSingleStep(0.25)
        self.font_size.valueChanged.connect(self.schedule_preview)
        self.font_size.setSuffix(" pt")
        form.addRow("Font size:", self.font_size)

        self.line_spacing = QDoubleSpinBox()
        self.line_spacing.setRange(2.0, 120.0)
        self.line_spacing.setDecimals(2)
        self.line_spacing.setSingleStep(0.50)
        self.line_spacing.setSuffix(" pt")
        self.line_spacing.setEnabled(False)
        self.line_spacing.valueChanged.connect(self.schedule_preview)
        form.addRow("Line spacing:", self.line_spacing)

        self.alignment = QComboBox()
        self.alignment.addItem("Preserve original position", "preserve")
        self.alignment.addItem("Left", "left")
        self.alignment.addItem("Center", "center")
        self.alignment.addItem("Right", "right")
        self.alignment.currentIndexChanged.connect(self.schedule_preview)
        self.alignment.setEnabled(False)
        form.addRow("Alignment:", self.alignment)

        panel_layout.addLayout(form)

        self.mode_note = QLabel(
            "Single Line preserves the original baseline exactly. Paragraph mode now also preserves the original horizontal position by default."
        )
        self.mode_note.setWordWrap(True)
        self.mode_note.setStyleSheet("color: #166534;")
        panel_layout.addWidget(self.mode_note)

        self.live_preview = QCheckBox("Live preview on PDF")
        self.live_preview.setChecked(True)
        self.live_preview.toggled.connect(self.schedule_preview)
        panel_layout.addWidget(self.live_preview)

        self.layout_status = QLabel("Select text to see layout information.")
        self.layout_status.setWordWrap(True)
        self.layout_status.setMinimumHeight(58)
        self.layout_status.setStyleSheet("color: #475569;")
        panel_layout.addWidget(self.layout_status)

        buttons = QHBoxLayout()
        self.btn_apply = QPushButton("Apply")
        self.btn_apply.setMinimumHeight(44)
        self.btn_apply.clicked.connect(self.apply_edit)
        buttons.addWidget(self.btn_apply, 2)

        self.btn_reset_size = QPushButton("Reset size")
        self.btn_reset_size.clicked.connect(self.reset_font_size)
        buttons.addWidget(self.btn_reset_size, 1)
        panel_layout.addLayout(buttons)

        paragraph_buttons = QHBoxLayout()
        self.btn_reset_spacing = QPushButton("Reset spacing")
        self.btn_reset_spacing.clicked.connect(self.reset_line_spacing)
        paragraph_buttons.addWidget(self.btn_reset_spacing)
        self.btn_reset_box = QPushButton("Reset paragraph box")
        self.btn_reset_box.clicked.connect(self.reset_paragraph_box)
        paragraph_buttons.addWidget(self.btn_reset_box)
        panel_layout.addLayout(paragraph_buttons)

        self.btn_clear = QPushButton("Clear Selection")
        self.btn_clear.clicked.connect(self.clear_selection)
        panel_layout.addWidget(self.btn_clear)

        hint = QLabel(
            "Paragraph mode: drag the right handle to change wrapping width, drag the bottom handle "
            "to change available height, or drag the bottom-right handle for both. Adjust line spacing in points. "
            "Green = safe, orange = tight, red = conflict. Ctrl+Enter = Apply."
        )
        hint.setWordWrap(True)
        hint.setStyleSheet("color: #64748b;")
        panel_layout.addWidget(hint)
        panel_layout.addStretch(1)

        splitter.addWidget(panel)
        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 2)
        splitter.setSizes([1030, 550])

        self.setStatusBar(QStatusBar())
        self.statusBar().showMessage(f"Ready — V{APP_VERSION}")

    def _update_actions(self):
        opened = self.engine.is_open
        self.act_save.setEnabled(opened)
        self.act_image.setEnabled(opened)
        self.act_find_replace.setEnabled(opened)
        self.act_prev.setEnabled(opened and self.current_page > 0)
        self.act_next.setEnabled(opened and self.current_page < max(0, self.engine.page_count - 1))
        self.act_zoom_out.setEnabled(opened)
        self.act_zoom_in.setEnabled(opened)
        self.act_undo.setEnabled(bool(self.engine.operations))
        self.act_redo.setEnabled(bool(self.engine.redo_stack))
        selected = opened and self.selected_span is not None
        self.btn_apply.setEnabled(selected and self._layout_safe)
        self.btn_clear.setEnabled(selected)
        self.btn_reset_size.setEnabled(selected)
        paragraph_selected = selected and self.edit_mode.currentIndex() == 1 and self.paragraph_region is not None
        self.line_spacing.setEnabled(paragraph_selected)
        self.alignment.setEnabled(paragraph_selected)
        self.btn_reset_spacing.setEnabled(paragraph_selected)
        self.btn_reset_box.setEnabled(paragraph_selected)
        self.edit_mode.setEnabled(selected)

    def open_about_dialog(self):
        AboutDialog(self).exec()

    def open_find_replace_dialog(self):
        if not self.engine.is_open:
            return
        dialog = PdfFindReplaceDialog(self.engine, self)
        dialog.exec()
        self.clear_find_highlight()
        self._update_actions()

    def highlight_find_occurrence(self, occurrence: FindOccurrence):
        if not self.engine.is_open:
            return
        self.preview_timer.stop()
        self.clear_selection(silent=True)
        self.current_page = occurrence.page_index
        pix = self.engine.render_page(self.current_page, self.zoom)
        self.set_rendered_pixmap(pix)
        self.page_view.set_selection_rect(occurrence.span.bbox, "normal", resizable=False)
        self.statusBar().showMessage(
            f'Find result — Page {occurrence.page_index + 1}: "{occurrence.span.text}"', 3500
        )

        # Scroll the highlighted occurrence into view when practical.
        x0, y0, x1, y1 = occurrence.span.bbox
        hbar = self.scroll.horizontalScrollBar()
        vbar = self.scroll.verticalScrollBar()
        hbar.setValue(max(0, int(((x0 + x1) / 2) * self.zoom - self.scroll.viewport().width() / 2)))
        vbar.setValue(max(0, int(((y0 + y1) / 2) * self.zoom - self.scroll.viewport().height() / 2)))

    def clear_find_highlight(self):
        if not self.engine.is_open:
            return
        self.page_view.set_selection_rect(None)
        self.render_committed()

    def after_find_replace(self, page_index: int, count: int):
        self.preview_timer.stop()
        self.clear_selection(silent=True)
        self.current_page = max(0, min(page_index, self.engine.page_count - 1))
        self.render_committed()
        self.statusBar().showMessage(f"Find & Replace applied to {count} occurrence(s).", 5000)
        self._update_actions()

    def open_merge_dialog(self):
        dialog = PdfMergeDialog(self.engine, self)
        dialog.exec()

    def open_extract_dialog(self):
        dialog = PdfExtractDialog(self.engine, self)
        dialog.exec()

    def open_page_organizer_dialog(self):
        dialog = PdfPageOrganizerDialog(self.engine, self)
        dialog.exec()

    # ---------- Files ----------
    def open_pdf(self):
        filename, _ = QFileDialog.getOpenFileName(self, "Open PDF", "", "PDF Files (*.pdf)")
        if not filename:
            return
        try:
            self.engine.open(filename)
            self.current_page = 0
            self.clear_selection(silent=True)
            self.render_committed()
            self.statusBar().showMessage(f"Opened: {Path(filename).name}", 5000)
        except Exception as exc:
            QMessageBox.critical(self, "Open PDF failed", str(exc))
        self._update_actions()

    def insert_image(self):
        if not self.engine.is_open:
            return
        if self.selected_span and self.new_text.toPlainText() != self.original_text.toPlainText():
            QMessageBox.information(self, "Pending text edit",
                                    "Apply your text edit or clear the selection before inserting an image.")
            return
        filename, _ = QFileDialog.getOpenFileName(self, "Insert Image", "", FILTER)
        if not filename:
            return
        try:
            doc = self.engine.doc
            if doc.get_sigflags() > 0 and QMessageBox.warning(
                    self, "Signature fields detected",
                    "Editing a signed PDF may invalidate its signatures. "
                    "An image is not a digital signature. Continue with a copy?",
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
                return
            dialog = InsertImageDialog(self.engine, self.current_page, filename, self)
            try:
                if dialog.exec() != QDialog.DialogCode.Accepted:
                    return
                operation = dialog.operation()
                self.engine.commit_image(operation)
            finally:
                dialog.deleteLater()
            self.clear_selection(silent=True)
            self.render_committed()
            x0, y0, x1, y1 = operation.bbox
            self.scroll.ensureVisible(round((x0+x1)*self.zoom/2), round((y0+y1)*self.zoom/2),
                                      round((x1-x0)*self.zoom/2)+20, round((y1-y0)*self.zoom/2)+20)
            self.statusBar().showMessage("Image inserted. Ctrl+Z to undo, Save As to keep a copy.", 7000)
        except Exception as exc:
            QMessageBox.critical(self, "Insert Image failed", str(exc))

    def save_as(self):
        if not self.engine.is_open:
            return
        default = "edited.pdf"
        if self.engine.path:
            default = f"{self.engine.path.stem}_edited.pdf"
        filename, _ = QFileDialog.getSaveFileName(self, "Save PDF As", default, "PDF Files (*.pdf)")
        if not filename:
            return
        try:
            out = self.engine.save(filename)
            self.statusBar().showMessage(f"Saved: {out}", 6000)
            QMessageBox.information(self, "Saved", f"PDF saved successfully:\n{out}")
        except Exception as exc:
            QMessageBox.critical(self, "Save failed", str(exc))

    # ---------- Render ----------
    def pixmap_from_pix(self, pix) -> QPixmap:
        img = QImage(pix.samples, pix.width, pix.height, pix.stride, QImage.Format.Format_RGB888).copy()
        return QPixmap.fromImage(img)

    def set_rendered_pixmap(self, pix):
        self.page_view.zoom = self.zoom
        pm = self.pixmap_from_pix(pix)
        self.page_view.setPixmap(pm)
        self.page_view.resize(pm.width(), pm.height())
        self.page_info.setText(f"Page {self.current_page + 1} / {self.engine.page_count}")
        self.zoom_info.setText(f"Zoom {int(self.zoom * 100)}%")
        self._update_actions()

    def render_committed(self):
        if not self.engine.is_open:
            return
        pix = self.engine.render_page(self.current_page, self.zoom)
        self.set_rendered_pixmap(pix)
        self.update_layout_status()

    def schedule_preview(self):
        if self._loading_fields:
            return
        self.update_layout_status()
        if not self.live_preview.isChecked():
            self.render_committed()
            return
        self.preview_timer.start()

    def render_preview(self):
        if not self.engine.is_open:
            return
        if not self.selected_span or self.selected_span.page_index != self.current_page:
            self.render_committed()
            return
        op = self.current_preview_operation()
        if op is None:
            self.render_committed()
            return
        self.last_preview_op = op
        try:
            pix = self.engine.render_page(self.current_page, self.zoom, preview_op=op)
            self.set_rendered_pixmap(pix)
            self.update_layout_status()
            self.statusBar().showMessage("Live preview", 1200)
        except Exception as exc:
            self.render_committed()
            self.layout_status.setText(f"Preview error: {exc}")
            self.layout_status.setStyleSheet("color: #b91c1c;")

    # ---------- Selection / mode ----------
    def on_pdf_clicked(self, x: float, y: float):
        if not self.engine.is_open:
            return
        span = self.engine.find_span_at_point(self.current_page, x, y)
        if span is None:
            self.clear_selection(silent=True)
            self.render_committed()
            self.statusBar().showMessage("No editable text found at this position.", 3000)
            return

        self.selected_span = span
        self.paragraph_region = None
        self._loading_fields = True
        self.edit_mode.setCurrentIndex(0)
        self._populate_single_fields()
        self._loading_fields = False
        self.update_layout_status()
        self._update_actions()
        self.new_text.setFocus()
        self.schedule_preview()
        self.statusBar().showMessage(
            f'Selected "{span.text[:80]}" | size {span.font_size:.3f}', 4500
        )

    def _populate_single_fields(self):
        if not self.selected_span:
            return
        span = self.selected_span
        self.original_text.setPlainText(span.text)
        self.new_text.setPlainText(span.text)
        family = span.font.family or span.font_name or "Unknown"
        style = span.font.style or "Regular"
        self.font_family.setText(f"{family} - {style}")
        self.font_source.setText(span.font.source_label)
        self.font_size.setValue(span.font_size)
        self.mode_note.setText(
            "Single Line preserves the original baseline and font size exactly. "
            "Line breaks are blocked in this mode to prevent overlapping text."
        )
        self.paragraph_box = None
        self.alignment.setCurrentIndex(0)
        self.line_spacing.setValue(max(2.0, span.font_size * 1.36))
        self.page_view.set_selection_rect(span.bbox, "normal", resizable=False)

    def _populate_paragraph_fields(self):
        if not self.selected_span:
            return
        self.paragraph_region = self.engine.find_paragraph_region(self.selected_span)
        region = self.paragraph_region
        self.original_text.setPlainText(region.original_text)
        # Keep the PDF's original line breaks in the editor. This makes switching
        # to Paragraph mode visually lossless until the user actually changes text.
        self.new_text.setPlainText(region.original_text)
        family = region.font.family or region.font_name or "Unknown"
        style = region.font.style or "Regular"
        self.font_family.setText(f"{family} - {style}")
        self.font_source.setText(region.font.source_label)
        self.font_size.setValue(region.font_size)
        self.line_spacing.setValue(region.line_spacing)
        initial_bottom = min(region.available_bottom, max(region.bbox[3], region.origin[1] + (region.original_line_count - 1) * region.line_spacing + region.bottom_padding))
        self.paragraph_box = (region.box_left or region.origin[0], region.bbox[1], region.right_limit, initial_bottom)
        self.alignment.setCurrentIndex(0)
        detected_alignment = region.alignment_hint.capitalize() if region.alignment_hint else "Left"
        note = (
            f"Paragraph detected: {region.original_line_count} line(s). Detected source alignment: {detected_alignment}. "
            "Preserve original position keeps original line starts when possible and preserves the detected alignment after reflow. "
            "Drag the blue handles to resize the paragraph box; adjust line spacing or alignment only when needed."
        )
        if region.mixed_formatting:
            note += " Mixed formatting detected; reflow uses the selected text style for the paragraph."
        self.mode_note.setText(note)
        self._show_paragraph_box("normal")

    def on_edit_mode_changed(self, index: int):
        if self._loading_fields or not self.selected_span:
            return
        self.preview_timer.stop()
        self._loading_fields = True
        if index == 1:
            self._populate_paragraph_fields()
        else:
            self.paragraph_region = None
            self._populate_single_fields()
        self._loading_fields = False
        self.update_layout_status()
        self.schedule_preview()
        self.new_text.setFocus()

    def current_preview_operation(self) -> Optional[EditOperation]:
        if not self.selected_span:
            return None
        if self.edit_mode.currentIndex() == 1:
            if self.paragraph_region is None:
                self.paragraph_region = self.engine.find_paragraph_region(self.selected_span)
            box = self.paragraph_box or (
                self.paragraph_region.box_left or self.paragraph_region.origin[0], self.paragraph_region.bbox[1],
                self.paragraph_region.right_limit, self.paragraph_region.available_bottom
            )
            return self.engine.make_paragraph_operation(
                self.paragraph_region,
                self.new_text.toPlainText(),
                self.font_size.value(),
                right_limit=box[2],
                box_bottom=box[3],
                line_spacing=self.line_spacing.value(),
                box_left=box[0],
                alignment=self.alignment.currentData() or "preserve",
            )
        return self.engine.make_operation(
            self.selected_span,
            self.new_text.toPlainText(),
            self.font_size.value(),
        )

    def update_layout_status(self):
        self._layout_safe = False
        if not self.selected_span:
            self.layout_status.setText("Select text to see layout information.")
            self.layout_status.setStyleSheet("color: #475569;")
            self.page_view.set_selection_rect(None)
            self._update_actions()
            return

        if self.edit_mode.currentIndex() == 0:
            text = self.new_text.toPlainText()
            if "\n" in text or "\r" in text:
                self.layout_status.setText(
                    "Line break detected. Switch to 'Paragraph / Multiline' mode to prevent text from overlapping the line below."
                )
                self.layout_status.setStyleSheet("color: #b91c1c; font-weight: 600;")
                self.page_view.set_selection_rect(self.selected_span.bbox, "overlap", resizable=False)
                self._layout_safe = False
                self._update_actions()
                return

            op = self.current_preview_operation()
            if op is None:
                self._update_actions()
                return
            layout = self.engine.analyze_single_line_operation(op)
            pct = (layout.new_width / layout.original_width * 100.0) if layout.original_width else 100.0
            if layout.status == "overlap":
                color = "#b91c1c"
                status = "overlap"
                if layout.page_overflow > 0.01:
                    msg = (
                        f"Single line exceeds the page boundary by {layout.page_overflow:.1f} pt. "
                        f"Width {layout.new_width:.1f} pt vs original {layout.original_width:.1f} pt ({pct:.0f}%)."
                    )
                else:
                    msg = (
                        f"Single line would overlap nearby text by {layout.collision_overlap:.1f} pt. "
                        f"Width {layout.new_width:.1f} pt vs original {layout.original_width:.1f} pt ({pct:.0f}%)."
                    )
                self._layout_safe = False
            elif layout.status == "tight" or pct > 120:
                color = "#92400e"
                status = "tight"
                msg = (
                    f"Single line fits, but clearance is tight ({max(0.0, layout.right_clearance):.1f} pt). "
                    f"Width {layout.new_width:.1f} pt vs original {layout.original_width:.1f} pt ({pct:.0f}%). Check preview."
                )
                self._layout_safe = True
            else:
                color = "#166534"
                status = "safe"
                msg = (
                    f"Single line fits safely. Width {layout.new_width:.1f} pt vs original "
                    f"{layout.original_width:.1f} pt ({pct:.0f}%). Right clearance: {layout.right_clearance:.1f} pt."
                )
                self._layout_safe = True
            self.layout_status.setText(msg)
            self.layout_status.setStyleSheet(f"color: {color};")
            self.page_view.set_selection_rect(self.selected_span.bbox, status, resizable=False)
        else:
            op = self.current_preview_operation()
            if op is None:
                self._update_actions()
                return
            layout = self.engine.analyze_paragraph_operation(op)
            if layout.status == "safe":
                color = "#166534"
                status = "safe"
                msg = (
                    f"Paragraph fits safely. Lines: {layout.original_line_count} → {layout.required_line_count}. "
                    f"Line spacing: {layout.line_spacing:.2f} pt. Alignment: {self.alignment.currentText()} "
                    f"(source: {op.preserve_alignment.capitalize() if (op.alignment or 'preserve') == 'preserve' else 'manual'}). "
                    f"Unused height in box: {layout.remaining_space:.1f} pt."
                )
                self._layout_safe = True
            elif layout.status == "tight":
                color = "#92400e"
                status = "tight"
                msg = (
                    f"Paragraph fits, but space is tight. Lines: {layout.original_line_count} → {layout.required_line_count}. "
                    f"Line spacing: {layout.line_spacing:.2f} pt. Alignment: {self.alignment.currentText()} "
                    f"(source: {op.preserve_alignment.capitalize() if (op.alignment or 'preserve') == 'preserve' else 'manual'}). "
                    f"Unused height: {max(0.0, layout.remaining_space):.1f} pt."
                )
                self._layout_safe = True
            else:
                color = "#b91c1c"
                status = "overlap"
                if layout.box_shortage > 0.01 and layout.collision_overlap <= 0.01:
                    msg = (
                        f"Paragraph box is too short by {layout.box_shortage:.1f} pt. "
                        "Drag the bottom handle downward, reduce line spacing, shorten the text, or reduce font size."
                    )
                else:
                    msg = (
                        f"No safe vertical space remains. The text would overlap lower content by "
                        f"{layout.collision_overlap:.1f} pt. Shorten the text, reduce line spacing, or reduce font size."
                    )
                self._layout_safe = False

            if op.mixed_formatting:
                msg += " Mixed formatting: preview uses the selected font/style."

            self.layout_status.setText(msg)
            self.layout_status.setStyleSheet(f"color: {color};")
            self._show_paragraph_box(status)

        self._update_actions()

    def _show_paragraph_box(self, status: str = "normal"):
        if not self.paragraph_region or not self.paragraph_box:
            return
        region = self.paragraph_region
        box = self.paragraph_box
        page_right = self.engine.page_bounds(region.page_index)[2]
        min_right = max((region.box_left or region.origin[0]) + 30.0, region.bbox[2])
        max_right = max(min_right, page_right - 8.0)
        min_bottom = max(region.bbox[3], region.bbox[1] + 8.0)
        max_bottom = max(min_bottom, region.available_bottom)
        self.page_view.set_selection_rect(
            box,
            status,
            resizable=True,
            resize_limits=(min_right, max_right, min_bottom, max_bottom),
        )

    def on_paragraph_rect_changed(self, right: float, bottom: float):
        if self.edit_mode.currentIndex() != 1 or not self.paragraph_region:
            return
        region = self.paragraph_region
        if self.paragraph_box is None:
            self.paragraph_box = (region.box_left or region.origin[0], region.bbox[1], region.right_limit, region.bbox[3])
        x0, y0, _, _ = self.paragraph_box
        page_right = self.engine.page_bounds(region.page_index)[2]
        right = min(max(right, max(region.origin[0] + 30.0, x0 + 30.0)), page_right - 8.0)
        bottom = min(max(bottom, max(region.bbox[3], y0 + 8.0)), region.available_bottom)
        self.paragraph_box = (x0, y0, right, bottom)
        self.update_layout_status()
        if self.live_preview.isChecked():
            self.preview_timer.start()

    def reset_line_spacing(self):
        if self.paragraph_region:
            self.line_spacing.setValue(self.paragraph_region.line_spacing)
            self.schedule_preview()

    def reset_paragraph_box(self):
        if not self.paragraph_region:
            return
        region = self.paragraph_region
        initial_bottom = min(
            region.available_bottom,
            max(region.bbox[3], region.origin[1] + (region.original_line_count - 1) * region.line_spacing + region.bottom_padding),
        )
        self.paragraph_box = (region.box_left or region.origin[0], region.bbox[1], region.right_limit, initial_bottom)
        self.update_layout_status()
        self.schedule_preview()

    # ---------- Apply / reset / clear ----------
    def apply_edit(self):
        op = self.current_preview_operation()
        if op is None:
            return
        self.update_layout_status()
        if not self._layout_safe:
            QMessageBox.warning(
                self,
                "Layout conflict",
                "The current edit would create an unsafe overlap.\n\n"
                "Use Paragraph / Multiline mode, shorten the text, remove a line, or reduce the font size until the preview is green/orange.",
            )
            return

        source_font_size = (
            self.paragraph_region.font_size
            if self.edit_mode.currentIndex() == 1 and self.paragraph_region
            else self.selected_span.font_size
        )
        source_text = (
            self.paragraph_region.original_text
            if self.edit_mode.currentIndex() == 1 and self.paragraph_region
            else self.selected_span.text
        )
        no_content_change = op.new_text == source_text and abs(op.font_size - source_font_size) < 0.0005
        if self.edit_mode.currentIndex() == 1 and self.paragraph_region:
            no_layout_change = (
                abs(op.right_limit - self.paragraph_region.right_limit) < 0.05
                and abs(op.line_spacing - self.paragraph_region.line_spacing) < 0.05
                and abs(op.box_left - (self.paragraph_region.box_left or self.paragraph_region.origin[0])) < 0.05
                and (op.alignment or "preserve") == "preserve"
            )
            if no_content_change and no_layout_change:
                self.statusBar().showMessage("No change to apply.", 2500)
                return
        elif no_content_change:
            self.statusBar().showMessage("No change to apply.", 2500)
            return

        try:
            page = op.page_index
            self.engine.commit(op)
            self.current_page = page
            self.clear_selection(silent=True)
            self.render_committed()
            self.statusBar().showMessage("Edit applied.", 3500)
        except Exception as exc:
            QMessageBox.critical(self, "Edit failed", str(exc))
        self._update_actions()

    def reset_font_size(self):
        if not self.selected_span:
            return
        if self.edit_mode.currentIndex() == 1 and self.paragraph_region:
            self.font_size.setValue(self.paragraph_region.font_size)
        else:
            self.font_size.setValue(self.selected_span.font_size)
        self.schedule_preview()

    def clear_selection(self, silent: bool = False):
        self.selected_span = None
        self.paragraph_region = None
        self.paragraph_box = None
        self.last_preview_op = None
        self.preview_timer.stop() if hasattr(self, "preview_timer") else None
        self._layout_safe = False
        self._loading_fields = True
        self.edit_mode.setCurrentIndex(0)
        self.original_text.clear()
        self.new_text.clear()
        self.font_family.clear()
        self.font_source.clear()
        self.font_size.setValue(11.0)
        self.line_spacing.setValue(12.0)
        self.alignment.setCurrentIndex(0)
        self._loading_fields = False
        self.page_view.set_selection_rect(None)
        self.layout_status.setText("Select text to see layout information.")
        self.layout_status.setStyleSheet("color: #475569;")
        self._update_actions()
        if not silent and self.engine.is_open:
            self.render_committed()

    # ---------- Undo / redo / navigation ----------
    def undo(self):
        if self.engine.undo():
            self.clear_selection(silent=True)
            self.current_page = min(self.current_page, self.engine.page_count - 1)
            self.render_committed()
            self.statusBar().showMessage("Undo complete.", 2500)
        self._update_actions()

    def redo(self):
        if self.engine.redo():
            self.clear_selection(silent=True)
            self.current_page = min(self.current_page, self.engine.page_count - 1)
            self.render_committed()
            self.statusBar().showMessage("Redo complete.", 2500)
        self._update_actions()

    def previous_page(self):
        if self.engine.is_open and self.current_page > 0:
            self.current_page -= 1
            self.clear_selection(silent=True)
            self.render_committed()

    def next_page(self):
        if self.engine.is_open and self.current_page < self.engine.page_count - 1:
            self.current_page += 1
            self.clear_selection(silent=True)
            self.render_committed()

    def zoom_in(self):
        if self.engine.is_open:
            self.zoom = min(MAX_ZOOM, self.zoom + 0.20)
            if self.live_preview.isChecked() and self.selected_span:
                self.render_preview()
            else:
                self.render_committed()

    def zoom_out(self):
        if self.engine.is_open:
            self.zoom = max(MIN_ZOOM, self.zoom - 0.20)
            if self.live_preview.isChecked() and self.selected_span:
                self.render_preview()
            else:
                self.render_committed()

    def closeEvent(self, event):
        self.engine.close()
        event.accept()


def main():
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    icon = resource_path("assets/icon.ico")
    if Path(icon).exists():
        app.setWindowIcon(QIcon(icon))

    window = MainWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
