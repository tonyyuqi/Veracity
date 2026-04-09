from collections.abc import Callable

from PySide6.QtCore import Qt  # pyright: ignore[reportMissingImports]
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget  # pyright: ignore[reportMissingImports]


class MainWindowMessageRequestPromptBaseWidget(QWidget):
    def __init__(
        self,
        *,
        title_text: str,
        subtitle_text: str,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("chatMessageRequestPrompt")
        self._username = ""
        self._panel: QWidget | None = None
        self._title_text = title_text
        self._subtitle_text = subtitle_text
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

        self._title_label = QLabel(self._title_text)
        self._title_label.setObjectName("chatMessageRequestPromptTitle")
        self._title_label.setWordWrap(True)
        self._title_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self._title_label)

        self._subtitle_label = QLabel(self._subtitle_text)
        self._subtitle_label.setObjectName("chatMessageRequestPromptText")
        self._subtitle_label.setWordWrap(True)
        self._subtitle_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self._subtitle_label)

        action_layout = QHBoxLayout()
        action_layout.setContentsMargins(0, 0, 0, 0)
        action_layout.setSpacing(8)
        action_layout.addStretch(1)
        self._build_actions(action_layout)
        action_layout.addStretch(1)
        layout.addLayout(action_layout)

    def _build_actions(self, layout: QHBoxLayout) -> None:
        raise NotImplementedError

    def set_username(self, username: str) -> None:
        self._username = username.strip()


class MainWindowMessageRequestPromptReceiverSideWidget(MainWindowMessageRequestPromptBaseWidget):
    _TITLE_TEXT = "This user has sent you a friend request."
    _SUBTITLE_TEXT = (
        "This may happen because you recently removed this user, "
        "or because they removed you and are now trying to add you back."
    )
    _DECLINE_TEXT = "Decline"
    _DECLINE_AND_DELETE_CONTACT_TEXT = "Decline and Delete Contact"

    def __init__(self, parent: QWidget | None = None) -> None:
        self._accept_handler: Callable[[str], None] | None = None
        self._decline_handler: Callable[[str], None] | None = None
        self._block_handler: Callable[[str], None] | None = None
        super().__init__(
            title_text=self._TITLE_TEXT,
            subtitle_text=self._SUBTITLE_TEXT,
            parent=parent,
        )

    def _build_actions(self, layout: QHBoxLayout) -> None:
        self._accept_button = QPushButton("Accept")
        self._accept_button.setObjectName("friendRequestAcceptButton")
        self._accept_button.clicked.connect(self._handle_accept_clicked)

        self._decline_button = QPushButton(self._DECLINE_TEXT)
        self._decline_button.setObjectName("friendRequestDeclineButton")
        self._decline_button.clicked.connect(self._handle_decline_clicked)

        self._block_button = QPushButton("Block")
        self._block_button.setObjectName("destructiveButton")
        self._block_button.clicked.connect(self._handle_block_clicked)

        layout.addWidget(self._accept_button)
        layout.addWidget(self._decline_button)
        layout.addWidget(self._block_button)

    def bind_accept_clicked(self, handler: Callable[[str], None]) -> None:
        self._accept_handler = handler

    def bind_decline_clicked(self, handler: Callable[[str], None]) -> None:
        self._decline_handler = handler

    def bind_block_clicked(self, handler: Callable[[str], None]) -> None:
        self._block_handler = handler

    def set_decline_removes_contact(self, decline_removes_contact: bool) -> None:
        self._decline_button.setText(
            self._DECLINE_AND_DELETE_CONTACT_TEXT if decline_removes_contact else self._DECLINE_TEXT
        )

    def _handle_accept_clicked(self) -> None:
        if self._accept_handler is not None and self._username:
            self._accept_handler(self._username)

    def _handle_decline_clicked(self) -> None:
        if self._decline_handler is not None and self._username:
            self._decline_handler(self._username)

    def _handle_block_clicked(self) -> None:
        if self._block_handler is not None and self._username:
            self._block_handler(self._username)


class MainWindowMessageRequestPromptSenderSideWidget(MainWindowMessageRequestPromptBaseWidget):
    _TITLE_TEXT = "Friend request sent."
    _SUBTITLE_TEXT = "You can cancel this request before the other user responds."

    def __init__(self, parent: QWidget | None = None) -> None:
        self._cancel_handler: Callable[[str], None] | None = None
        super().__init__(
            title_text=self._TITLE_TEXT,
            subtitle_text=self._SUBTITLE_TEXT,
            parent=parent,
        )

    def _build_actions(self, layout: QHBoxLayout) -> None:
        self._cancel_button = QPushButton("Cancel")
        self._cancel_button.setObjectName("secondaryButton")
        self._cancel_button.clicked.connect(self._handle_cancel_clicked)
        layout.addWidget(self._cancel_button)

    def bind_cancel_clicked(self, handler: Callable[[str], None]) -> None:
        self._cancel_handler = handler

    def _handle_cancel_clicked(self) -> None:
        if self._cancel_handler is not None and self._username:
            self._cancel_handler(self._username)
