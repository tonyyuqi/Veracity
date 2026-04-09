from __future__ import annotations

from PySide6.QtCore import Qt  # pyright: ignore[reportMissingImports]
from PySide6.QtWidgets import (  # pyright: ignore[reportMissingImports]
    QDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)


class PeerNewFingerprintConfirmationDialog(QDialog):
    TRUST_DECISION = "trust"
    DISTRUST_DECISION = "distrust"

    def __init__(self, peer_username: str, fingerprint: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._decision: str | None = None
        self.setWindowTitle(f"Verify {peer_username}")
        self.setModal(True)
        self.setFixedSize(460, 300)
        self.setWindowFlag(Qt.WindowType.WindowMaximizeButtonHint, False)
        self._setup_ui(peer_username, fingerprint)

    def decision(self) -> str | None:
        return self._decision

    def _setup_ui(self, peer_username: str, fingerprint: str) -> None:
        title_label = QLabel(f"New fingerprint for {peer_username}")
        title_font = title_label.font()
        title_font.setPointSize(16)
        title_font.setBold(True)
        title_label.setFont(title_font)
        title_label.setAlignment(Qt.AlignmentFlag.AlignCenter)

        subtitle_label = QLabel("Please confirm whether the fingerprint below is trusted.")
        subtitle_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        subtitle_label.setWordWrap(True)

        fingerprint_label = QLabel(fingerprint)
        fingerprint_label.setObjectName("contactDetailUsername")
        fingerprint_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        fingerprint_label.setWordWrap(True)
        fingerprint_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)

        distrust_button = QPushButton("Don't Trust")
        distrust_button.setObjectName("secondaryButton")
        distrust_button.clicked.connect(self._handle_distrust_clicked)

        trust_button = QPushButton("Trust")
        trust_button.setObjectName("primaryButton")
        trust_button.setDefault(True)
        trust_button.clicked.connect(self._handle_trust_clicked)

        buttons_layout = QHBoxLayout()
        buttons_layout.setSpacing(10)
        buttons_layout.addWidget(distrust_button, 1)
        buttons_layout.addWidget(trust_button, 1)

        layout = QVBoxLayout()
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(14)
        layout.addWidget(title_label)
        layout.addWidget(subtitle_label)
        layout.addStretch(1)
        layout.addWidget(fingerprint_label)
        layout.addStretch(1)
        layout.addLayout(buttons_layout)
        self.setLayout(layout)

    def _handle_trust_clicked(self) -> None:
        self._decision = self.TRUST_DECISION
        self.accept()

    def _handle_distrust_clicked(self) -> None:
        self._decision = self.DISTRUST_DECISION
        self.reject()
