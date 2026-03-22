from PySide6.QtCore import Qt  # pyright: ignore[reportMissingImports]
from PySide6.QtWidgets import QLabel, QSizePolicy, QVBoxLayout, QWidget  # pyright: ignore[reportMissingImports]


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

    def set_friend_request(self, request_text: str) -> None:
        self._request_text_label.setText(request_text)
