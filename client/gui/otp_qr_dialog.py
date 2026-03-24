import io
from collections.abc import Callable
from urllib.parse import parse_qs, urlparse

import qrcode  # pyright: ignore[reportMissingImports,reportMissingModuleSource]
from PySide6.QtCore import Qt  # pyright: ignore[reportMissingImports]
from PySide6.QtGui import QPixmap  # pyright: ignore[reportMissingImports]
from PySide6.QtWidgets import (  # pyright: ignore[reportMissingImports]
    QApplication,
    QDialog,
    QFrame,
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


class OTPQRDialog(QDialog):
    def __init__(
        self,
        otp_uri: str,
        otp_verifier: Callable[[str], tuple[bool, str]] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._otp_uri = otp_uri
        self._first_otp_input: QLineEdit | None = None
        self._otp_verifier = otp_verifier
        self.setWindowTitle("Set up 2-Step Verification")
        self.setModal(True)
        self.setFixedSize(420, 560)
        self.setWindowFlag(Qt.WindowType.WindowMaximizeButtonHint, False)
        self._setup_ui()

    def _setup_ui(self) -> None:
        qr_pixmap = self._build_qr_pixmap(self._otp_uri)
        if qr_pixmap is None:
            QMessageBox.warning(self, "Register", "Register succeeded, but failed to generate OTP QR code.")
            self.reject()
            return

        title_label = QLabel("Turn on 2-Step Verification")
        title_label.setWordWrap(True)
        title_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title_font = title_label.font()
        title_font.setPointSize(17)
        title_font.setBold(True)
        title_label.setFont(title_font)

        subtitle_label = QLabel("Open authenticator app and choose scan barcode.")
        subtitle_label.setWordWrap(True)
        subtitle_label.setAlignment(Qt.AlignmentFlag.AlignCenter)

        qr_label = QLabel(self)
        qr_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        qr_label.setPixmap(
            qr_pixmap.scaled(
                240,
                240,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        )
        qr_label.setFixedSize(260, 260)
        qr_label.setStyleSheet("background-color: #ffffff; border: 1px solid #d4d4d4; border-radius: 12px;")

        continue_button = QPushButton("Continue")
        continue_button.setObjectName("primaryButton")
        continue_button.setMinimumHeight(34)
        continue_button.setDefault(True)
        continue_button.clicked.connect(self._handle_continue_clicked)

        divider_layout = QHBoxLayout()
        left_line = QFrame()
        left_line.setFrameShape(QFrame.Shape.HLine)
        left_line.setFrameShadow(QFrame.Shadow.Sunken)
        right_line = QFrame()
        right_line.setFrameShape(QFrame.Shape.HLine)
        right_line.setFrameShadow(QFrame.Shadow.Sunken)
        divider_text = QLabel("OR enter the code manually")
        divider_text.setAlignment(Qt.AlignmentFlag.AlignCenter)
        divider_layout.addWidget(left_line, 1)
        divider_layout.addSpacing(8)
        divider_layout.addWidget(divider_text)
        divider_layout.addSpacing(8)
        divider_layout.addWidget(right_line, 1)

        manual_code = self._extract_manual_code(self._otp_uri)
        code_display = QLineEdit()
        code_display.setReadOnly(True)
        code_display.setText(manual_code or self._otp_uri)
        code_display.setCursorPosition(0)

        copy_button = QPushButton("Copy")
        copy_button.setObjectName("secondaryButton")
        copy_button.setFixedWidth(72)
        copy_button.clicked.connect(lambda: QApplication.clipboard().setText(code_display.text()))

        manual_code_layout = QHBoxLayout()
        manual_code_layout.addWidget(code_display, 1)
        manual_code_layout.addWidget(copy_button)

        verify_divider_layout = QHBoxLayout()
        verify_left_line = QFrame()
        verify_left_line.setFrameShape(QFrame.Shape.HLine)
        verify_left_line.setFrameShadow(QFrame.Shadow.Sunken)
        verify_right_line = QFrame()
        verify_right_line.setFrameShape(QFrame.Shape.HLine)
        verify_right_line.setFrameShadow(QFrame.Shadow.Sunken)
        verify_divider_text = QLabel("Then enter the 6-digit OTP for the first time")
        verify_divider_text.setAlignment(Qt.AlignmentFlag.AlignCenter)
        verify_divider_layout.addWidget(verify_left_line, 1)
        verify_divider_layout.addSpacing(8)
        verify_divider_layout.addWidget(verify_divider_text)
        verify_divider_layout.addSpacing(8)
        verify_divider_layout.addWidget(verify_right_line, 1)

        self._first_otp_input = QLineEdit()
        self._first_otp_input.setPlaceholderText("Enter 6-digit code from authenticator")
        self._first_otp_input.setMaxLength(6)
        self._first_otp_input.setFixedHeight(34)

        layout = QVBoxLayout()
        layout.setContentsMargins(24, 18, 24, 20)
        layout.setSpacing(12)
        layout.addStretch(1)
        layout.addWidget(title_label)
        layout.addWidget(subtitle_label)
        layout.addSpacing(6)
        layout.addWidget(qr_label, 0, Qt.AlignmentFlag.AlignCenter)
        layout.addSpacing(10)
        layout.addLayout(divider_layout)
        layout.addLayout(manual_code_layout)
        layout.addLayout(verify_divider_layout)
        layout.addWidget(self._first_otp_input)
        layout.addSpacing(2)
        layout.addWidget(continue_button)
        layout.addStretch(1)
        self.setLayout(layout)

    def _handle_continue_clicked(self) -> None:
        if self._first_otp_input is None:
            return
        otp_code = self._first_otp_input.text().strip()
        if len(otp_code) != 6 or not otp_code.isdigit():
            QMessageBox.warning(self, "Invalid OTP", "Please enter a valid 6-digit OTP code.")
            self._first_otp_input.setFocus()
            self._first_otp_input.selectAll()
            return
        if self._otp_verifier is not None:
            is_verified, verify_message = self._otp_verifier(otp_code)
            if not is_verified:
                QMessageBox.warning(self, "OTP Verification Failed", verify_message or "OTP verification failed.")
                self._first_otp_input.setFocus()
                self._first_otp_input.selectAll()
                return
        self.accept()

    @staticmethod
    def _extract_manual_code(otp_uri: str) -> str | None:
        query = parse_qs(urlparse(otp_uri).query)
        secret_values = query.get("secret")
        if not secret_values:
            return None
        cleaned_secret = secret_values[0].replace(" ", "").replace("=", "").upper()
        if not cleaned_secret:
            return None
        return "-".join(cleaned_secret[i:i + 4] for i in range(0, len(cleaned_secret), 4))

    @staticmethod
    def _build_qr_pixmap(otp_uri: str) -> QPixmap | None:
        qr_image = qrcode.make(otp_uri)
        image_buffer = io.BytesIO()
        qr_image.save(image_buffer, format="PNG")
        image_data = image_buffer.getvalue()

        qr_pixmap = QPixmap()
        if not qr_pixmap.loadFromData(image_data):
            return None
        return qr_pixmap
