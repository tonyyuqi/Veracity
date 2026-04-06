from PySide6.QtCore import QSize  # pyright: ignore[reportMissingImports]
from PySide6.QtWidgets import QHBoxLayout, QLineEdit, QPushButton, QWidget  # pyright: ignore[reportMissingImports]

from styles.icon_loader import load_icon


class MainWindowMessageComposerWidget(QWidget):
    _DEFAULT_PLACEHOLDER = "iMessage"

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("messageComposerContainer")
        self._build_ui()

    def _build_ui(self) -> None:
        layout = QHBoxLayout()
        layout.setContentsMargins(10, 8, 10, 8)
        layout.setSpacing(8)
        self.setLayout(layout)

        self.message_input = QLineEdit()
        self.message_input.setObjectName("messageComposerInput")
        self.message_input.setPlaceholderText(self._DEFAULT_PLACEHOLDER)
        self.message_input.setClearButtonEnabled(False)

        self.send_button = QPushButton()
        self.send_button.setObjectName("messageSendButton")
        self.send_button.setIcon(load_icon("send_arrow_right_long.svg"))
        self.send_button.setIconSize(QSize(16, 16))
        self.send_button.setToolTip("Send message")

        layout.addWidget(self.message_input, 1)
        layout.addWidget(self.send_button, 0)

    def bind_send_requested(self, handler) -> None:
        self.message_input.returnPressed.connect(handler)
        self.send_button.clicked.connect(handler)

    def get_message_text(self) -> str:
        return self.message_input.text()

    def clear_message_text(self) -> None:
        self.message_input.clear()

    def set_message_sending_enabled(self, enabled: bool, reason: str | None = None) -> None:
        self.message_input.setEnabled(enabled)
        self.send_button.setEnabled(enabled)
        if enabled:
            self.message_input.setPlaceholderText(self._DEFAULT_PLACEHOLDER)
            self.send_button.setToolTip("Send message")
            return
        self.message_input.clear()
        self.message_input.setPlaceholderText(reason or "Message sending is unavailable.")
        self.send_button.setToolTip(reason or "Message sending is unavailable.")
