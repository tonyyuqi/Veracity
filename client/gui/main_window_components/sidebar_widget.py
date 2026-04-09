from enum import IntEnum

from PySide6.QtCore import QSize, Qt  # pyright: ignore[reportMissingImports]
from PySide6.QtWidgets import QFrame, QStyle, QToolButton, QVBoxLayout, QWidget  # pyright: ignore[reportMissingImports]
from styles.icon_loader import load_icon


class MainWindowSidebarSection(IntEnum):
    MESSAGES = 0
    CONTACTS_AND_FRIEND_REQUESTS = 1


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

        self.contacts_and_friend_requests_button = QToolButton()
        self.contacts_and_friend_requests_button.setObjectName("sectionButton")
        self.contacts_and_friend_requests_button.setCheckable(True)
        self.contacts_and_friend_requests_button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
        self.contacts_and_friend_requests_button.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_FileDialogDetailedView))
        self.contacts_and_friend_requests_button.setIconSize(QSize(18, 18))
        self.contacts_and_friend_requests_button.setToolTip("Contacts and Friend Requests")

        self.section_buttons: dict[MainWindowSidebarSection, QToolButton] = {
            MainWindowSidebarSection.MESSAGES: self.messages_button,
            MainWindowSidebarSection.CONTACTS_AND_FRIEND_REQUESTS: self.contacts_and_friend_requests_button,
        }

        self.logout_button = QToolButton()
        self.logout_button.setObjectName("logoutButton")
        self.logout_button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
        self.logout_button.setIcon(load_icon("logout_power_red.svg"))
        self.logout_button.setIconSize(QSize(30, 30))
        self.logout_button.setToolTip("Logout")

        self.self_fingerprint_button = QToolButton()
        self.self_fingerprint_button.setObjectName("identityFingerprintButton")
        self.self_fingerprint_button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
        self.self_fingerprint_button.setIcon(load_icon("fingerprint_qr.svg"))
        self.self_fingerprint_button.setIconSize(QSize(30, 30))
        self.self_fingerprint_button.setToolTip("Show your fingerprint")

        layout.addWidget(self.messages_button)
        layout.addWidget(self.contacts_and_friend_requests_button)
        layout.addStretch(1)
        layout.addWidget(self.self_fingerprint_button)
        layout.addSpacing(4)
        layout.addWidget(self.logout_button)

    def bind_messages_clicked(self, handler) -> None:
        self.messages_button.clicked.connect(handler)

    def bind_contacts_and_friend_requests_clicked(self, handler) -> None:
        self.contacts_and_friend_requests_button.clicked.connect(handler)

    def bind_logout_clicked(self, handler) -> None:
        self.logout_button.clicked.connect(handler)

    def bind_self_fingerprint_clicked(self, handler) -> None:
        self.self_fingerprint_button.clicked.connect(handler)

    def update_section_button_selection(self, section: MainWindowSidebarSection) -> None:
        for target_section, button in self.section_buttons.items():
            button.setChecked(section == target_section)
