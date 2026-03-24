from PySide6.QtCore import Qt, Signal  # pyright: ignore[reportMissingImports]
from PySide6.QtGui import QKeyEvent, QKeySequence  # pyright: ignore[reportMissingImports]
from PySide6.QtWidgets import QHBoxLayout, QLabel, QWidget  # pyright: ignore[reportMissingImports]


class OTPDigitInput(QWidget):
    """Six-digit OTP input: sequential fill, backspace to delete, no cursor/selection/paste."""

    filled = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._digits: list[str] = []
        self._cells: list[QLabel] = []
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._build()

    def _build(self) -> None:
        layout = QHBoxLayout()
        layout.setSpacing(8)
        layout.setContentsMargins(0, 0, 0, 0)
        for _ in range(6):
            cell = QLabel("-")
            cell.setAlignment(Qt.AlignmentFlag.AlignCenter)
            cell.setObjectName("otpCell")
            self._cells.append(cell)
            layout.addWidget(cell)
        self.setLayout(layout)
        self._refresh_active()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.matches(QKeySequence.StandardKey.Paste) or event.matches(QKeySequence.StandardKey.Copy) or event.matches(QKeySequence.StandardKey.SelectAll):
            return
        key = event.key()
        if key in (Qt.Key.Key_Backspace, Qt.Key.Key_Delete) and self._digits:
            self._digits.pop()
            self._cells[len(self._digits)].setText("-")
            self._refresh_active()
            return
        text = event.text()
        if text.isdigit() and len(self._digits) < 6:
            self._cells[len(self._digits)].setText(text)
            self._digits.append(text)
            self._refresh_active()
            if len(self._digits) == 6:
                self.filled.emit()
            return
        super().keyPressEvent(event)

    def _refresh_active(self) -> None:
        for i, cell in enumerate(self._cells):
            name = "otpCellActive" if i == len(self._digits) else "otpCell"
            if cell.objectName() != name:
                cell.setObjectName(name)
                cell.style().unpolish(cell)
                cell.style().polish(cell)

    def contextMenuEvent(self, _event) -> None:  # noqa: ANN001
        pass

    def get_otp(self) -> str:
        return "".join(self._digits)

    def clear_otp(self) -> None:
        self._digits.clear()
        for cell in self._cells:
            cell.setText("-")
        self._refresh_active()
