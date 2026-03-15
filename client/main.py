from PySide6.QtWidgets import QApplication  # pyright: ignore[reportMissingImports]
from controllers.auth_controller import AuthController
from gui.login_window import LoginWindow


def main():
    app = QApplication([])
    window = LoginWindow()
    auth_controller = AuthController(window)
    window.auth_controller = auth_controller
    window.show()

    app.exec()


if __name__ == "__main__":
    main()
