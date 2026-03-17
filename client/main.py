import logging

from PySide6.QtWidgets import QApplication  # pyright: ignore[reportMissingImports]

from controllers.auth_controller import AuthController
from gui.login_window import LoginWindow
from styles.app_stylesheet import APP_STYLESHEET


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    application = QApplication([])
    application.setStyleSheet(APP_STYLESHEET)

    login_window = LoginWindow()
    auth_controller = AuthController()

    auth_controller.bind(login_window)
    login_window.show()

    application.exec()


if __name__ == "__main__":
    main()
