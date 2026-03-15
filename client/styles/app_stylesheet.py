APP_STYLESHEET = """
QWidget {
    font-family: "Lucida Grande", "Helvetica Neue", "Arial";
    font-size: 13px;
    color: #1f1f1f;
    background-color: #ececec;
}

QPushButton {
    min-height: 22px;
    padding: 3px 14px;
    border-radius: 6px;
    border: 1px solid #7b7b7b;
    color: #1d1d1d;
    font-weight: 500;
    background-color: qlineargradient(
        x1: 0, y1: 0, x2: 0, y2: 1,
        stop: 0 #fcfcfc,
        stop: 0.45 #f1f1f1,
        stop: 0.46 #e3e3e3,
        stop: 1 #cecece
    );
}

QPushButton:hover {
    border: 1px solid #6c6c6c;
    background-color: qlineargradient(
        x1: 0, y1: 0, x2: 0, y2: 1,
        stop: 0 #ffffff,
        stop: 0.45 #f7f7f7,
        stop: 0.46 #e9e9e9,
        stop: 1 #d8d8d8
    );
}

QPushButton:pressed {
    border: 1px solid #6a6a6a;
    padding-top: 4px;
    padding-bottom: 2px;
    background-color: qlineargradient(
        x1: 0, y1: 0, x2: 0, y2: 1,
        stop: 0 #c9c9c9,
        stop: 0.45 #d8d8d8,
        stop: 0.46 #e8e8e8,
        stop: 1 #f5f5f5
    );
}

QPushButton:disabled {
    color: #8a8a8a;
    border: 1px solid #ababab;
    background-color: #e5e5e5;
}

QPushButton#primaryButton {
    color: #ffffff;
    border: 1px solid #335ca2;
    background-color: qlineargradient(
        x1: 0, y1: 0, x2: 0, y2: 1,
        stop: 0 #9ec8ff,
        stop: 0.48 #5f9ef6,
        stop: 0.49 #3d84e7,
        stop: 1 #2f6ec6
    );
}

QPushButton#primaryButton:hover {
    border: 1px solid #2c558f;
    background-color: qlineargradient(
        x1: 0, y1: 0, x2: 0, y2: 1,
        stop: 0 #acd1ff,
        stop: 0.48 #6aa8fb,
        stop: 0.49 #4b90ef,
        stop: 1 #3a79cf
    );
}

QPushButton#primaryButton:pressed {
    border: 1px solid #294f85;
    color: #eaf2ff;
    padding-top: 4px;
    padding-bottom: 2px;
    background-color: qlineargradient(
        x1: 0, y1: 0, x2: 0, y2: 1,
        stop: 0 #2f6ec6,
        stop: 0.45 #3f84e6,
        stop: 0.46 #5f9ef6,
        stop: 1 #9ec8ff
    );
}

QPushButton#secondaryButton {
    color: #1d1d1d;
}

QPushButton#secondaryButton:hover {
    color: #141414;
}

QPushButton#secondaryButton:pressed {
    color: #101010;
}

QLineEdit {
    min-height: 22px;
    border: 1px solid #9c9c9c;
    border-radius: 5px;
    padding: 3px 8px;
    color: #1a1a1a;
    background-color: #fbfbfb;
}

QLineEdit:focus {
    border: 1px solid #6f95cf;
    background-color: #ffffff;
}
"""
