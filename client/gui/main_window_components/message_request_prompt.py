from collections.abc import Callable

from PySide6.QtCore import Qt  # pyright: ignore[reportMissingImports]
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget  # pyright: ignore[reportMissingImports]


class MainWindowMessageRequestPromptWidget(QWidget):
    _TITLE_TEXT = "This user has sent you a friend request."
    _SUBTITLE_TEXT = (
        "This may happen because you recently removed this user, "
        "or because they removed you and are now trying to add you back."
    )

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("chatMessageRequestPrompt")
        self._username = ""
        self._accept_handler: Callable[[str], None] | None = None
        self._decline_handler: Callable[[str], None] | None = None
        self._block_handler: Callable[[str], None] | None = None
        self._panel: QWidget | None = None
        self._build_ui()

    def _build_ui(self) -> None:
        outer_layout = QVBoxLayout()
        outer_layout.setContentsMargins(6, 6, 6, 6)
        outer_layout.setSpacing(0)
        self.setLayout(outer_layout)

        self._panel = QWidget()
        self._panel.setObjectName("chatMessageRequestPromptPanel")
        outer_layout.addWidget(self._panel)

        layout = QVBoxLayout()
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(10)
        self._panel.setLayout(layout)

        self._title_label = QLabel(self._TITLE_TEXT)
        self._title_label.setObjectName("chatMessageRequestPromptTitle")
        self._title_label.setWordWrap(True)
        self._title_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self._title_label)

        self._subtitle_label = QLabel(self._SUBTITLE_TEXT)
        self._subtitle_label.setObjectName("chatMessageRequestPromptText")
        self._subtitle_label.setWordWrap(True)
        self._subtitle_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self._subtitle_label)

        action_layout = QHBoxLayout()
        action_layout.setContentsMargins(0, 0, 0, 0)
        action_layout.setSpacing(8)

        self._accept_button = QPushButton("Accept")
        self._accept_button.setObjectName("friendRequestAcceptButton")
        self._accept_button.clicked.connect(self._handle_accept_clicked)

        self._decline_button = QPushButton("Decline")
        self._decline_button.setObjectName("friendRequestDeclineButton")
        self._decline_button.clicked.connect(self._handle_decline_clicked)

        self._block_button = QPushButton("Block")
        self._block_button.setObjectName("friendRequestBlockButton")
        self._block_button.clicked.connect(self._handle_block_clicked)

        action_layout.addStretch(1)
        action_layout.addWidget(self._accept_button)
        action_layout.addWidget(self._decline_button)
        action_layout.addWidget(self._block_button)
        action_layout.addStretch(1)
        layout.addLayout(action_layout)

    def set_username(self, username: str) -> None:
        self._username = username.strip()

    def bind_accept_clicked(self, handler: Callable[[str], None]) -> None:
        self._accept_handler = handler

    def bind_decline_clicked(self, handler: Callable[[str], None]) -> None:
        self._decline_handler = handler

    def bind_block_clicked(self, handler: Callable[[str], None]) -> None:
        self._block_handler = handler

    def _handle_accept_clicked(self) -> None:
        if self._accept_handler is not None and self._username:
            self._accept_handler(self._username)

    def _handle_decline_clicked(self) -> None:
        if self._decline_handler is not None and self._username:
            self._decline_handler(self._username)

    def _handle_block_clicked(self) -> None:
        if self._block_handler is not None and self._username:
            self._block_handler(self._username)
