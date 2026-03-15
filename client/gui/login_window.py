from PySide6.QtWidgets import (  # pyright: ignore[reportMissingImports]
    QFormLayout,
    QHBoxLayout,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)


class LoginWindow(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Login")
        self.resize(360, 120)

        self.username_input = QLineEdit()
        self.username_input.setPlaceholderText("Enter username")

        self.password_input = QLineEdit()
        self.password_input.setPlaceholderText("Enter password")
        self.password_input.setEchoMode(QLineEdit.EchoMode.Password)

        self.register_button = QPushButton("Register")
        self.login_button = QPushButton("Login")
        self.register_button.setObjectName("secondaryButton")
        self.login_button.setObjectName("primaryButton")
        self.login_button.setDefault(True)
        self.username_input.returnPressed.connect(self.login_button.click)
        self.password_input.returnPressed.connect(self.login_button.click)
        button_layout = QHBoxLayout()
        button_layout.addWidget(self.register_button, 1)
        button_layout.addWidget(self.login_button, 1)

        form = QFormLayout()
        form.addRow("Username:", self.username_input)
        form.addRow("Password:", self.password_input)

        layout = QVBoxLayout()
        layout.addLayout(form)
        layout.addLayout(button_layout)
        self.setLayout(layout)

    def get_credentials(self) -> tuple[str, str]:
        return self.username_input.text(), self.password_input.text()

    def display_auth_result(self, is_success: bool, message: str) -> None:
        if is_success:
            QMessageBox.information(self, "Login Clicked", message)
        else:
            QMessageBox.warning(self, "Login Failed", message)
