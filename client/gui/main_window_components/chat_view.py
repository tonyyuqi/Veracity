from collections.abc import Callable
from dataclasses import dataclass

from PySide6.QtCore import QPoint, QRect, QSize, Qt, QTimer  # pyright: ignore[reportMissingImports]
from PySide6.QtGui import QAction, QActionGroup  # pyright: ignore[reportMissingImports]
from PySide6.QtWidgets import (  # pyright: ignore[reportMissingImports]
    QFrame,
    QHBoxLayout,
    QLabel,
    QMenu,
    QScrollArea,
    QSizePolicy,
    QToolButton,
    QVBoxLayout,
    QWidget,
)
from models.chat_message_status import ChatMessageStatus
from models.envelope import TimestampEnvelope, ChatMessageEnvelope, DestructTimerUpdateEnvelope
from models.message_destruct_timer_option import MessageDestructTimerOption
from styles.icon_loader import load_icon
from utils.datetime_utils import DatetimeUtils


@dataclass(slots=True)
class MessageRowRef:
    row: QWidget
    is_incoming: bool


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
        self._self_destruct_timer_actions_by_option: dict[MessageDestructTimerOption, QAction] = {}
        self._self_destruct_timer_change_handler: Callable[[MessageDestructTimerOption], None] | None = None
        self._build_self_destruct_timer_menu()

        self.last_seen_at_label = QLabel("Last Seen: (...)")
        self.last_seen_at_label.setObjectName("chatLastSeenAtLabel")
        header_text_layout.addWidget(self.last_seen_at_label)

        header_layout.addLayout(header_text_layout, 1)
        header_layout.addWidget(self.timed_self_destruct_button, 0)

        self.timeline_scroll = QScrollArea()
        self.timeline_scroll.setObjectName("chatTimelineScroll")
        self.timeline_scroll.setWidgetResizable(True)
        self.timeline_scroll.setFrameShape(QFrame.Shape.NoFrame)

        timeline_content = QWidget()
        timeline_content.setObjectName("chatTimeline")
        self.timeline_scroll.setWidget(timeline_content)

        self.timeline_layout = QVBoxLayout()
        self.timeline_layout.setContentsMargins(16, 14, 16, 14)
        self.timeline_layout.setSpacing(8)
        timeline_content.setLayout(self.timeline_layout)

        self._status_labels: dict[str, QLabel] = {}
        self._message_rows_by_id: dict[str, MessageRowRef] = {}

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

    def _set_self_destruct_timer_option(self, option: MessageDestructTimerOption) -> None:
        if option == self._selected_self_destruct_timer_option:
            return
        self._selected_self_destruct_timer_option = option
        self._sync_self_destruct_timer_menu_state()
        self.timed_self_destruct_button.setToolTip(f"Self-destruct timer: {option.label}")
        if self._self_destruct_timer_change_handler is not None:
            self._self_destruct_timer_change_handler(option)

    def set_message_destruct_timer_option(self, option: MessageDestructTimerOption) -> None:
        self._selected_self_destruct_timer_option = option
        self._sync_self_destruct_timer_menu_state()
        self.timed_self_destruct_button.setToolTip(f"Self-destruct timer: {option.label}")

    def bind_self_destruct_timer_changed(self, handler: Callable[[MessageDestructTimerOption], None]) -> None:
        self._self_destruct_timer_change_handler = handler

    def bind_timeline_scrolled(self, handler: Callable[[], None]) -> None:
        self.timeline_scroll.verticalScrollBar().valueChanged.connect(lambda _value: handler())

    def set_header(self, title: str) -> None:
        self.header_title.setText(title)

    def set_last_seen_at_label(self, last_seen_at_text: str) -> None:
        self.last_seen_at_label.setText(last_seen_at_text)

    def clear_timeline(self) -> None:
        self._status_labels.clear()
        self._message_rows_by_id.clear()
        while self.timeline_layout.count():
            item = self.timeline_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()

    def add_timestamp(self, timestamp: TimestampEnvelope) -> None:
        text = DatetimeUtils.format_timestamp_text_for_chats(timestamp.timestamp)
        timestamp_label = QLabel(text)
        timestamp_label.setObjectName("chatTimestamp")

        row = QWidget()
        row.setObjectName("chatRow")
        row_layout = QHBoxLayout()
        row_layout.setContentsMargins(0, 4, 0, 4)
        row_layout.setSpacing(0)
        row.setLayout(row_layout)
        row_layout.addStretch(1)
        row_layout.addWidget(timestamp_label, 0)
        row_layout.addStretch(1)

        self.timeline_layout.addWidget(row)

    def add_destruct_timer_update_mark(self, msg: DestructTimerUpdateEnvelope) -> None:
        option = msg.new_timer
        if option and option != MessageDestructTimerOption.OFF:
            display_text = f"Self-destruct timer set to {option.label}"
        else:
            display_text = "Self-destruct timer turned off"
        destruct_timer_update_mark_label = QLabel(display_text)
        destruct_timer_update_mark_label.setObjectName("chatDestructTimerUpdateMark")

        row = QWidget()
        row.setObjectName("chatRow")
        row_layout = QHBoxLayout()
        row_layout.setContentsMargins(0, 6, 0, 6)
        row_layout.setSpacing(0)
        row.setLayout(row_layout)
        row_layout.addStretch(1)
        row_layout.addWidget(destruct_timer_update_mark_label, 0)
        row_layout.addStretch(1)

        self.timeline_layout.addWidget(row)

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
            status_label.setObjectName("chatMessageStatus")
            status_label.setAlignment(Qt.AlignmentFlag.AlignRight)
            if message_id:
                self._status_labels[message_id] = status_label

            bubble_column = QVBoxLayout()
            bubble_column.setContentsMargins(0, 0, 0, 0)
            bubble_column.setSpacing(2)
            bubble_column.addWidget(bubble)
            bubble_column.addWidget(status_label)

            row_layout.addStretch(1)
            row_layout.addLayout(bubble_column, 0)
        else:
            row_layout.addWidget(bubble, 0)
            row_layout.addStretch(1)

        if message_id:
            self._message_rows_by_id[message_id] = MessageRowRef(
                row=row,
                is_incoming=not is_outgoing,
            )
        self.timeline_layout.addWidget(row)

    def update_message_status(self, message_id: str, new_status: ChatMessageStatus) -> None:
        status_label = self._status_labels.get(message_id)
        if status_label is not None:
            status_label.setText(new_status.display_text)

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

    def add_bottom_spacing(self) -> None:
        self.timeline_layout.addStretch(1)

    def scroll_to_bottom(self) -> None:
        scroll_bar = self.timeline_scroll.verticalScrollBar()
        scroll_bar.setValue(scroll_bar.maximum())
        scroll_bar.rangeChanged.connect(
            lambda _minimum, maximum, sb=scroll_bar: sb.setValue(maximum),
            Qt.ConnectionType.SingleShotConnection,
        )
        # Wait one loop so Qt can update layout first.
        QTimer.singleShot(0, lambda: scroll_bar.setValue(scroll_bar.maximum()))
