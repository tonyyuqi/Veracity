from collections.abc import Callable

from PySide6.QtCore import Qt  # pyright: ignore[reportMissingImports]
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QSizePolicy, QVBoxLayout, QWidget  # pyright: ignore[reportMissingImports]


class MainWindowContactDetailWidget(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("contactDetailPanel")
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self._message_clicked_handler: Callable[[str], None] | None = None
        self._block_clicked_handler: Callable[[str], None] | None = None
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

        actions_row = QWidget()
        actions_layout = QHBoxLayout()
        actions_layout.setContentsMargins(0, 0, 0, 0)
        actions_layout.setSpacing(10)
        actions_row.setLayout(actions_layout)

        self._send_messages_button = QPushButton("Send Messages")
        self._send_messages_button.setObjectName("primaryButton")
        self._send_messages_button.setFixedWidth(150)
        self._send_messages_button.setEnabled(False)
        self._send_messages_button.clicked.connect(self._handle_send_message_button_clicked)
        actions_layout.addWidget(self._send_messages_button, 0, Qt.AlignmentFlag.AlignLeft)

        self._block_contact_button = QPushButton("Block Contact")
        self._block_contact_button.setObjectName("friendRequestBlockButton")
        self._block_contact_button.setFixedWidth(150)
        self._block_contact_button.setEnabled(False)
        self._block_contact_button.clicked.connect(self._handle_block_contact_button_clicked)
        actions_layout.addWidget(self._block_contact_button, 0, Qt.AlignmentFlag.AlignLeft)
        actions_layout.addStretch(1)

        layout.addWidget(actions_row, 0, Qt.AlignmentFlag.AlignLeft)

    def set_contact(self, username: str) -> None:
        self._username_label.setText(username)
        has_username = bool(username)
        self._send_messages_button.setEnabled(has_username)
        self._send_messages_button.setVisible(has_username)
        self._block_contact_button.setEnabled(has_username)
        self._block_contact_button.setVisible(has_username)

    def bind_send_messages_clicked(self, handler: Callable[[str], None]) -> None:
        self._message_clicked_handler = handler

    def bind_block_contact_clicked(self, handler: Callable[[str], None]) -> None:
        self._block_clicked_handler = handler

    def _handle_send_message_button_clicked(self) -> None:
        if self._message_clicked_handler is None:
            return
        username = self._username_label.text().strip()
        if not username:
            return
        self._message_clicked_handler(username)

    def _handle_block_contact_button_clicked(self) -> None:
        if self._block_clicked_handler is None:
            return
        username = self._username_label.text().strip()
        if not username:
            return
        self._block_clicked_handler(username)
