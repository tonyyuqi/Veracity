from PySide6.QtCore import Qt  # pyright: ignore[reportMissingImports]
from PySide6.QtWidgets import (  # pyright: ignore[reportMissingImports]
    QDialog,
    QHBoxLayout,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)


class NewMessageContactPromptDialog(QDialog):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._username_input: QLineEdit | None = None
        self._build_ui()

    def _build_ui(self) -> None:
        self.setWindowTitle("New Message")
        self.setModal(True)
        self.setFixedSize(340, 110)
        self.setWindowFlag(Qt.WindowType.WindowMinimizeButtonHint, False)

        dialog_layout = QVBoxLayout()
        dialog_layout.setContentsMargins(14, 12, 14, 12)
        dialog_layout.setSpacing(10)
        self.setLayout(dialog_layout)

        self._username_input = QLineEdit()
        self._username_input.setPlaceholderText("Contact username")
        self._username_input.setClearButtonEnabled(True)
        dialog_layout.addWidget(self._username_input)

        buttons_row = QWidget()
        buttons_layout = QHBoxLayout()
        buttons_layout.setContentsMargins(0, 0, 0, 0)
        buttons_layout.setSpacing(8)
        buttons_row.setLayout(buttons_layout)

        cancel_button = QPushButton("Cancel")
        continue_button = QPushButton("Continue")
        continue_button.setObjectName("primaryButton")

        buttons_layout.addStretch(1)
        buttons_layout.addWidget(cancel_button)
        buttons_layout.addWidget(continue_button)
        dialog_layout.addWidget(buttons_row)

        cancel_button.clicked.connect(self.reject)
        continue_button.clicked.connect(self.accept)
        continue_button.setDefault(True)
        self._username_input.returnPressed.connect(self.accept)

    def get_contact_username(self) -> str | None:
        if self._username_input is None:
            return None
        normalized_username = self._username_input.text().strip()
        return normalized_username or None
