from collections.abc import Callable

from PySide6.QtCore import QEvent, Qt  # pyright: ignore[reportMissingImports]
from PySide6.QtWidgets import (  # pyright: ignore[reportMissingImports]
    QApplication,
    QHBoxLayout,
    QMessageBox,
    QSplitter,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from gui.friend_request_message_composer import FriendRequestMessageComposer
from gui.main_window_components.recent_contact_list import MainWindowRecentContactListWidget
from gui.main_window_components.recent_contact_list import RecentContactContextMenuAction
from gui.main_window_components.contact_related_list import (
    ContactRelatedListItemType,
    MainWindowContactRelatedListWidget,
)
from gui.new_message_contact_prompt import NewMessageContactPromptDialog
from gui.main_window_components.message_composer import MainWindowMessageComposerWidget
from gui.main_window_components.sidebar_widget import MainWindowSidebarSection, MainWindowSidebarWidget


class MainWindow(QWidget):
    MESSAGES_SECTION = MainWindowSidebarSection.MESSAGES
    CONTACTS_AND_FRIEND_REQUESTS_SECTION = MainWindowSidebarSection.CONTACTS_AND_FRIEND_REQUESTS
    BASE_WINDOW_TITLE = "Veracity Messenger"

    def __init__(self) -> None:
        super().__init__()
        self._logged_in_username = ""
        self._update_window_title()
        self.resize(1200, 760)
        self.setObjectName("mainWindowRoot")

        self.chat_view: QWidget | None = None
        self.contact_related_detail_view: QWidget | None = None
        self._window_activation_changed_handlers: list[Callable[[], None]] = []

        self._build_ui()

    def _build_ui(self) -> None:
        main_layout = QHBoxLayout()
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)
        self.setLayout(main_layout)

        content_splitter = QSplitter(Qt.Orientation.Horizontal)
        content_splitter.setObjectName("mainContentSplitter")
        content_splitter.setChildrenCollapsible(False)
        content_splitter.setHandleWidth(1)
        main_layout.addWidget(content_splitter)

        self._build_sidebar(content_splitter)
        self._build_list_and_detail_panes(content_splitter)

        content_splitter.setStretchFactor(0, 0)
        content_splitter.setStretchFactor(1, 1)
        content_splitter.setStretchFactor(2, 2)
        content_splitter.setSizes([56, 320, 824])

    def _build_sidebar(self, parent_splitter: QSplitter) -> None:
        self.sidebar = MainWindowSidebarWidget()
        self.sidebar.bind_messages_clicked(self.show_messages_section)
        self.sidebar.bind_contacts_and_friend_requests_clicked(self.show_contact_related_section)
        parent_splitter.addWidget(self.sidebar)

    def _build_list_and_detail_panes(self, parent_splitter: QSplitter) -> None:
        self.list_stack = QStackedWidget()
        self.list_stack.setObjectName("listStack")
        self.detail_stack = QStackedWidget()
        self.detail_stack.setObjectName("detailStack")

        self._build_messages_section_panes()
        self._build_contact_related_section_panes()

        parent_splitter.addWidget(self.list_stack)
        parent_splitter.addWidget(self.detail_stack)

    def _build_messages_section_panes(self) -> None:
        self.recent_contact_list_widget = MainWindowRecentContactListWidget()
        self._set_list_widget(self.MESSAGES_SECTION, self.recent_contact_list_widget)
        self._set_detail_widget(self.MESSAGES_SECTION, self._build_chat_view_and_message_composer_container())

    def _build_contact_related_section_panes(self) -> None:
        self.contact_related_list_widget = MainWindowContactRelatedListWidget()
        self._set_list_widget(self.CONTACTS_AND_FRIEND_REQUESTS_SECTION, self.contact_related_list_widget)
        self._set_detail_widget(self.CONTACTS_AND_FRIEND_REQUESTS_SECTION, self._build_contact_related_detail_container())

    def _set_list_widget(self, section: MainWindowSidebarSection, widget: QWidget) -> None:
        self.list_stack.insertWidget(int(section), widget)

    def _set_detail_widget(self, section: MainWindowSidebarSection, widget: QWidget) -> None:
        index = int(section)
        if self.detail_stack.count() > index:
            existing_widget = self.detail_stack.widget(index)
            self.detail_stack.removeWidget(existing_widget)
            existing_widget.setParent(None)
            self.detail_stack.insertWidget(index, widget)
            return
        self.detail_stack.addWidget(widget)

    def _build_chat_view_and_message_composer_container(self) -> QWidget:
        self.message_composer = MainWindowMessageComposerWidget()
        self.chat_view_container = QWidget()
        self.chat_view_layout = QVBoxLayout()
        self.chat_view_layout.setContentsMargins(0, 0, 0, 0)
        self.chat_view_layout.setSpacing(0)
        self.chat_view_container.setLayout(self.chat_view_layout)

        container = QWidget()
        container_layout = QVBoxLayout()
        container_layout.setContentsMargins(0, 0, 0, 0)
        container_layout.setSpacing(0)
        container.setLayout(container_layout)

        container_layout.addWidget(self.chat_view_container, 1)
        container_layout.addWidget(self.message_composer, 0)
        return container

    def _build_contact_related_detail_container(self) -> QWidget:
        container = QWidget()
        container_layout = QVBoxLayout()
        container_layout.setContentsMargins(0, 0, 0, 0)
        container_layout.setSpacing(0)
        container.setLayout(container_layout)
        self.contact_related_detail_layout = container_layout
        return container

    def set_chat_view(self, chat_view: QWidget) -> None:
        if self.chat_view is chat_view:
            return
        if self.chat_view is not None:
            self.chat_view_layout.removeWidget(self.chat_view)
            self.chat_view.hide()
            self.chat_view.setParent(None)
        self.chat_view = chat_view
        self.chat_view_layout.addWidget(chat_view)
        self.chat_view.show()

    def set_contact_related_detail_view(self, contact_related_detail_view: QWidget) -> None:
        if self.contact_related_detail_view is contact_related_detail_view:
            return
        if self.contact_related_detail_view is not None:
            self.contact_related_detail_layout.removeWidget(self.contact_related_detail_view)
            self.contact_related_detail_view.hide()
            self.contact_related_detail_view.setParent(None)
        self.contact_related_detail_view = contact_related_detail_view
        self.contact_related_detail_layout.addWidget(contact_related_detail_view)
        self.contact_related_detail_view.show()

    def set_recent_chat_list_contacts(
        self,
        contact_usernames: list[str],
        selected_contact: str = "",
        contact_unread_counts: dict[str, int] | None = None,
        blocked_usernames: set[str] | None = None,
    ) -> None:
        self.recent_contact_list_widget.set_contacts(
            contact_usernames,
            selected_contact,
            contact_unread_counts,
            blocked_usernames,
        )
 
    def set_contact_related_list(
        self,
        friend_request_texts: list[str],
        contact_usernames: list[str],
        blocked_contact_usernames: list[str] | None = None,
    ) -> None:
        self.contact_related_list_widget.set_contact_related_items(
            friend_request_texts,
            contact_usernames,
            blocked_contact_usernames,
        )

    def get_message_input_text(self) -> str:
        return self.message_composer.get_message_text()

    def clear_message_input(self) -> None:
        self.message_composer.clear_message_text()

    def set_logged_in_username(self, username: str) -> None:
        self._logged_in_username = username.strip()
        self._update_window_title()

    def set_message_sending_enabled(self, enabled: bool, reason: str | None = None) -> None:
        self.message_composer.set_message_sending_enabled(enabled, reason)

    def bind_recent_contact_list_search_changed(self, handler) -> None:
        self.recent_contact_list_widget.bind_search_changed(handler)

    def bind_recent_contact_list_contact_selected(self, handler) -> None:
        self.recent_contact_list_widget.bind_contact_selected(handler)

    def bind_recent_contact_list_new_message_clicked(self, handler) -> None:
        self.recent_contact_list_widget.bind_new_message_clicked(handler)

    def bind_recent_contact_list_context_menu_action(
        self,
        handler: Callable[[RecentContactContextMenuAction, str], None],
    ) -> None:
        self.recent_contact_list_widget.bind_contact_context_menu_action(handler)

    def bind_recent_contact_list_is_contact(self, handler) -> None:
        self.recent_contact_list_widget.bind_is_contact(handler)

    def bind_contact_related_item_selected(self, handler: Callable[[ContactRelatedListItemType, str], None]) -> None:
        self.contact_related_list_widget.bind_item_selected(handler)

    def get_selected_contact_related_item(self) -> tuple[ContactRelatedListItemType, str] | None:
        return self.contact_related_list_widget.current_selection()

    def bind_send_message(self, handler) -> None:
        self.message_composer.bind_send_requested(handler)

    def bind_window_activation_changed(self, handler: Callable[[], None]) -> None:
        self._window_activation_changed_handlers.append(handler)

    def bind_logout_clicked(self, handler) -> None:
        self.sidebar.bind_logout_clicked(handler)

    def bind_self_fingerprint_clicked(self, handler) -> None:
        self.sidebar.bind_self_fingerprint_clicked(handler)

    def prompt_new_message_contact_username(self) -> str | None:
        dialog = NewMessageContactPromptDialog(self)
        if dialog.exec() != NewMessageContactPromptDialog.DialogCode.Accepted:
            return None
        return dialog.get_contact_username()

    def prompt_friend_request_message(self, username: str) -> str | None:
        dialog = FriendRequestMessageComposer(username, self)
        if dialog.exec() != FriendRequestMessageComposer.DialogCode.Accepted:
            return None
        return dialog.get_message_text()

    def confirm_logout(self) -> bool:
        confirm = QMessageBox.question(
            self,
            "Logout",
            "Are you sure you want to logout?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        return confirm == QMessageBox.StandardButton.Yes

    def confirm_block_contact(self, username: str) -> bool:
        confirm = QMessageBox.question(
            self,
            "Block Contact",
            f"Block {username}?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        return confirm == QMessageBox.StandardButton.Yes

    def confirm_remove_contact(self, username: str) -> bool:
        dialog = QMessageBox(self)
        dialog.setWindowTitle("Remove Contact")
        dialog.setIcon(QMessageBox.Icon.Warning)
        dialog.setText(f"Remove {username} from your contacts?")
        dialog.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        dialog.setDefaultButton(QMessageBox.StandardButton.No)

        yes_button = dialog.button(QMessageBox.StandardButton.Yes)
        no_button = dialog.button(QMessageBox.StandardButton.No)
        if yes_button is not None:
            yes_button.setText("Yes, remove")
            yes_button.setObjectName("destructiveButton")
            yes_button.setDefault(False)
            yes_button.setAutoDefault(False)
            yes_button.style().unpolish(yes_button)
            yes_button.style().polish(yes_button)
            yes_button.update()
        if no_button is not None:
            no_button.setText("Cancel")
            no_button.setObjectName("secondaryButton")
            no_button.setDefault(True)
            no_button.setAutoDefault(True)
            no_button.style().unpolish(no_button)
            no_button.style().polish(no_button)
            no_button.update()

        dialog.exec()
        return dialog.clickedButton() == yes_button

    def inform_pending_friend_request(self, reason: str | None = None) -> None:
        QMessageBox.information(
            self,
            "Friend Request Pending",
            reason or "You cannot send a friend request right now.",
        )

    def inform_user_not_found(self, username: str) -> None:
        QMessageBox.information(
            self,
            "User Not Found",
            f"No user named @{username} exists.",
        )

    def inform_user_lookup_failed(self, message: str) -> None:
        QMessageBox.warning(
            self,
            "User Lookup Failed",
            message or "Unable to verify that username right now.",
        )

    def _show_section_and_sync_all_panes(self, section: MainWindowSidebarSection) -> None:
        self.sidebar.update_section_button_selection(section)
        self.list_stack.setCurrentIndex(int(section))
        self.detail_stack.setCurrentIndex(int(section))

    def show_messages_section(self) -> None:
        self._show_section_and_sync_all_panes(self.MESSAGES_SECTION)

    def show_contact_related_section(self) -> None:
        self._show_section_and_sync_all_panes(self.CONTACTS_AND_FRIEND_REQUESTS_SECTION)

    def _update_window_title(self) -> None:
        if self._logged_in_username:
            self.setWindowTitle(f"{self.BASE_WINDOW_TITLE} (logged in as: @{self._logged_in_username})")
            return
        self.setWindowTitle(self.BASE_WINDOW_TITLE)

    def set_default_window_size(self) -> None:
        target_screen = self.screen() or QApplication.primaryScreen()
        if target_screen is not None:
            available_geometry = target_screen.availableGeometry()
            target_width = int(available_geometry.width() * (2 / 3))
            target_height = int(available_geometry.height() * (2 / 3))
            target_x = available_geometry.x() + (available_geometry.width() - target_width) // 2
            target_y = available_geometry.y() + (available_geometry.height() - target_height) // 2
            self.setGeometry(target_x, target_y, target_width, target_height)

    def open(self) -> None:
        self.set_default_window_size()
        self.show()
        self.raise_()
        self.activateWindow()

    def changeEvent(self, event: QEvent) -> None:
        super().changeEvent(event)
        if event.type() == QEvent.Type.ActivationChange:
            for handler in list(self._window_activation_changed_handlers):
                handler()
