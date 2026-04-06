from collections.abc import Callable
from enum import Enum

from PySide6.QtCore import Qt  # pyright: ignore[reportMissingImports]
from PySide6.QtGui import QFont  # pyright: ignore[reportMissingImports]
from PySide6.QtWidgets import QListWidget, QListWidgetItem, QSizePolicy, QVBoxLayout, QWidget  # pyright: ignore[reportMissingImports]


class ContactRelatedListItemType(Enum):
    FRIEND_REQUEST = 0
    CONTACT = 1
    BLOCKED_CONTACT = 2


class MainWindowEmptyContactRelatedDetailWidget(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("contactDetailPanel")
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)


class MainWindowContactRelatedListWidget(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._selection_handler: Callable[[ContactRelatedListItemType, str], None] | None = None
        self._build_ui()

    def _build_ui(self) -> None:
        layout = QVBoxLayout()
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.setLayout(layout)

        self.contact_related_item_list = QListWidget()
        self.contact_related_item_list.setObjectName("friendRequestList")
        self.contact_related_item_list.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.contact_related_item_list.currentItemChanged.connect(self._on_current_item_changed)
        layout.addWidget(self.contact_related_item_list)

    def _add_section_header(self, title: str) -> None:
        header_item = QListWidgetItem(title)
        header_font = QFont()
        header_font.setBold(True)
        header_font.setPointSize(header_font.pointSize() + 1)
        header_item.setFont(header_font)
        header_item.setFlags(Qt.ItemFlag.NoItemFlags)
        self.contact_related_item_list.addItem(header_item)

    def _add_item(self, display_text: str, item_type: ContactRelatedListItemType, value: str) -> None:
        item = QListWidgetItem(display_text)
        item.setData(Qt.ItemDataRole.UserRole, (item_type, value))
        self.contact_related_item_list.addItem(item)

    def set_contact_related_items(
        self,
        request_texts: list[str],
        contact_names: list[str],
        blocked_contact_names: list[str] | None = None,
    ) -> None:
        self.contact_related_item_list.clear()
        sections: list[tuple[str, ContactRelatedListItemType, list[str]]] = [
            ("Friend Requests", ContactRelatedListItemType.FRIEND_REQUEST, request_texts),
            ("All Contacts", ContactRelatedListItemType.CONTACT, contact_names),
            ("Blocked Contacts", ContactRelatedListItemType.BLOCKED_CONTACT, blocked_contact_names or []),
        ]
        for section_title, item_type, values in sections:
            if not values:
                continue
            self._add_section_header(section_title)
            for value in values:
                self._add_item(value, item_type, value)
        self._select_first_selectable_row()

    def bind_item_selected(self, handler: Callable[[ContactRelatedListItemType, str], None]) -> None:
        self._selection_handler = handler

    def current_selection(self) -> tuple[ContactRelatedListItemType, str] | None:
        current_item = self.contact_related_item_list.currentItem()
        if current_item is None:
            return None
        data = current_item.data(Qt.ItemDataRole.UserRole)
        if data is None:
            return None
        item_type, value = data
        return item_type, value

    def _on_current_item_changed(self, current: QListWidgetItem | None, _previous: QListWidgetItem | None) -> None:
        if current is None or self._selection_handler is None:
            return
        data = current.data(Qt.ItemDataRole.UserRole)
        if data is None:
            return
        item_type, value = data
        self._selection_handler(item_type, value)

    def _select_first_selectable_row(self) -> None:
        for i in range(self.contact_related_item_list.count()):
            item = self.contact_related_item_list.item(i)
            if item and item.flags() & Qt.ItemFlag.ItemIsSelectable:
                self.contact_related_item_list.setCurrentRow(i)
                return
