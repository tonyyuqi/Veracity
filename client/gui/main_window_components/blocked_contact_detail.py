from collections.abc import Callable

from PySide6.QtCore import Qt  # pyright: ignore[reportMissingImports]
from PySide6.QtWidgets import QLabel, QPushButton, QSizePolicy, QVBoxLayout, QWidget  # pyright: ignore[reportMissingImports]


class MainWindowBlockedContactDetailWidget(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("contactDetailPanel")
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self._toggle_block_handler: Callable[[str], None] | None = None
        self._is_blocked = False
        self._build_ui()

    def _build_ui(self) -> None:
        layout = QVBoxLayout()
        layout.setContentsMargins(32, 32, 32, 32)
        layout.setSpacing(8)
        layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.setLayout(layout)

        self._username_label = QLabel()
        self._username_label.setObjectName("contactDetailUsername")
        self._username_label.setAlignment(Qt.AlignmentFlag.AlignLeft)
        layout.addWidget(self._username_label)

        self._toggle_block_button = QPushButton("Block")
        self._toggle_block_button.setFixedWidth(150)
        self._toggle_block_button.setEnabled(False)
        self._toggle_block_button.clicked.connect(self._handle_toggle_block_button_clicked)
        layout.addWidget(self._toggle_block_button, 0, Qt.AlignmentFlag.AlignLeft)
        self._sync_toggle_button_state()

    def set_contact(self, username: str, is_blocked: bool) -> None:
        self._username_label.setText(username)
        self._is_blocked = is_blocked
        self._toggle_block_button.setEnabled(bool(username))
        self._sync_toggle_button_state()

    def bind_toggle_block_clicked(self, handler: Callable[[str], None]) -> None:
        self._toggle_block_handler = handler

    def _sync_toggle_button_state(self) -> None:
        self._toggle_block_button.setText("Unblock" if self._is_blocked else "Block")
        self._toggle_block_button.setObjectName("primaryButton" if self._is_blocked else "friendRequestBlockButton")
        style = self._toggle_block_button.style()
        style.unpolish(self._toggle_block_button)
        style.polish(self._toggle_block_button)
        self._toggle_block_button.update()

    def _handle_toggle_block_button_clicked(self) -> None:
        if self._toggle_block_handler is None:
            return
        username = self._username_label.text().strip()
        if not username:
            return
        self._toggle_block_handler(username)
