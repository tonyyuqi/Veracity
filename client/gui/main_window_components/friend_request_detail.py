from collections.abc import Callable

from PySide6.QtCore import Qt  # pyright: ignore[reportMissingImports]
from PySide6.QtWidgets import QHBoxLayout, QLabel, QSizePolicy, QPushButton, QVBoxLayout, QWidget  # pyright: ignore[reportMissingImports]


class MainWindowFriendRequestDetailBaseWidget(QWidget):
    def __init__(
        self,
        *,
        title_text: str,
        subtitle_text: str,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("friendRequestDetailPanel")
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self._username = ""
        self._title_text = title_text
        self._subtitle_text = subtitle_text
        self._open_chat_handler: Callable[[str], None] | None = None
        self._build_ui()

    def _build_ui(self) -> None:
        layout = QVBoxLayout()
        layout.setContentsMargins(32, 32, 32, 32)
        layout.setSpacing(8)
        layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.setLayout(layout)

        self._title_label = QLabel(self._title_text)
        self._title_label.setObjectName("friendRequestDetailTitle")
        self._title_label.setAlignment(Qt.AlignmentFlag.AlignLeft)
        self._title_label.setWordWrap(True)
        layout.addWidget(self._title_label)

        self._subtitle_label = QLabel(self._subtitle_text)
        self._subtitle_label.setObjectName("friendRequestDetailText")
        self._subtitle_label.setAlignment(Qt.AlignmentFlag.AlignLeft)
        self._subtitle_label.setWordWrap(True)
        layout.addWidget(self._subtitle_label)

        action_layout = QHBoxLayout()
        action_layout.setContentsMargins(0, 6, 0, 0)
        action_layout.setSpacing(8)
        self._build_actions(action_layout)
        action_layout.addStretch(1)
        layout.addLayout(action_layout)

    def _build_actions(self, layout: QHBoxLayout) -> None:
        raise NotImplementedError

    def set_username(self, username: str) -> None:
        self._username = username.strip()
        self._subtitle_label.setText(self._subtitle_text.format(username=self._username))

    def bind_open_chat_clicked(self, handler: Callable[[str], None]) -> None:
        self._open_chat_handler = handler

    def _build_open_chat_button(self) -> QPushButton:
        button = QPushButton("Open Chat")
        button.setObjectName("primaryButton")
        button.clicked.connect(self._handle_open_chat_clicked)
        return button

    def _handle_open_chat_clicked(self) -> None:
        if self._open_chat_handler is not None and self._username:
            self._open_chat_handler(self._username)


class MainWindowFriendRequestReceiverDetailWidget(MainWindowFriendRequestDetailBaseWidget):
    _TITLE_TEXT = "Incoming friend request"
    _SUBTITLE_TEXT = "@{username} wants to add you as a contact."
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
        self._open_chat_button = self._build_open_chat_button()
        layout.addWidget(self._open_chat_button)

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


class MainWindowFriendRequestSenderDetailWidget(MainWindowFriendRequestDetailBaseWidget):
    _TITLE_TEXT = "Friend request sent"
    _SUBTITLE_TEXT = "You sent a friend request to @{username}."

    def __init__(self, parent: QWidget | None = None) -> None:
        self._cancel_handler: Callable[[str], None] | None = None
        self._block_handler: Callable[[str], None] | None = None
        super().__init__(
            title_text=self._TITLE_TEXT,
            subtitle_text=self._SUBTITLE_TEXT,
            parent=parent,
        )

    def _build_actions(self, layout: QHBoxLayout) -> None:
        self._open_chat_button = self._build_open_chat_button()
        layout.addWidget(self._open_chat_button)

        self._cancel_button = QPushButton("Cancel")
        self._cancel_button.setObjectName("secondaryButton")
        self._cancel_button.clicked.connect(self._handle_cancel_clicked)

        self._block_button = QPushButton("Block")
        self._block_button.setObjectName("destructiveButton")
        self._block_button.clicked.connect(self._handle_block_clicked)

        layout.addWidget(self._cancel_button)
        layout.addWidget(self._block_button)

    def bind_cancel_clicked(self, handler: Callable[[str], None]) -> None:
        self._cancel_handler = handler

    def bind_block_clicked(self, handler: Callable[[str], None]) -> None:
        self._block_handler = handler

    def _handle_cancel_clicked(self) -> None:
        if self._cancel_handler is not None and self._username:
            self._cancel_handler(self._username)

    def _handle_block_clicked(self) -> None:
        if self._block_handler is not None and self._username:
            self._block_handler(self._username)
