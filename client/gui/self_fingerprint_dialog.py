from __future__ import annotations

import json
from io import BytesIO

import qrcode
import qrcode.image.svg
from PySide6.QtCore import QByteArray, Qt  # pyright: ignore[reportMissingImports]
from PySide6.QtSvgWidgets import QSvgWidget  # pyright: ignore[reportMissingImports]
from PySide6.QtWidgets import (  # pyright: ignore[reportMissingImports]
    QDialog,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)


class SelfFingerprintDialog(QDialog):
    def __init__(
        self,
        username: str,
        device_id: str,
        fingerprint: str,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Your fingerprint")
        self.setModal(True)
        self.setFixedSize(480, 620)
        self.setWindowFlag(Qt.WindowType.WindowMaximizeButtonHint, False)
        self._setup_ui(username, device_id, fingerprint)

    def _setup_ui(self, username: str, device_id: str, fingerprint: str) -> None:
        title_label = QLabel("Your fingerprint")
        title_font = title_label.font()
        title_font.setPointSize(16)
        title_font.setBold(True)
        title_label.setFont(title_font)
        title_label.setAlignment(Qt.AlignmentFlag.AlignCenter)

        username_label = QLabel(f"@{username}")
        username_label.setObjectName("contactDetailUsername")
        username_label.setAlignment(Qt.AlignmentFlag.AlignCenter)

        subtitle_label = QLabel(
            "Share this fingerprint or let someone scan the QR code to verify your current identity."
        )
        subtitle_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        subtitle_label.setWordWrap(True)

        qr_widget = QSvgWidget(self)
        qr_widget.setFixedSize(240, 240)
        qr_widget.setStyleSheet(
            "background-color: #ffffff; border: 1px solid #d8dde6; border-radius: 18px;"
        )
        qr_widget.load(QByteArray(self._build_qr_svg_bytes(username, device_id, fingerprint)))

        fingerprint_label = QLabel(fingerprint)
        fingerprint_label.setObjectName("contactDetailUsername")
        fingerprint_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        fingerprint_label.setWordWrap(True)
        fingerprint_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)

        device_label = QLabel(f"Device ID: {device_id}")
        device_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        device_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)

        close_button = QPushButton("Close")
        close_button.setObjectName("primaryButton")
        close_button.clicked.connect(self.accept)

        layout = QVBoxLayout()
        layout.setContentsMargins(26, 22, 26, 22)
        layout.setSpacing(14)
        layout.addWidget(title_label)
        layout.addWidget(username_label)
        layout.addWidget(subtitle_label)
        layout.addStretch(1)
        layout.addWidget(qr_widget, 0, Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(fingerprint_label)
        layout.addWidget(device_label)
        layout.addStretch(1)
        layout.addWidget(close_button)
        self.setLayout(layout)

    @staticmethod
    def _build_qr_svg_bytes(username: str, device_id: str, fingerprint: str) -> bytes:
        payload = json.dumps(
            {
                "username": username,
                "device_id": device_id,
                "fingerprint": fingerprint,
            },
            separators=(",", ":"),
        )
        image = qrcode.make(
            payload,
            image_factory=qrcode.image.svg.SvgPathImage,
            box_size=8,
            border=2,
        )
        buffer = BytesIO()
        image.save(buffer)
        return buffer.getvalue()
