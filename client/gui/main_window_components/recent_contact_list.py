from PySide6.QtWidgets import (  # pyright: ignore[reportMissingImports]
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)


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

        self.search_input = QLineEdit()
        self.search_input.setObjectName("conversationSearchInput")
        self.search_input.setPlaceholderText("Search conversations")
        self.search_input.setClearButtonEnabled(True)
        search_layout.addWidget(self.search_input)

        self.contacts_list = QListWidget()
        self.contacts_list.setObjectName("conversationList")
        self.contacts_list.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

        layout.addWidget(search_container)
        layout.addWidget(self.contacts_list)

    def bind_search_changed(self, handler) -> None:
        self.search_input.textChanged.connect(handler)

    def bind_contact_selected(self, handler) -> None:
        self.contacts_list.currentTextChanged.connect(handler)

    def set_contacts(self, contact_names: list[str], selected_contact: str = "") -> None:
        self.contacts_list.clear()
        selected_row = -1
        for contact_name in contact_names:
            item = QListWidgetItem(contact_name)
            self.contacts_list.addItem(item)
            if selected_contact and contact_name == selected_contact:
                selected_row = self.contacts_list.count() - 1

        if self.contacts_list.count() > 0:
            self.contacts_list.setCurrentRow(selected_row if selected_row >= 0 else 0)

    def get_search_text(self) -> str:
        return self.search_input.text()
