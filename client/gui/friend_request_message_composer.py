from PySide6.QtCore import Qt  # pyright: ignore[reportMissingImports]
from PySide6.QtWidgets import (  # pyright: ignore[reportMissingImports]
    QDialog,
    QHBoxLayout,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)


class FriendRequestMessageComposer(QDialog):
    def __init__(self, username: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._username = username.strip()
        self._message_input: QLineEdit | None = None
        self._build_ui()

    def _build_ui(self) -> None:
        self.setWindowTitle("Send Friend Request")
        self.setModal(True)
        self.setFixedSize(420, 110)
        self.setWindowFlag(Qt.WindowType.WindowMinimizeButtonHint, False)

        dialog_layout = QVBoxLayout()
        dialog_layout.setContentsMargins(14, 12, 14, 12)
        dialog_layout.setSpacing(10)
        self.setLayout(dialog_layout)

        self._message_input = QLineEdit()
        self._message_input.setPlaceholderText(f"Write a friend request message for @{self._username}.")
        self._message_input.setClearButtonEnabled(True)
        dialog_layout.addWidget(self._message_input)

        buttons_row = QWidget()
        buttons_layout = QHBoxLayout()
        buttons_layout.setContentsMargins(0, 0, 0, 0)
        buttons_layout.setSpacing(8)
        buttons_row.setLayout(buttons_layout)

        cancel_button = QPushButton("Cancel")
        send_button = QPushButton("Send")
        send_button.setObjectName("primaryButton")

        buttons_layout.addStretch(1)
        buttons_layout.addWidget(cancel_button)
        buttons_layout.addWidget(send_button)
        dialog_layout.addWidget(buttons_row)

        cancel_button.clicked.connect(self.reject)
        send_button.clicked.connect(self.accept)
        send_button.setDefault(True)
        self._message_input.returnPressed.connect(self.accept)

    def get_message_text(self) -> str | None:
        if self._message_input is None:
            return None
        normalized_message = self._message_input.text().strip()
        return normalized_message or None
