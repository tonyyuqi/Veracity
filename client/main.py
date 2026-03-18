import logging

from PySide6.QtWidgets import QApplication  # pyright: ignore[reportMissingImports]

from controllers.auth_controller import AuthController
from styles.app_stylesheet import APP_STYLESHEET


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    application = QApplication([])
    application.setStyleSheet(APP_STYLESHEET)

    auth_controller = AuthController()
    auth_controller.start()

    application.exec()


if __name__ == "__main__":
    main()
