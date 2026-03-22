from PySide6.QtCore import Qt  # pyright: ignore[reportMissingImports]
from PySide6.QtGui import QFont  # pyright: ignore[reportMissingImports]
from PySide6.QtWidgets import QListWidget, QListWidgetItem, QSizePolicy, QVBoxLayout, QWidget  # pyright: ignore[reportMissingImports]


class MainWindowContactAndFriendRequestListWidget(QWidget):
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

    def _add_section_header(self, title: str) -> None:
        header_item = QListWidgetItem(title)
        header_font = QFont()
        header_font.setBold(True)
        header_font.setPointSize(header_font.pointSize() + 1)
        header_item.setFont(header_font)
        header_item.setFlags(Qt.ItemFlag.NoItemFlags)
        self.friend_request_list.addItem(header_item)

    def set_friend_requests_and_contacts(self, request_texts: list[str], contact_names: list[str]) -> None:
        self.friend_request_list.clear()
        if request_texts:
            self._add_section_header("Friend Requests")
            for request_text in request_texts:
                self.friend_request_list.addItem(QListWidgetItem(request_text))
        if contact_names:
            self._add_section_header("All Contacts")
            for contact_name in contact_names:
                self.friend_request_list.addItem(QListWidgetItem(contact_name))
        self._select_first_selectable_row()

    def _select_first_selectable_row(self) -> None:
        for i in range(self.friend_request_list.count()):
            item = self.friend_request_list.item(i)
            if item and item.flags() & Qt.ItemFlag.ItemIsSelectable:
                self.friend_request_list.setCurrentRow(i)
                return
