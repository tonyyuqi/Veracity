from PySide6.QtCore import Qt  # pyright: ignore[reportMissingImports]
from PySide6.QtGui import QIntValidator  # pyright: ignore[reportMissingImports]
from PySide6.QtWidgets import (  # pyright: ignore[reportMissingImports]
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QSpacerItem,
    QVBoxLayout,
    QWidget,
)


class OTPWindow(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("OTP Verification")
        self.setFixedSize(400, 150)
        self.setWindowFlag(Qt.WindowType.WindowMaximizeButtonHint, False)

        title = QLabel("Please enter OTP")
        title.setObjectName("otpTitle")

        self.otp_input = QLineEdit()
        self.otp_input.setPlaceholderText("Enter OTP code")
        self.otp_input.setValidator(QIntValidator(0, 999999, self))
        self.otp_input.setMaxLength(6)

        self.back_button = QPushButton("Back to Login")
        self.continue_button = QPushButton("Continue")
        self.back_button.setObjectName("secondaryButton")
        self.continue_button.setObjectName("primaryButton")
        self.continue_button.setDefault(True)

        button_layout = QHBoxLayout()
        button_layout.addWidget(self.back_button, 1)
        button_layout.addWidget(self.continue_button, 1)

        layout = QVBoxLayout()
        layout.addWidget(title)
        layout.addSpacerItem(QSpacerItem(0, 5, QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Fixed))
        layout.addWidget(self.otp_input)
        layout.addSpacerItem(QSpacerItem(0, 12, QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Fixed))
        layout.addLayout(button_layout)
        self.setLayout(layout)

    def get_otp(self) -> str:
        return self.otp_input.text()

    def display_auth_result(self, is_success: bool, message: str) -> None:
        if not is_success:
            QMessageBox.warning(self, "OTP Failed", message)

    def clear_otp(self) -> None:
        self.otp_input.clear()

    def keyPressEvent(self, event) -> None:
        key = event.key()
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.continue_button.click()
            return
        if key == Qt.Key.Key_Escape:
            self.back_button.click()
            return
        super().keyPressEvent(event)
