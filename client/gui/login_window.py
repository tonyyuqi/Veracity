from PySide6.QtWidgets import (  # pyright: ignore[reportMissingImports]
    QFormLayout,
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
        self.resize(360, 180)

        self.username_input = QLineEdit()
        self.username_input.setPlaceholderText("Enter username")

        self.password_input = QLineEdit()
        self.password_input.setPlaceholderText("Enter password")
        self.password_input.setEchoMode(QLineEdit.EchoMode.Password)

        self.login_button = QPushButton("Login")

        form = QFormLayout()
        form.addRow("Username:", self.username_input)
        form.addRow("Password:", self.password_input)

        layout = QVBoxLayout()
        layout.addLayout(form)
        layout.addWidget(self.login_button)
        self.setLayout(layout)

    def get_credentials(self) -> tuple[str, str]:
        return self.username_input.text(), self.password_input.text()

    def show_login_error(self, message: str) -> None:
        QMessageBox.warning(self, "Login Failed", message)

    def show_login_success(self, message: str) -> None:
        QMessageBox.information(self, "Login Clicked", message)
