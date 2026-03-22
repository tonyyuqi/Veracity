from enum import IntEnum

from PySide6.QtCore import Qt  # pyright: ignore[reportMissingImports]
from PySide6.QtCore import QRect  # pyright: ignore[reportMissingImports]
from PySide6.QtGui import QColor, QPainter  # pyright: ignore[reportMissingImports]
from PySide6.QtWidgets import (  # pyright: ignore[reportMissingImports]
    QHBoxLayout,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QSizePolicy,
    QStyledItemDelegate,
    QVBoxLayout,
    QWidget,
)


class RecentContactListItemDataRole(IntEnum):
    UNREAD_COUNT = int(Qt.ItemDataRole.UserRole)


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

        layout.addWidget(search_container)
        layout.addWidget(self.contacts_list)

    def bind_search_changed(self, handler) -> None:
        self.search_input.textChanged.connect(handler)

    def bind_contact_selected(self, handler) -> None:
        self.contacts_list.currentTextChanged.connect(handler)

    def bind_new_message_clicked(self, handler) -> None:
        self.new_message_button.clicked.connect(handler)

    def set_contacts(self, contact_names: list[str], selected_contact: str = "", unread_counts: dict[str, int] | None = None) -> None:
        self.contacts_list.clear()
        unread_count_map = unread_counts or {}
        selected_row = -1
        for contact_name in contact_names:
            item = QListWidgetItem(contact_name)
            unread_count = max(0, int(unread_count_map.get(contact_name, 0)))
            item.setData(RecentContactListItemDataRole.UNREAD_COUNT, unread_count)
            self.contacts_list.addItem(item)
            if selected_contact and contact_name == selected_contact:
                selected_row = self.contacts_list.count() - 1

        if self.contacts_list.count() > 0:
            self.contacts_list.setCurrentRow(selected_row if selected_row >= 0 else 0)

    def get_search_text(self) -> str:
        return self.search_input.text()
