from enum import Enum, IntEnum

from collections.abc import Callable

from PySide6.QtCore import Qt  # pyright: ignore[reportMissingImports]
from PySide6.QtCore import QRect  # pyright: ignore[reportMissingImports]
from PySide6.QtGui import QAction, QColor, QPainter  # pyright: ignore[reportMissingImports]
from PySide6.QtWidgets import (  # pyright: ignore[reportMissingImports]
    QHBoxLayout,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QPushButton,
    QSizePolicy,
    QStyledItemDelegate,
    QVBoxLayout,
    QWidget,
)


class RecentContactListItemDataRole(IntEnum):
    UNREAD_COUNT = int(Qt.ItemDataRole.UserRole)
    IS_BLOCKED = int(Qt.ItemDataRole.UserRole) + 1


class RecentContactContextMenuAction(Enum):
    TOGGLE_CONTACT = "toggle_contact"
    TOGGLE_BLOCK = "toggle_block"


class _RecentContactUnreadBadgeDelegate(QStyledItemDelegate):
    def paint(self, painter: QPainter, option, index) -> None:
        super().paint(painter, option, index)

        unread_count = index.data(RecentContactListItemDataRole.UNREAD_COUNT)
        if not isinstance(unread_count, int) or unread_count <= 0:
            return

        badge_text = "99+" if unread_count > 99 else str(unread_count)
        text_width = option.fontMetrics.horizontalAdvance(badge_text)
        badge_width = max(18, text_width + 12)
        badge_height = 18
        badge_x = option.rect.right() - badge_width - 12
        badge_y = option.rect.center().y() - (badge_height // 2)
        badge_rect = QRect(badge_x, badge_y, badge_width, badge_height)

        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#ef4444"))
        painter.drawRoundedRect(badge_rect, 9, 9)
        painter.setPen(QColor("#ffffff"))
        painter.drawText(badge_rect, Qt.AlignmentFlag.AlignCenter, badge_text)
        painter.restore()


class MainWindowRecentContactListWidget(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._contact_context_menu_handler: Callable[[RecentContactContextMenuAction, str], None] | None = None
        self._contact_selection_changed_handler: Callable[[str], None] | None = None
        self._is_contact_handler: Callable[[str], bool] | None = None
        self._is_refreshing_contact_list = False
        self._build_ui()

    def _build_ui(self) -> None:
        layout = QVBoxLayout()
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        self.setLayout(layout)

        search_container = QWidget()
        search_layout = QVBoxLayout()
        search_layout.setContentsMargins(10, 10, 10, 0)
        search_layout.setSpacing(0)
        search_container.setLayout(search_layout)

        search_row = QWidget()
        search_row_layout = QHBoxLayout()
        search_row_layout.setContentsMargins(0, 0, 0, 0)
        search_row_layout.setSpacing(8)
        search_row.setLayout(search_row_layout)

        self.search_input = QLineEdit()
        self.search_input.setObjectName("conversationSearchInput")
        self.search_input.setPlaceholderText("Search conversations")
        self.search_input.setClearButtonEnabled(True)

        self.new_message_button = QPushButton("+")
        self.new_message_button.setObjectName("messageSendButton")
        self.new_message_button.setToolTip("New message")

        search_row_layout.addWidget(self.search_input, 1)
        search_row_layout.addWidget(self.new_message_button, 0)
        search_layout.addWidget(search_row)

        self.contacts_list = QListWidget()
        self.contacts_list.setObjectName("conversationList")
        self.contacts_list.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.contacts_list.setItemDelegate(_RecentContactUnreadBadgeDelegate(self.contacts_list))
        self.contacts_list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.contacts_list.customContextMenuRequested.connect(self._show_contact_context_menu)

        layout.addWidget(search_container)
        layout.addWidget(self.contacts_list)

    def bind_search_changed(self, handler) -> None:
        self.search_input.textChanged.connect(handler)

    def bind_contact_selected(self, handler) -> None:
        self._contact_selection_changed_handler = handler
        self.contacts_list.currentTextChanged.connect(self._notify_contact_selection_changed)

    def bind_new_message_clicked(self, handler) -> None:
        self.new_message_button.clicked.connect(handler)

    def bind_contact_context_menu_action(self, handler: Callable[[RecentContactContextMenuAction, str], None]) -> None:
        self._contact_context_menu_handler = handler

    def bind_is_contact(self, handler: Callable[[str], bool]) -> None:
        self._is_contact_handler = handler

    def set_contacts(
        self,
        contact_names: list[str],
        selected_contact: str = "",
        unread_counts: dict[str, int] | None = None,
        blocked_usernames: set[str] | None = None,
    ) -> None:
        self._is_refreshing_contact_list = True
        self.contacts_list.clear()
        unread_count_map = unread_counts or {}
        blocked_username_set = blocked_usernames or set()
        selected_row = -1
        for contact_name in contact_names:
            item = QListWidgetItem(contact_name)
            unread_count = max(0, int(unread_count_map.get(contact_name, 0)))
            item.setData(RecentContactListItemDataRole.UNREAD_COUNT, unread_count)
            item.setData(RecentContactListItemDataRole.IS_BLOCKED, contact_name in blocked_username_set)
            self.contacts_list.addItem(item)
            if selected_contact and contact_name == selected_contact:
                selected_row = self.contacts_list.count() - 1

        if selected_row >= 0:
            self.contacts_list.setCurrentRow(selected_row)
        else:
            self.contacts_list.setCurrentRow(-1)
        self._is_refreshing_contact_list = False

    def get_search_text(self) -> str:
        return self.search_input.text()

    def _show_contact_context_menu(self, position) -> None:
        item = self.contacts_list.itemAt(position)
        if item is None:
            return
        contact_username = item.text().strip()
        if not contact_username:
            return

        menu = QMenu(self.contacts_list)
        menu.setObjectName("conversationContactContextMenu")
        is_contact = (
            self._is_contact_handler(contact_username)
            if self._is_contact_handler is not None
            else False
        )
        add_contact_action = QAction("Remove from Contacts" if is_contact else "Add to Contacts", menu)
        if self._contact_context_menu_handler is not None:
            add_contact_action.triggered.connect(
                lambda _checked=False, username=contact_username: self._contact_context_menu_handler(
                    RecentContactContextMenuAction.TOGGLE_CONTACT,
                    username,
                )
            )
        menu.addAction(add_contact_action)

        is_blocked = bool(item.data(RecentContactListItemDataRole.IS_BLOCKED))
        block_toggle_action = QAction("Unblock" if is_blocked else "Block", menu)
        if self._contact_context_menu_handler is not None:
            block_toggle_action.triggered.connect(
                lambda _checked=False, username=contact_username: self._contact_context_menu_handler(
                    RecentContactContextMenuAction.TOGGLE_BLOCK,
                    username,
                )
            )
        menu.addAction(block_toggle_action)
        menu.exec(self.contacts_list.viewport().mapToGlobal(position))

    def _notify_contact_selection_changed(self, username: str) -> None:
        if self._is_refreshing_contact_list or self._contact_selection_changed_handler is None:
            return
        self._contact_selection_changed_handler(username)
