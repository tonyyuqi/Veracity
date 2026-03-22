from PySide6.QtCore import Qt  # pyright: ignore[reportMissingImports]
from PySide6.QtWidgets import QLabel, QSizePolicy, QVBoxLayout, QWidget  # pyright: ignore[reportMissingImports]


class MainWindowContactDetailWidget(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("contactDetailPanel")
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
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

    def set_contact(self, username: str) -> None:
        self._username_label.setText(username)
