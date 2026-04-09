from collections.abc import Callable

from PySide6.QtCore import Qt  # pyright: ignore[reportMissingImports]
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QSizePolicy, QVBoxLayout, QWidget  # pyright: ignore[reportMissingImports]


class MainWindowFriendRequestDetailWidget(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("friendRequestDetailPanel")
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self._build_ui()

    def _build_ui(self) -> None:
        layout = QVBoxLayout()
        layout.setContentsMargins(32, 32, 32, 32)
        layout.setSpacing(8)
        layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.setLayout(layout)

        self._request_text_label = QLabel()
        self._request_text_label.setObjectName("friendRequestDetailText")
        self._request_text_label.setAlignment(Qt.AlignmentFlag.AlignLeft)
        self._request_text_label.setWordWrap(True)
        layout.addWidget(self._request_text_label)

        action_layout = QHBoxLayout()
        action_layout.setContentsMargins(0, 6, 0, 0)
        action_layout.setSpacing(8)

        self.accept_button = QPushButton("Accept")
        self.accept_button.setObjectName("friendRequestAcceptButton")
        self.decline_button = QPushButton("Decline")
        self.decline_button.setObjectName("friendRequestDeclineButton")
        self.block_button = QPushButton("Block")
        self.block_button.setObjectName("friendRequestBlockButton")

        action_layout.addWidget(self.accept_button)
        action_layout.addWidget(self.decline_button)
        action_layout.addWidget(self.block_button)
        action_layout.addStretch(1)
        layout.addLayout(action_layout)

    def set_friend_request(self, request_text: str) -> None:
        self._request_text_label.setText(request_text)

    def bind_accept_clicked(self, handler: Callable[[], None]) -> None:
        pass

    def bind_decline_clicked(self, handler: Callable[[], None]) -> None:
        pass

    def bind_block_clicked(self, handler: Callable[[], None]) -> None:
        pass
