from PySide6.QtCore import Qt, QTimer  # pyright: ignore[reportMissingImports]
from PySide6.QtWidgets import (  # pyright: ignore[reportMissingImports]
    QFrame,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)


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
        header_layout = QVBoxLayout()
        header_layout.setContentsMargins(16, 10, 16, 8)
        header_layout.setSpacing(2)
        header.setLayout(header_layout)

        self.header_title = QLabel("")
        self.header_title.setObjectName("chatHeaderTitle")
        self.header_subtitle = QLabel("")
        self.header_subtitle.setObjectName("chatHeaderSubtitle")
        header_layout.addWidget(self.header_title)
        header_layout.addWidget(self.header_subtitle)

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

        root_layout.addWidget(header, 0)
        root_layout.addWidget(self.timeline_scroll, 1)

    def set_header(self, title: str, subtitle: str) -> None:
        self.header_title.setText(title)
        self.header_subtitle.setText(subtitle)

    def clear_timeline(self) -> None:
        while self.timeline_layout.count():
            item = self.timeline_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()

    def add_timestamp(self, text: str) -> None:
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

    def add_message(self, text: str, is_outgoing: bool = False) -> None:
        bubble = QLabel(text)
        bubble.setWordWrap(True)
        bubble.setMaximumWidth(420)
        bubble.setObjectName("chatBubbleOutgoing" if is_outgoing else "chatBubbleIncoming")

        row = QWidget()
        row.setObjectName("chatRow")
        row_layout = QHBoxLayout()
        row_layout.setContentsMargins(0, 0, 0, 0)
        row_layout.setSpacing(8)
        row.setLayout(row_layout)

        if is_outgoing:
            row_layout.addStretch(1)
            row_layout.addWidget(bubble, 0)
        else:
            row_layout.addWidget(bubble, 0)
            row_layout.addStretch(1)

        self.timeline_layout.addWidget(row)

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
