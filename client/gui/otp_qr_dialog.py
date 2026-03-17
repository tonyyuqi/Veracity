import io

import qrcode  # pyright: ignore[reportMissingImports,reportMissingModuleSource]
from PySide6.QtCore import Qt  # pyright: ignore[reportMissingImports]
from PySide6.QtGui import QPixmap  # pyright: ignore[reportMissingImports]
from PySide6.QtWidgets import (  # pyright: ignore[reportMissingImports]
    QDialog,
    QLabel,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)


class OTPQRDialog(QDialog):
    def __init__(self, otp_uri: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._otp_uri = otp_uri
        self.setWindowTitle("Scan OTP QR Code")
        self.setModal(True)
        self.resize(360, 420)
        self._setup_ui()

    def _setup_ui(self) -> None:
        qr_pixmap = self._build_qr_pixmap(self._otp_uri)
        if qr_pixmap is None:
            QMessageBox.warning(self, "Register", "Register succeeded, but failed to generate OTP QR code.")
            self.reject()
            return

        title_label = QLabel("Scan this QR code with your authenticator app.")
        title_label.setWordWrap(True)

        qr_label = QLabel()
        qr_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        qr_label.setPixmap(
            qr_pixmap.scaled(
                260, 260,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        )

        uri_label = QLabel(self._otp_uri)
        uri_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        uri_label.setWordWrap(True)

        close_button = QPushButton("Done")
        close_button.setObjectName("primaryButton")
        close_button.clicked.connect(self.accept)

        layout = QVBoxLayout()
        layout.addWidget(title_label)
        layout.addWidget(qr_label)
        layout.addWidget(uri_label)
        layout.addWidget(close_button)
        self.setLayout(layout)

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
