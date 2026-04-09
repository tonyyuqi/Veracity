from collections.abc import Callable

from gui.otp_qr_dialog import OTPQRDialog
from PySide6.QtWidgets import (  # pyright: ignore[reportMissingImports]
    QFormLayout,
    QHBoxLayout,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)


class RegisterWindow(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Register")
        self.resize(420, 160)

        self.username_input = QLineEdit()
        self.username_input.setPlaceholderText("Enter username")

        self.password_input = QLineEdit()
        self.password_input.setPlaceholderText("Enter password")
        self.password_input.setEchoMode(QLineEdit.EchoMode.Password)

        self.confirm_password_input = QLineEdit()
        self.confirm_password_input.setPlaceholderText("Confirm password")
        self.confirm_password_input.setEchoMode(QLineEdit.EchoMode.Password)

        self.register_button = QPushButton("Register")
        self.cancel_button = QPushButton("Cancel")
        self.cancel_button.setObjectName("secondaryButton")
        self.register_button.setObjectName("primaryButton")
        self.register_button.setDefault(True)

        button_layout = QHBoxLayout()
        button_layout.addWidget(self.cancel_button, 1)
        button_layout.addWidget(self.register_button, 1)

        form_layout = QFormLayout()
        form_layout.addRow("Username:", self.username_input)
        form_layout.addRow("Password:", self.password_input)
        form_layout.addRow("Confirm Password:", self.confirm_password_input)

        layout = QVBoxLayout()
        layout.addLayout(form_layout)
        layout.addLayout(button_layout)
        self.setLayout(layout)

        self.cancel_button.clicked.connect(self.close)
        self.username_input.returnPressed.connect(self.register_button.click)
        self.password_input.returnPressed.connect(self.register_button.click)
        self.confirm_password_input.returnPressed.connect(self.register_button.click)

    def get_registration_data(self) -> tuple[str, str, str]:
        return (
            self.username_input.text(),
            self.password_input.text(),
            self.confirm_password_input.text(),
        )

    def display_register_result(self,
        is_success: bool,
        message: str,
        otp_uri: str | None = None,
        otp_verifier: Callable[[str], tuple[bool, str]] | None = None,
    ) -> None:
        if is_success:
            if otp_uri:
                self.close()
                OTPQRDialog(otp_uri=otp_uri, otp_verifier=otp_verifier, parent=None).exec()
            else:
                QMessageBox.information(self, "Register", message)
                self.close()
        else:
            QMessageBox.warning(self, "Register Failed", message)

