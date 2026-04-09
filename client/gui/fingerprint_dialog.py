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


class FingerprintDialog(QDialog):
    def __init__(
        self,
        *,
        window_title: str,
        title_text: str,
        subtitle_text: str,
        fingerprint: str,
        username: str | None = None,
        device_id: str | None = None,
        footer_note: str | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(window_title)
        self.setModal(True)
        self.setFixedSize(480, 640)
        self.setWindowFlag(Qt.WindowType.WindowMaximizeButtonHint, False)
        self._setup_ui(
            title_text=title_text,
            subtitle_text=subtitle_text,
            username=username,
            device_id=device_id,
            fingerprint=fingerprint,
            footer_note=footer_note,
        )

    @classmethod
    def for_own_identity(
        cls,
        username: str,
        device_id: str,
        fingerprint: str,
        parent: QWidget | None = None,
    ) -> "FingerprintDialog":
        return cls(
            window_title="Your fingerprint",
            title_text="Your fingerprint",
            subtitle_text="Share this fingerprint or let someone scan the QR code to verify your current identity.",
            username=username,
            device_id=device_id,
            fingerprint=fingerprint,
            parent=parent,
        )

    @classmethod
    def for_peer_identity(
        cls,
        peer_username: str,
        fingerprint: str,
        *,
        peer_device_id: str | None = None,
        parent: QWidget | None = None,
    ) -> "FingerprintDialog":
        return cls(
            window_title=f"{peer_username}'s fingerprint",
            title_text=f"{peer_username}'s fingerprint",
            subtitle_text="Scan the QR code or compare the fingerprint text to verify this contact.",
            username=peer_username,
            device_id=peer_device_id,
            fingerprint=fingerprint,
            footer_note=(
                "This is the most recently trusted fingerprint. "
                "The peer may already have changed their fingerprint. "
                "Please send a message to test and fetch the latest fingerprint."
            ),
            parent=parent,
        )

    def _setup_ui(
        self,
        *,
        title_text: str,
        subtitle_text: str,
        username: str | None,
        device_id: str | None,
        fingerprint: str,
        footer_note: str | None,
    ) -> None:
        title_label = QLabel(title_text)
        title_font = title_label.font()
        title_font.setPointSize(16)
        title_font.setBold(True)
        title_label.setFont(title_font)
        title_label.setAlignment(Qt.AlignmentFlag.AlignCenter)

        username_label = QLabel(f"@{username}" if username else "")
        username_label.setObjectName("contactDetailUsername")
        username_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        username_label.setVisible(bool(username))

        subtitle_label = QLabel(subtitle_text)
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

        device_label = QLabel(f"Device ID: {device_id}" if device_id else "")
        device_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        device_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        device_label.setVisible(bool(device_id))

        footer_label = QLabel(footer_note or "")
        footer_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        footer_label.setWordWrap(True)
        footer_label.setVisible(bool(footer_note))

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
        layout.addWidget(footer_label)
        layout.addStretch(1)
        layout.addWidget(close_button)
        self.setLayout(layout)

    @staticmethod
    def _build_qr_svg_bytes(username: str | None, device_id: str | None, fingerprint: str) -> bytes:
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
