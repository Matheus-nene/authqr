from __future__ import annotations

import io
import sys
import time
from pathlib import Path

from PIL import Image
from PySide6.QtCore import QByteArray, QBuffer, QIODevice, QPointF, QRect, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QIcon, QImage, QKeyEvent, QMouseEvent, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QProgressBar,
    QVBoxLayout,
    QWidget,
)

from authqr.core import AuthQRError, decode_qr_image, generate_totp, parse_totp_uri


class ScreenSelector(QWidget):
    selection_made = Signal(QImage)
    cancelled = Signal()

    def __init__(self, screen, screenshot: QPixmap) -> None:
        super().__init__()
        self.screen = screen
        self.screenshot = screenshot.toImage()
        self.start_point: QPointF | None = None
        self.end_point: QPointF | None = None
        self.setWindowTitle("Selecione o QR code")
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.setGeometry(screen.geometry())

    def _selection_rect(self):
        if self.start_point is None or self.end_point is None:
            return None
        return QRect(self.start_point.toPoint(), self.end_point.toPoint()).normalized()

    def _source_rect(self, rect: QRect) -> QRect:
        sx = self.screenshot.width() / max(1, self.width())
        sy = self.screenshot.height() / max(1, self.height())
        left = round(rect.left() * sx)
        top = round(rect.top() * sy)
        right = round((rect.right() + 1) * sx)
        bottom = round((rect.bottom() + 1) * sy)
        return QRect(left, top, max(1, right - left), max(1, bottom - top)).intersected(
            self.screenshot.rect()
        )

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor(0, 0, 0, 132))
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        rect = self._selection_rect()
        if rect and rect.width() > 0 and rect.height() > 0:
            crop = self.screenshot.copy(self._source_rect(rect))
            crop.setDevicePixelRatio(1.0)
            painter.drawImage(rect, crop)
            painter.setPen(QPen(QColor("#b63322"), 2))
            painter.drawRect(rect)
            painter.fillRect(QRect(rect.left(), rect.bottom() + 7, 210, 27), QColor(86, 21, 15, 230))
            painter.setPen(QColor("white"))
            painter.drawText(rect.left() + 9, rect.bottom() + 26, f"{rect.width()} × {rect.height()} px")
        painter.setPen(QColor("white"))
        painter.setFont(QFont("Sans Serif", 13, QFont.Weight.DemiBold))
        painter.drawText(QRect(0, 30, self.width(), 32), Qt.AlignmentFlag.AlignCenter,
                         "Arraste para selecionar a região do QR code  ·  Esc para cancelar")

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.start_point = event.position()
            self.end_point = self.start_point
            self.update()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self.start_point is not None:
            self.end_point = event.position()
            self.update()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if event.button() != Qt.MouseButton.LeftButton or self.start_point is None:
            return
        self.end_point = event.position()
        rect = self._selection_rect()
        if rect is None or rect.width() < 12 or rect.height() < 12:
            self.hide()
            self.cancelled.emit()
            self.close()
            return
        selected = self.screenshot.copy(self._source_rect(rect))
        selected.setDevicePixelRatio(1.0)
        self.selection_made.emit(selected)
        self.close()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() == Qt.Key.Key_Escape:
            self.hide()
            self.cancelled.emit()
            self.close()
            return
        super().keyPressEvent(event)



def _create_app_icon() -> QIcon:
    """Draw the AuthQR mark at a resolution suitable for window and dock icons."""
    size = 128
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor("#671a12"))
    painter.drawRoundedRect(2, 2, 124, 124, 28, 28)

    def finder(x: int, y: int, box: int = 30) -> None:
        painter.setBrush(QColor("#ffffff"))
        painter.drawRoundedRect(x, y, box, box, 5, 5)
        painter.setBrush(QColor("#671a12"))
        painter.drawRoundedRect(x + 6, y + 6, box - 12, box - 12, 3, 3)
        painter.setBrush(QColor("#ffffff"))
        painter.drawRoundedRect(x + 11, y + 11, box - 22, box - 22, 2, 2)

    finder(20, 20)
    finder(78, 20)
    finder(20, 78)
    painter.setBrush(QColor("#b63322"))
    painter.drawRoundedRect(78, 78, 12, 12, 2, 2)
    painter.drawRoundedRect(96, 78, 12, 12, 2, 2)
    painter.drawRoundedRect(78, 96, 12, 12, 2, 2)
    painter.drawRoundedRect(96, 96, 12, 12, 2, 2)
    painter.setBrush(QColor("#ffffff"))
    painter.drawRoundedRect(96, 96, 6, 6, 1, 1)
    painter.end()
    return QIcon(pixmap)


class AuthQRWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.secret: bytes | None = None
        self.algorithm = "SHA1"
        self.period = 30
        self.digits = 6
        self.copy_feedback_until = 0.0
        self.selectors: list[ScreenSelector] = []
        self.setWindowTitle("AuthQR")
        self.setWindowIcon(_create_app_icon())
        self.setMinimumSize(410, 475)
        self.resize(470, 510)
        self._build_ui()

        self.timer = QTimer(self)
        self.timer.timeout.connect(self._refresh_code)
        self.timer.start(250)

    def _build_ui(self) -> None:
        self.setStyleSheet("""
            QMainWindow, QWidget#surface { background: #f5f4f3; }
            QLabel#title { color: #11100f; font-size: 25px; font-weight: 750; }
            QLabel#subtitle { color: #6e6865; font-size: 13px; }
            QLabel#eyebrow { color: #8a3025; font-size: 10px; font-weight: 700;
                             letter-spacing: 1px; }
            QFrame#card { background: #ffffff; border: 1px solid #e5dfdc;
                          border-radius: 18px; }
            QLabel#code { color: #201816; font-size: 40px; font-weight: 700;
                          letter-spacing: 5px; }
            QLabel#status { color: #77716e; font-size: 12px; }
            QPushButton#primary { background: #671a12; color: #ffffff; border: 0;
                                  border-radius: 10px; padding: 13px 16px;
                                  font-size: 14px; font-weight: 650; }
            QPushButton#primary:hover { background: #81251a; }
            QPushButton#primary:pressed { background: #4e120d; }
            QPushButton#primary:disabled { background: #c9c1be; color: #f7f5f4; }
            QPushButton#secondary { background: transparent; color: #671a12;
                                    border: 1px solid #d8cfcb; border-radius: 10px;
                                    padding: 10px 16px; font-size: 13px; font-weight: 600; }
            QPushButton#secondary:hover { background: #f0e9e6; border-color: #b9a8a2; }
            QProgressBar { border: 0; border-radius: 4px; background: #e2dfde; height: 8px; }
            QProgressBar::chunk { border-radius: 4px; background: #671a12; }
        """)
        container = QWidget()
        container.setObjectName("surface")
        layout = QVBoxLayout(container)
        layout.setContentsMargins(28, 24, 28, 22)
        layout.setSpacing(14)

        header = QHBoxLayout()
        header.setSpacing(14)
        mark = QLabel()
        mark.setPixmap(self.windowIcon().pixmap(50, 50))
        mark.setFixedSize(50, 50)
        brand_text = QVBoxLayout()
        brand_text.setSpacing(2)
        title = QLabel("AuthQR")
        title.setObjectName("title")
        subtitle = QLabel("Seu código de acesso, com privacidade.")
        subtitle.setObjectName("subtitle")
        brand_text.addWidget(title)
        brand_text.addWidget(subtitle)
        header.addWidget(mark, alignment=Qt.AlignmentFlag.AlignVCenter)
        header.addLayout(brand_text, 1)
        layout.addLayout(header)
        layout.addSpacing(4)

        self.select_button = QPushButton("Selecionar QR code na tela")
        self.select_button.setObjectName("primary")
        self.select_button.setMinimumHeight(48)
        self.select_button.clicked.connect(self._start_screen_selection)
        layout.addWidget(self.select_button)

        image_button = QPushButton("Abrir imagem…")
        image_button.setObjectName("secondary")
        image_button.clicked.connect(self._open_image)
        layout.addWidget(image_button)

        card = QFrame()
        card.setObjectName("card")
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(20, 18, 20, 18)
        card_layout.setSpacing(12)
        eyebrow = QLabel("CÓDIGO DE AUTENTICAÇÃO")
        eyebrow.setObjectName("eyebrow")
        eyebrow.setAlignment(Qt.AlignmentFlag.AlignCenter)
        card_layout.addWidget(eyebrow)

        self.code_label = QLabel("— — — — — —")
        self.code_label.setObjectName("code")
        self.code_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.code_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        card_layout.addWidget(self.code_label)

        self.status_label = QLabel("Selecione um QR code para começar.")
        self.status_label.setObjectName("status")
        self.status_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        card_layout.addWidget(self.status_label)
        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        self.progress.setRange(0, self.period)
        self.progress.setValue(0)
        card_layout.addWidget(self.progress)
        layout.addWidget(card)

        self.copy_button = QPushButton("Copiar código")
        self.copy_button.setObjectName("primary")
        self.copy_button.setMinimumHeight(46)
        self.copy_button.setEnabled(False)
        self.copy_button.clicked.connect(self._copy_code)
        layout.addWidget(self.copy_button)

        privacy = QLabel("O QR code e o segredo permanecem neste computador.")
        privacy.setObjectName("subtitle")
        privacy.setAlignment(Qt.AlignmentFlag.AlignCenter)
        privacy.setWordWrap(True)
        layout.addStretch(1)
        layout.addWidget(privacy)
        self.setCentralWidget(container)

    def _start_screen_selection(self) -> None:
        self.hide()
        QApplication.processEvents()
        captures: list[tuple[object, QPixmap]] = []
        errors = 0
        for screen in QApplication.screens():
            try:
                screenshot = screen.grabWindow(0)
                if screenshot.isNull() or screenshot.width() < 10 or screenshot.height() < 10:
                    errors += 1
                    continue
                captures.append((screen, screenshot))
            except Exception:
                errors += 1
        if not captures:
            self.show()
            QMessageBox.warning(
                self,
                "Captura da tela indisponível",
                "O sistema não permitiu capturar a tela. No macOS, autorize Gravação de Tela "
                "em Privacidade e Segurança e reabra o AuthQR. Em sessões Linux Wayland, "
                "o compositor pode bloquear capturas feitas por aplicativos; use ‘Abrir imagem’ "
                "ou uma sessão X11 compatível.",
            )
            return

        self.selectors = []
        for screen, screenshot in captures:
            selector = ScreenSelector(screen, screenshot)
            selector.selection_made.connect(self._read_selection)
            selector.cancelled.connect(self._selection_cancelled)
            self.selectors.append(selector)
        for selector in self.selectors:
            selector.show()
            selector.raise_()
            selector.activateWindow()
        if errors:
            self.status_label.setText("Algumas telas não puderam ser capturadas.")

    def _selection_cancelled(self) -> None:
        for selector in self.selectors:
            selector.hide()
        self.show()
        self.raise_()
        self.activateWindow()

    def _read_selection(self, selected: QImage) -> None:
        for selector in self.selectors:
            selector.close()
        self.show()
        self.raise_()
        try:
            encoded = QByteArray()
            buffer = QBuffer(encoded)
            buffer.open(QIODevice.OpenModeFlag.WriteOnly)
            selected.save(buffer, "PNG")
            buffer.close()
            with Image.open(io.BytesIO(bytes(encoded))) as source:
                image = source.convert("RGB")
            self._consume_image(image)
        except AuthQRError as exc:
            QMessageBox.warning(self, "QR code não reconhecido", str(exc))

    def _open_image(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Abrir imagem com QR code",
            str(Path.home()),
            "Imagens (*.png *.jpg *.jpeg *.bmp *.webp)",
        )
        if not path:
            return
        try:
            with Image.open(path) as source:
                image = source.copy()
            self._consume_image(image)
        except (OSError, AuthQRError) as exc:
            QMessageBox.warning(self, "Não foi possível ler a imagem", str(exc))

    def _consume_image(self, image: Image.Image) -> None:
        codes = decode_qr_image(image)
        if not codes:
            raise AuthQRError(
                "Nenhum QR code foi encontrado nessa região. Se a captura apareceu preta, "
                "confira a permissão de Gravação de Tela do sistema."
            )
        if len(codes) > 1:
            raise AuthQRError("Encontrei mais de um QR code. Selecione uma região menor.")
        self.secret, self.algorithm, self.period, self.digits = parse_totp_uri(codes[0])
        self.progress.setRange(0, self.period)
        self.copy_button.setEnabled(True)
        self._refresh_code()

    def _refresh_code(self) -> None:
        if self.secret is None:
            return
        code, remaining = generate_totp(
            self.secret, self.algorithm, self.period, self.digits
        )
        midpoint = len(code) // 2
        self.code_label.setText(f"{code[:midpoint]} {code[midpoint:]}")
        if time.monotonic() >= self.copy_feedback_until:
            self.status_label.setText(f"O código muda em {remaining} s")
        self.progress.setValue(remaining)

    def _copy_code(self) -> None:
        if self.secret is None:
            return
        code, _ = generate_totp(self.secret, self.algorithm, self.period, self.digits)
        QApplication.clipboard().setText(code)
        self.copy_feedback_until = time.monotonic() + 1.8
        self.status_label.setText("Código copiado para a área de transferência.")


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("AuthQR")
    window = AuthQRWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
