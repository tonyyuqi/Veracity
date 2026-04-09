import html
from collections.abc import Callable
from dataclasses import dataclass

from PySide6.QtCore import QPoint, QRect, QSize, Qt  # pyright: ignore[reportMissingImports]
from PySide6.QtGui import QAction, QActionGroup  # pyright: ignore[reportMissingImports]
from PySide6.QtWidgets import (  # pyright: ignore[reportMissingImports]
    QFrame,
    QHBoxLayout,
    QLabel,
    QMenu,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QToolButton,
    QVBoxLayout,
    QWidget,
)
from gui.main_window_components.message_request_prompt import (
    MainWindowMessageRequestPromptReceiverSideWidget,
    MainWindowMessageRequestPromptSenderSideWidget,
)
from models.chat_message_status import ChatMessageStatus
from models.envelope import (
    AcceptFriendRequestEnvelope,
    CancelFriendRequestEnvelope,
    ChatMessageEnvelope,
    DeclineFriendRequestEnvelope,
    DestructTimerUpdateEnvelope,
    FriendRequestEnvelope,
    MessageRejectedEnvelope,
    TimestampEnvelope,
)
from models.message_destruct_timer_option import MessageDestructTimerOption
from styles.icon_loader import load_icon
from utils.datetime_utils import DatetimeUtils


@dataclass(slots=True)
class MessageRowRef:
    row: QWidget
    is_incoming: bool
    peer_username: str | None = None
    bubble: QLabel | None = None
    status_label: QLabel | None = None
    notice_row: QWidget | None = None


class MainWindowChatView(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("chatDetailPanel")

        root_layout = QVBoxLayout()
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)
        self.setLayout(root_layout)

        header = QWidget()
        header.setObjectName("chatHeader")
        header_layout = QHBoxLayout()
        header_layout.setContentsMargins(16, 10, 16, 8)
        header_layout.setSpacing(10)
        header.setLayout(header_layout)

        header_text_layout = QVBoxLayout()
        header_text_layout.setContentsMargins(0, 0, 0, 0)
        header_text_layout.setSpacing(2)

        self.header_title = QLabel("")
        self.header_title.setObjectName("chatHeaderTitle")
        header_text_layout.addWidget(self.header_title)

        self.timed_self_destruct_button = QToolButton()
        self.timed_self_destruct_button.setObjectName("timedSelfDestructButton")
        self.timed_self_destruct_button.setToolTip(f"Self-destruct timer: {MessageDestructTimerOption.OFF.label}")
        alarm_icon = load_icon("alarm.svg")
        self.timed_self_destruct_button.setIcon(alarm_icon)
        self.timed_self_destruct_button.setIconSize(QSize(24, 24))
        self.timed_self_destruct_button.setFixedSize(36, 36)
        self.timed_self_destruct_button.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self._selected_self_destruct_timer_option = MessageDestructTimerOption.OFF
        self._self_destruct_timer_enabled = True
        self._self_destruct_timer_disabled_reason: str | None = None
        self._self_destruct_timer_actions_by_option: dict[MessageDestructTimerOption, QAction] = {}
        self._self_destruct_timer_change_handler: Callable[[MessageDestructTimerOption], None] | None = None
        self._build_self_destruct_timer_menu()
        self._refresh_self_destruct_timer_tooltip()

        self.peer_fingerprint_button = QToolButton()
        self.peer_fingerprint_button.setObjectName("identityFingerprintButton")
        self.peer_fingerprint_button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
        self.peer_fingerprint_button.setToolTip("View peer fingerprint")
        self.peer_fingerprint_button.setIcon(load_icon("fingerprint_qr.svg"))
        self.peer_fingerprint_button.setIconSize(QSize(24, 24))
        self.peer_fingerprint_button.setFixedSize(36, 36)
        self.peer_fingerprint_button.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.peer_fingerprint_button.setEnabled(False)
        self.peer_fingerprint_button.clicked.connect(self._handle_view_selected_peer_fingerprint_clicked)

        header_layout.addLayout(header_text_layout, 1)
        header_layout.addWidget(self.peer_fingerprint_button, 0)
        header_layout.addWidget(self.timed_self_destruct_button, 0)

        self.timeline_scroll = QScrollArea()
        self.timeline_scroll.setObjectName("chatTimelineScroll")
        self.timeline_scroll.setWidgetResizable(True)
        self.timeline_scroll.setFrameShape(QFrame.Shape.NoFrame)

        timeline_content = QWidget()
        timeline_content.setObjectName("chatTimeline")
        self.timeline_scroll.setWidget(timeline_content)

        timeline_content_layout = QVBoxLayout()
        timeline_content_layout.setContentsMargins(16, 14, 16, 14)
        timeline_content_layout.setSpacing(8)
        timeline_content_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        timeline_content.setLayout(timeline_content_layout)

        self.load_older_button = QPushButton("Load older messages")
        self.load_older_button.setObjectName("chatLoadOlderButton")
        self.load_older_button.setVisible(False)
        self.load_older_button.clicked.connect(self._handle_load_older_messages_clicked)
        timeline_content_layout.addWidget(self.load_older_button, 0, Qt.AlignmentFlag.AlignHCenter)

        self.timeline_layout = QVBoxLayout()
        self.timeline_layout.setContentsMargins(0, 0, 0, 0)
        self.timeline_layout.setSpacing(8)
        self.timeline_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        timeline_content_layout.addLayout(self.timeline_layout, 1)

        self._status_labels: dict[str, QLabel] = {}
        self._message_rows_by_id: dict[str, MessageRowRef] = {}
        self._message_request_prompt_row: QWidget | None = None
        self._load_older_messages_handler: Callable[[], None] | None = None
        self._message_request_accept_handler: Callable[[str], None] | None = None
        self._message_request_cancel_handler: Callable[[str], None] | None = None
        self._message_request_decline_handler: Callable[[str], None] | None = None
        self._message_request_block_handler: Callable[[str], None] | None = None
        self._try_send_friend_request_handler: Callable[[], None] | None = None
        self._view_peer_fingerprint_handler: Callable[[str], None] | None = None
        self._view_selected_peer_fingerprint_handler: Callable[[], None] | None = None

        root_layout.addWidget(header, 0)
        root_layout.addWidget(self.timeline_scroll, 1)

    def _build_self_destruct_timer_menu(self) -> None:
        timer_menu = QMenu(self)
        timer_menu.setObjectName("timedSelfDestructMenu")

        timer_action_group = QActionGroup(self)
        timer_action_group.setExclusive(True)

        for timer_option in MessageDestructTimerOption:
            action = timer_menu.addAction(timer_option.label)
            action.setCheckable(True)
            action.setChecked(timer_option == self._selected_self_destruct_timer_option)
            self._self_destruct_timer_actions_by_option[timer_option] = action
            timer_action_group.addAction(action)
            action.triggered.connect(
                lambda _checked=False, option=timer_option: self._set_self_destruct_timer_option(option),
            )

        self.timed_self_destruct_button.setMenu(timer_menu)
        self.timed_self_destruct_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)

    def _sync_self_destruct_timer_menu_state(self) -> None:
        for timer_option, action in self._self_destruct_timer_actions_by_option.items():
            action.setChecked(timer_option == self._selected_self_destruct_timer_option)

    def _refresh_self_destruct_timer_tooltip(self) -> None:
        if self._self_destruct_timer_enabled:
            self.timed_self_destruct_button.setToolTip(
                f"Self-destruct timer: {self._selected_self_destruct_timer_option.label}"
            )
            return
        self.timed_self_destruct_button.setToolTip(
            self._self_destruct_timer_disabled_reason or "Self-destruct timer is unavailable."
        )

    def _set_self_destruct_timer_option(self, option: MessageDestructTimerOption) -> None:
        if option == self._selected_self_destruct_timer_option:
            return
        self._selected_self_destruct_timer_option = option
        self._sync_self_destruct_timer_menu_state()
        self._refresh_self_destruct_timer_tooltip()
        if self._self_destruct_timer_change_handler is not None:
            self._self_destruct_timer_change_handler(option)

    def set_message_destruct_timer_option(self, option: MessageDestructTimerOption) -> None:
        self._selected_self_destruct_timer_option = option
        self._sync_self_destruct_timer_menu_state()
        self._refresh_self_destruct_timer_tooltip()

    def set_self_destruct_timer_enabled(self, enabled: bool, reason: str | None = None) -> None:
        self._self_destruct_timer_enabled = enabled
        self._self_destruct_timer_disabled_reason = None if enabled else reason
        self.timed_self_destruct_button.setEnabled(enabled)
        self._refresh_self_destruct_timer_tooltip()

    def bind_self_destruct_timer_changed(self, handler: Callable[[MessageDestructTimerOption], None]) -> None:
        self._self_destruct_timer_change_handler = handler

    def bind_timeline_scrolled(self, handler: Callable[[], None]) -> None:
        self.timeline_scroll.verticalScrollBar().valueChanged.connect(lambda _value: handler())

    def bind_load_older_messages_clicked(self, handler: Callable[[], None]) -> None:
        self._load_older_messages_handler = handler

    def bind_message_request_accept_clicked(self, handler: Callable[[str], None]) -> None:
        self._message_request_accept_handler = handler

    def bind_message_request_cancel_clicked(self, handler: Callable[[str], None]) -> None:
        self._message_request_cancel_handler = handler

    def bind_message_request_decline_clicked(self, handler: Callable[[str], None]) -> None:
        self._message_request_decline_handler = handler

    def bind_message_request_block_clicked(self, handler: Callable[[str], None]) -> None:
        self._message_request_block_handler = handler

    def bind_try_send_friend_request_clicked(self, handler: Callable[[], None]) -> None:
        self._try_send_friend_request_handler = handler

    def bind_view_peer_fingerprint_clicked(self, handler: Callable[[str], None]) -> None:
        self._view_peer_fingerprint_handler = handler

    def bind_view_selected_peer_fingerprint_clicked(self, handler: Callable[[], None]) -> None:
        self._view_selected_peer_fingerprint_handler = handler

    def set_peer_fingerprint_button_enabled(self, enabled: bool) -> None:
        self.peer_fingerprint_button.setEnabled(enabled)

    def set_header(self, title: str) -> None:
        self.header_title.setText(title)

    def set_load_older_messages_visible(self, visible: bool) -> None:
        self.load_older_button.setVisible(visible)

    def clear_timeline(self) -> None:
        self._status_labels.clear()
        self._message_rows_by_id.clear()
        self._message_request_prompt_row = None
        while self.timeline_layout.count():
            item = self.timeline_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()

    def add_timestamp(self, timestamp: TimestampEnvelope) -> None:
        text = DatetimeUtils.format_timestamp_text_for_chats(timestamp.timestamp)
        self._add_center_mark(text, "chatTimestamp", 4)

    def add_destruct_timer_update_mark(self, msg: DestructTimerUpdateEnvelope) -> None:
        option = msg.new_timer
        if option and option != MessageDestructTimerOption.OFF:
            display_text = f"Self-destruct timer set to {option.label}"
        else:
            display_text = "Self-destruct timer turned off"
        self._add_center_mark(display_text, "chatDefaultMark", 6)

    def add_message_rejected_mark(self, rejection: MessageRejectedEnvelope) -> None:
        mark_label = QLabel(
            "You are not in the recipient's contacts and cannot send messages.<br>"
            f"You can try <a href=\"try-send-friend-request\">{html.escape('sending a friend request')}</a>."
        )
        mark_label.setObjectName("chatRejectedMark")
        mark_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        mark_label.setTextFormat(Qt.TextFormat.RichText)
        mark_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextBrowserInteraction)
        mark_label.setOpenExternalLinks(False)
        mark_label.linkActivated.connect(lambda _link: self._handle_try_send_friend_request_clicked())
        self._add_center_mark_widget(mark_label, 6)

    def add_friend_request(self, request: FriendRequestEnvelope, *, is_outgoing: bool) -> None:
        bubble = QLabel(str(request.intro_message or ""))
        bubble.setObjectName("chatBubbleOutgoing" if is_outgoing else "chatBubbleIncoming")
        bubble.ensurePolished()

        max_bubble_width = self.timeline_scroll.viewport().width() * 3 // 5
        natural_width = bubble.sizeHint().width()
        bubble.setWordWrap(True)
        bubble.setFixedWidth(min(natural_width, max_bubble_width))

        row = QWidget()
        row.setObjectName("chatRow")
        row_layout = QHBoxLayout()
        row_layout.setContentsMargins(0, 0, 0, 0)
        row_layout.setSpacing(8)
        row.setLayout(row_layout)

        if is_outgoing:
            status_label = QLabel("Friend request")
            status_label.setObjectName("chatMessageStatus")
            status_label.setAlignment(Qt.AlignmentFlag.AlignRight)

            bubble_column = QVBoxLayout()
            bubble_column.setContentsMargins(0, 0, 0, 0)
            bubble_column.setSpacing(2)
            bubble_column.addWidget(bubble, 0, Qt.AlignmentFlag.AlignRight)
            bubble_column.addWidget(status_label, 0, Qt.AlignmentFlag.AlignRight)

            row_layout.addStretch(1)
            row_layout.addLayout(bubble_column, 0)
        else:
            row_layout.addWidget(bubble, 0)
            row_layout.addStretch(1)

        self.timeline_layout.addWidget(row)

    def add_friend_request_accepted_mark(self) -> None:
        self._add_center_mark("Friend request accepted", "chatAcceptedMark", 6)

    def add_friend_request_declined_mark(self) -> None:
        self._add_center_mark("Friend request declined", "chatRejectedMark", 6)

    def add_friend_request_cancelled_mark(self) -> None:
        self._add_center_mark("Friend request cancelled", "chatDefaultMark", 6)

    def add_trust_peer_identity_mark(self) -> None:
        self._add_center_mark("You trusted this person's new identity", "chatAcceptedMark", 6)

    def _add_message_request_prompt_widget(self, prompt: QWidget) -> None:
        if self._message_request_prompt_row is not None:
            return

        row = QWidget()
        row.setObjectName("chatRow")
        row_layout = QHBoxLayout()
        row_layout.setContentsMargins(0, 8, 0, 8)
        row_layout.setSpacing(0)
        row.setLayout(row_layout)
        row_layout.addStretch(1)
        row_layout.addWidget(prompt, 0)
        row_layout.addStretch(1)
        self.timeline_layout.addWidget(row)
        self._message_request_prompt_row = row

    def add_message_request_receiver_side_prompt(self, username: str, *, decline_removes_contact: bool) -> None:
        prompt = MainWindowMessageRequestPromptReceiverSideWidget()
        prompt.set_username(username)
        prompt.set_decline_removes_contact(decline_removes_contact)
        if self._message_request_accept_handler is not None:
            prompt.bind_accept_clicked(self._message_request_accept_handler)
        if self._message_request_decline_handler is not None:
            prompt.bind_decline_clicked(self._message_request_decline_handler)
        if self._message_request_block_handler is not None:
            prompt.bind_block_clicked(self._message_request_block_handler)
        self._add_message_request_prompt_widget(prompt)

    def add_message_request_sender_side_prompt(self, username: str) -> None:
        prompt = MainWindowMessageRequestPromptSenderSideWidget()
        prompt.set_username(username)
        if self._message_request_cancel_handler is not None:
            prompt.bind_cancel_clicked(self._message_request_cancel_handler)
        self._add_message_request_prompt_widget(prompt)

    def remove_message_request_prompt(self) -> None:
        if self._message_request_prompt_row is None:
            return
        row = self._message_request_prompt_row
        self._message_request_prompt_row = None
        self.timeline_layout.removeWidget(row)
        row.deleteLater()

    def add_message(self, msg: ChatMessageEnvelope, is_outgoing: bool) -> None:
        message_text = str(msg.message_text or "")
        message_id = msg.msg_id
        status = msg.status.display_text

        bubble = QLabel(message_text)
        bubble.setObjectName("chatBubbleOutgoing" if is_outgoing else "chatBubbleIncoming")
        bubble.ensurePolished()

        max_bubble_width = self.timeline_scroll.viewport().width() * 3 // 5
        natural_width = bubble.sizeHint().width()
        bubble.setWordWrap(True)
        bubble.setFixedWidth(min(natural_width, max_bubble_width))

        row = QWidget()
        row.setObjectName("chatRow")
        row_layout = QHBoxLayout()
        row_layout.setContentsMargins(0, 0, 0, 0)
        row_layout.setSpacing(8)
        row.setLayout(row_layout)

        if is_outgoing:
            status_label = QLabel(status)
            status_label.setObjectName(
                "chatMessageStatusRejected"
                if ChatMessageStatus.is_refused_status(msg.status)
                else "chatMessageStatus"
            )
            status_label.setAlignment(Qt.AlignmentFlag.AlignRight)
            if message_id:
                self._status_labels[message_id] = status_label
            if ChatMessageStatus.is_refused_status(msg.status):
                bubble.setObjectName("chatBubbleOutgoingRejected")
                bubble.ensurePolished()

            bubble_column = QVBoxLayout()
            bubble_column.setContentsMargins(0, 0, 0, 0)
            bubble_column.setSpacing(2)
            bubble_column.addWidget(bubble, 0, Qt.AlignmentFlag.AlignRight)
            bubble_column.addWidget(status_label, 0, Qt.AlignmentFlag.AlignRight)

            row_layout.addStretch(1)
            row_layout.addLayout(bubble_column, 0)
        else:
            row_layout.addWidget(bubble, 0)
            row_layout.addStretch(1)

        if message_id:
            self._message_rows_by_id[message_id] = MessageRowRef(
                row=row,
                is_incoming=not is_outgoing,
                peer_username=msg.receiver if is_outgoing else msg.sender,
                bubble=bubble,
                status_label=status_label if is_outgoing else None,
            )
        self.timeline_layout.addWidget(row)
        if message_id and msg.status == ChatMessageStatus.SERVER_REFUSED:
            self._ensure_device_change_notice(message_id)

    def update_message_status(self, message_id: str, new_status: ChatMessageStatus) -> None:
        status_label = self._status_labels.get(message_id)
        if status_label is not None:
            status_label.setText(new_status.display_text)
        row_ref = self._message_rows_by_id.get(message_id)
        if row_ref is None or row_ref.is_incoming or row_ref.bubble is None:
            return
        self._apply_outgoing_message_status_style(row_ref.bubble, row_ref.status_label, new_status)
        if new_status == ChatMessageStatus.SERVER_REFUSED:
            self._ensure_device_change_notice(message_id)
        else:
            self._remove_notice_row(row_ref)

    def remove_message(self, message_id: str) -> None:
        row_ref = self._message_rows_by_id.pop(message_id, None)
        self._status_labels.pop(message_id, None)
        if row_ref is None:
            return
        self._remove_notice_row(row_ref)
        self.timeline_layout.removeWidget(row_ref.row)
        row_ref.row.deleteLater()

    def visible_incoming_message_ids(self) -> list[str]:
        viewport = self.timeline_scroll.viewport()
        viewport_rect = viewport.rect()
        visible_message_ids: list[str] = []

        for message_id, row_ref in self._message_rows_by_id.items():
            if not row_ref.is_incoming or not self._is_row_visible_in_viewport(row_ref.row, viewport_rect):
                continue
            visible_message_ids.append(message_id)
        return visible_message_ids

    def _is_row_visible_in_viewport(self, row: QWidget, viewport_rect: QRect) -> bool:
        top_left = row.mapTo(self.timeline_scroll.viewport(), QPoint(0, 0))
        row_rect_in_viewport = QRect(top_left, row.size())
        return viewport_rect.intersects(row_rect_in_viewport)

    def scroll_to_bottom(self) -> None:
        timeline_content = self.timeline_scroll.widget()
        if timeline_content is not None:
            timeline_content.adjustSize()
        self.timeline_layout.activate()
        scroll_bar = self.timeline_scroll.verticalScrollBar()
        scroll_bar.setValue(scroll_bar.maximum())

    def timeline_scrollbar_value(self) -> int:
        return self.timeline_scroll.verticalScrollBar().value()

    def timeline_scrollbar_maximum(self) -> int:
        return self.timeline_scroll.verticalScrollBar().maximum()

    def restore_scroll_after_prepend(self, previous_value: int, previous_maximum: int) -> None:
        timeline_content = self.timeline_scroll.widget()
        if timeline_content is not None:
            timeline_content.adjustSize()
        self.timeline_layout.activate()
        scroll_bar = self.timeline_scroll.verticalScrollBar()
        scroll_bar.setValue(max(0, previous_value + (scroll_bar.maximum() - previous_maximum)))

    def _add_center_mark(self, text: str, object_name: str, vertical_margin: int) -> None:
        mark_label = QLabel(text)
        mark_label.setObjectName(object_name)
        mark_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._add_center_mark_widget(mark_label, vertical_margin)

    def _add_center_mark_widget(self, mark_label: QLabel, vertical_margin: int) -> None:
        row = QWidget()
        row.setObjectName("chatRow")
        row_layout = QHBoxLayout()
        row_layout.setContentsMargins(0, vertical_margin, 0, vertical_margin)
        row_layout.setSpacing(0)
        row.setLayout(row_layout)
        row_layout.addStretch(1)
        row_layout.addWidget(mark_label, 0)
        row_layout.addStretch(1)
        self.timeline_layout.addWidget(row)

    def _apply_outgoing_message_status_style(
        self,
        bubble: QLabel,
        status_label: QLabel | None,
        status: ChatMessageStatus,
    ) -> None:
        self._repolish_widget_object_name(
            bubble,
            "chatBubbleOutgoingRejected" if ChatMessageStatus.is_refused_status(status) else "chatBubbleOutgoing",
        )
        if status_label is not None:
            self._repolish_widget_object_name(
                status_label,
                "chatMessageStatusRejected" if ChatMessageStatus.is_refused_status(status) else "chatMessageStatus",
            )

    @staticmethod
    def _repolish_widget_object_name(widget: QWidget, object_name: str) -> None:
        widget.setObjectName(object_name)
        style = widget.style()
        style.unpolish(widget)
        style.polish(widget)
        widget.update()

    def _handle_load_older_messages_clicked(self) -> None:
        if self._load_older_messages_handler is not None:
            self._load_older_messages_handler()

    def _handle_try_send_friend_request_clicked(self) -> None:
        if self._try_send_friend_request_handler is not None:
            self._try_send_friend_request_handler()

    def _ensure_device_change_notice(self, message_id: str) -> None:
        row_ref = self._message_rows_by_id.get(message_id)
        if row_ref is None or row_ref.notice_row is not None or not row_ref.peer_username:
            return

        mark_label = QLabel(
            "Peer identity has changed. Please "
            f"<a href=\"view-peer-fingerprint:{html.escape(row_ref.peer_username)}\">view the new fingerprint</a>."
        )
        mark_label.setObjectName("chatRejectedMark")
        mark_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        mark_label.setTextFormat(Qt.TextFormat.RichText)
        mark_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextBrowserInteraction)
        mark_label.setOpenExternalLinks(False)
        mark_label.linkActivated.connect(self._handle_view_peer_fingerprint_clicked)

        notice_row = QWidget()
        notice_row.setObjectName("chatRow")
        notice_layout = QHBoxLayout()
        notice_layout.setContentsMargins(0, 2, 0, 6)
        notice_layout.setSpacing(0)
        notice_row.setLayout(notice_layout)
        notice_layout.addStretch(1)
        notice_layout.addWidget(mark_label, 0)
        notice_layout.addStretch(1)

        insert_index = self.timeline_layout.indexOf(row_ref.row) + 1
        self.timeline_layout.insertWidget(insert_index, notice_row)
        row_ref.notice_row = notice_row

    def _remove_notice_row(self, row_ref: MessageRowRef) -> None:
        if row_ref.notice_row is None:
            return
        self.timeline_layout.removeWidget(row_ref.notice_row)
        row_ref.notice_row.deleteLater()
        row_ref.notice_row = None

    def _handle_view_peer_fingerprint_clicked(self, link: str) -> None:
        if self._view_peer_fingerprint_handler is None:
            return
        prefix = "view-peer-fingerprint:"
        if not link.startswith(prefix):
            return
        peer_username = link.removeprefix(prefix).strip()
        if peer_username:
            self._view_peer_fingerprint_handler(peer_username)

    def _handle_view_selected_peer_fingerprint_clicked(self) -> None:
        if self._view_selected_peer_fingerprint_handler is not None:
            self._view_selected_peer_fingerprint_handler()
