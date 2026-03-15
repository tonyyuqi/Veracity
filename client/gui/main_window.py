from PySide6.QtWidgets import QWidget  # pyright: ignore[reportMissingImports]


class MainWindow(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Veracity Messenger")

    def open(self) -> None:
        self.show()
        self.showMaximized()
        self.raise_()
        self.activateWindow()
