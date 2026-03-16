from enum import IntEnum

from PySide6.QtCore import QSize, Qt  # pyright: ignore[reportMissingImports]
from PySide6.QtWidgets import QFrame, QStyle, QToolButton, QVBoxLayout, QWidget  # pyright: ignore[reportMissingImports]


class MainWindowSidebarSection(IntEnum):
    MESSAGES = 0
    CONTACTS = 1


class MainWindowSidebarWidget(QFrame):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("sourceListPanel")
        self.setMinimumWidth(56)
        self.setMaximumWidth(56)
        self._build_ui()
        self.update_section_button_selection(MainWindowSidebarSection.MESSAGES)

    def _build_ui(self) -> None:
        layout = QVBoxLayout()
        layout.setContentsMargins(10, 12, 10, 12)
        layout.setSpacing(8)
        self.setLayout(layout)

        self.messages_button = QToolButton()
        self.messages_button.setObjectName("sectionButton")
        self.messages_button.setCheckable(True)
        self.messages_button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
        self.messages_button.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_MessageBoxInformation))
        self.messages_button.setIconSize(QSize(18, 18))
        self.messages_button.setToolTip("Messages")

        self.contacts_button = QToolButton()
        self.contacts_button.setObjectName("sectionButton")
        self.contacts_button.setCheckable(True)
        self.contacts_button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
        self.contacts_button.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_FileDialogDetailedView))
        self.contacts_button.setIconSize(QSize(18, 18))
        self.contacts_button.setToolTip("Contacts")

        layout.addWidget(self.messages_button)
        layout.addWidget(self.contacts_button)
        layout.addStretch(1)

    def bind_messages_clicked(self, handler) -> None:
        self.messages_button.clicked.connect(handler)

    def bind_contacts_clicked(self, handler) -> None:
        self.contacts_button.clicked.connect(handler)

    def update_section_button_selection(self, section: MainWindowSidebarSection) -> None:
        self.messages_button.setChecked(section == MainWindowSidebarSection.MESSAGES)
        self.contacts_button.setChecked(section == MainWindowSidebarSection.CONTACTS)
