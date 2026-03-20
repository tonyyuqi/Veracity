from PySide6.QtWidgets import QListWidget, QListWidgetItem, QSizePolicy, QVBoxLayout, QWidget  # pyright: ignore[reportMissingImports]


class MainWindowFriendRequestListWidget(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._build_ui()

    def _build_ui(self) -> None:
        layout = QVBoxLayout()
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.setLayout(layout)

        self.friend_request_list = QListWidget()
        self.friend_request_list.setObjectName("friendRequestList")
        self.friend_request_list.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        layout.addWidget(self.friend_request_list)

    def set_friend_requests(self, request_texts: list[str]) -> None:
        self.friend_request_list.clear()
        for request_text in request_texts:
            self.friend_request_list.addItem(QListWidgetItem(request_text))
        if self.friend_request_list.count() > 0:
            self.friend_request_list.setCurrentRow(0)
