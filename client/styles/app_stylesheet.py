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

QPushButton#friendRequestAcceptButton {
    color: #ffffff;
    border: 1px solid #2e7d32;
    background-color: qlineargradient(
        x1: 0, y1: 0, x2: 0, y2: 1,
        stop: 0 #9fe6b1,
        stop: 0.48 #5fc97a,
        stop: 0.49 #3eaf5f,
        stop: 1 #2c914a
    );
}

QPushButton#friendRequestAcceptButton:hover {
    border: 1px solid #25692a;
    background-color: qlineargradient(
        x1: 0, y1: 0, x2: 0, y2: 1,
        stop: 0 #b0efbf,
        stop: 0.48 #71d58b,
        stop: 0.49 #4fbd6f,
        stop: 1 #39a659
    );
}

QPushButton#friendRequestAcceptButton:pressed {
    border: 1px solid #215d25;
    color: #eaffea;
    padding-top: 4px;
    padding-bottom: 2px;
    background-color: qlineargradient(
        x1: 0, y1: 0, x2: 0, y2: 1,
        stop: 0 #2c914a,
        stop: 0.45 #3eaf5f,
        stop: 0.46 #5fc97a,
        stop: 1 #9fe6b1
    );
}

QPushButton#friendRequestDeclineButton,
QPushButton#destructiveButton {
    color: #ffffff;
    border: 1px solid #a42a2a;
    background-color: qlineargradient(
        x1: 0, y1: 0, x2: 0, y2: 1,
        stop: 0 #f4a5a1,
        stop: 0.48 #e76a62,
        stop: 0.49 #d94b43,
        stop: 1 #bf342d
    );
}

QPushButton#friendRequestDeclineButton:hover,
QPushButton#destructiveButton:hover {
    border: 1px solid #8f2424;
    background-color: qlineargradient(
        x1: 0, y1: 0, x2: 0, y2: 1,
        stop: 0 #f7b5b1,
        stop: 0.48 #ee7e76,
        stop: 0.49 #e15f57,
        stop: 1 #ca433b
    );
}

QPushButton#friendRequestDeclineButton:pressed,
QPushButton#destructiveButton:pressed {
    border: 1px solid #7a1e1e;
    color: #ffecec;
    padding-top: 4px;
    padding-bottom: 2px;
    background-color: qlineargradient(
        x1: 0, y1: 0, x2: 0, y2: 1,
        stop: 0 #bf342d,
        stop: 0.45 #d94b43,
        stop: 0.46 #e76a62,
        stop: 1 #f4a5a1
    );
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

QSplitter::handle {
    background-color: #d7d7d7;
}

QSplitter::handle:horizontal {
    width: 1px;
    margin: 0;
    border: none;
}

QWidget#mainWindowRoot {
    background-color: #d9d9d9;
}

QFrame#sourceListPanel {
    border-right: none;
    background-color: qlineargradient(
        x1: 0, y1: 0, x2: 0, y2: 1,
        stop: 0 #c8ccd3,
        stop: 1 #aab0b9
    );
}

QToolButton#sectionButton {
    min-width: 30px;
    max-width: 30px;
    min-height: 30px;
    max-height: 30px;
    padding: 4px;
    border-radius: 6px;
    border: 1px solid transparent;
    color: #1e1e1e;
    background-color: transparent;
}

QToolButton#sectionButton:hover {
    border: 1px solid #96a0ad;
    background-color: rgba(255, 255, 255, 0.35);
}

QToolButton#sectionButton:checked {
    border: 1px solid #6f7784;
    color: #ffffff;
    background-color: qlineargradient(
        x1: 0, y1: 0, x2: 0, y2: 1,
        stop: 0 #8d98a7,
        stop: 1 #6e7787
    );
}

QToolButton#logoutButton {
    min-width: 30px;
    max-width: 30px;
    min-height: 30px;
    max-height: 30px;
    padding: 4px;
    border-radius: 6px;
    border: 1px solid transparent;
    background-color: transparent;
}

QToolButton#logoutButton:hover {
    border: 1px solid #d66772;
    background-color: rgba(255, 90, 110, 0.12);
}

QToolButton#logoutButton:pressed {
    border: 1px solid #b9515d;
    background-color: rgba(255, 90, 110, 0.2);
}

QToolButton#identityFingerprintButton {
    min-width: 30px;
    max-width: 30px;
    min-height: 30px;
    max-height: 30px;
    padding: 4px;
    border-radius: 8px;
    border: 1px solid transparent;
    background-color: rgba(255, 255, 255, 0.22);
}

QToolButton#identityFingerprintButton:hover {
    border: 1px solid #5a8bf9;
    background-color: rgba(87, 132, 255, 0.18);
}

QToolButton#identityFingerprintButton:pressed {
    border: 1px solid #3c6fd9;
    background-color: rgba(87, 132, 255, 0.28);
}

QStackedWidget#listStack {
    border-right: none;
    background-color: #f6f6f6;
}

QLineEdit#conversationSearchInput {
    min-height: 24px;
}

QListWidget#conversationList,
QListWidget#friendRequestList {
    border: none;
    padding: 0;
    outline: none;
    background-color: #f6f6f6;
}

QListWidget#conversationList::item,
QListWidget#friendRequestList::item {
    min-height: 36px;
    padding: 7px 12px;
    border-bottom: 1px solid #e6e6e6;
}

QListWidget#conversationList::item:selected,
QListWidget#friendRequestList::item:selected {
    color: #ffffff;
    border-bottom: 1px solid #3d6ba8;
    background-color: qlineargradient(
        x1: 0, y1: 0, x2: 0, y2: 1,
        stop: 0 #7aaef6,
        stop: 1 #3c83e8
    );
}

QFrame#detailPanel {
    background-color: #ffffff;
}

QWidget#messageComposerContainer {
    border-top: 1px solid #d3d3d3;
    background-color: #f6f6f6;
}

QLineEdit#messageComposerInput {
    background-color: #ffffff;
}

QPushButton#messageSendButton {
    min-height: 28px;
    max-height: 28px;
    min-width: 36px;
    max-width: 36px;
    padding: 0;
    font-size: 17px;
    font-weight: 600;
}

QLabel#detailPanelTitle {
    font-size: 18px;
    font-weight: 600;
    color: #2c2c2c;
}

QLabel#detailPanelSubtitle {
    font-size: 13px;
    color: #818181;
}

QWidget#chatDetailPanel {
    background-color: #ffffff;
}

QWidget#chatHeader {
    border-bottom: 1px solid #dcdcdc;
    background-color: #f7f7f7;
}

QLabel#chatHeaderTitle {
    font-size: 15px;
    font-weight: 600;
    color: #2e2e2e;
    background-color: transparent;
}

QToolButton#timedSelfDestructButton {
    min-width: 32px;
    max-width: 32px;
    min-height: 32px;
    max-height: 32px;
    padding: 0;
    border-radius: 5px;
    border: 1px solid #cbcbcb;
    background-color: #f4f4f4;
}

QToolButton#timedSelfDestructButton:hover {
    border: 1px solid #adadad;
    background-color: #ffffff;
}

QToolButton#timedSelfDestructButton:pressed {
    border: 1px solid #999999;
    background-color: #e7e7e7;
}

QToolButton#timedSelfDestructButton::menu-indicator {
    image: none;
    width: 0;
}

QMenu#timedSelfDestructMenu {
    border: 1px solid #b8b8b8;
    border-radius: 6px;
    padding: 5px;
    color: #1f1f1f;
    background-color: #f6f6f6;
}

QMenu#timedSelfDestructMenu::item {
    margin: 1px 0;
    padding: 4px 14px 4px 26px;
    border: 1px solid transparent;
    border-radius: 4px;
    background-color: transparent;
}

QMenu#timedSelfDestructMenu::item:selected {
    border: 1px solid #5b8fd8;
    color: #ffffff;
    background-color: qlineargradient(
        x1: 0, y1: 0, x2: 0, y2: 1,
        stop: 0 #7fb4ff,
        stop: 1 #4f8fe6
    );
}

QMenu#timedSelfDestructMenu::item:disabled {
    color: #8f8f8f;
}

QMenu#timedSelfDestructMenu::indicator {
    width: 12px;
    height: 12px;
    left: 7px;
}

QMenu#conversationContactContextMenu {
    border: 1px solid #b8b8b8;
    border-radius: 6px;
    padding: 5px;
    color: #1f1f1f;
    background-color: #f6f6f6;
}

QMenu#conversationContactContextMenu::item {
    min-width: 128px;
    margin: 1px 0;
    padding: 4px 14px;
    border: 1px solid transparent;
    border-radius: 4px;
    background-color: transparent;
}

QMenu#conversationContactContextMenu::item:selected {
    border: 1px solid #5b8fd8;
    color: #ffffff;
    background-color: qlineargradient(
        x1: 0, y1: 0, x2: 0, y2: 1,
        stop: 0 #7fb4ff,
        stop: 1 #4f8fe6
    );
}

QMenu#conversationContactContextMenu::item:disabled {
    color: #8f8f8f;
}

QScrollArea#chatTimelineScroll {
    border: none;
    background-color: #eceff3;
}

QPushButton#chatLoadOlderButton {
    min-width: 160px;
    margin: 10px 0 6px 0;
    padding: 5px 12px;
    border: 1px solid #c3cad4;
    border-radius: 12px;
    color: #445066;
    background-color: #f7f9fc;
}

QPushButton#chatLoadOlderButton:hover {
    border: 1px solid #9eb0c6;
    background-color: #ffffff;
}

QPushButton#chatLoadOlderButton:pressed {
    border: 1px solid #879ab2;
    background-color: #edf2f7;
}

QWidget#chatTimeline {
    background-color: #eceff3;
}

QWidget#chatRow {
    background-color: transparent;
}

QLabel#chatTimestamp,
QLabel#chatDefaultMark {
    padding: 2px 8px;
    border-radius: 7px;
    font-size: 11px;
    color: #6f6f6f;
    background-color: rgba(255, 255, 255, 0.68);
}

QLabel#chatAcceptedMark {
    padding: 2px 8px;
    border-radius: 7px;
    font-size: 11px;
    color: #14532d;
    background-color: #dcfce7;
}

QLabel#chatRejectedMark {
    padding: 2px 8px;
    border-radius: 7px;
    font-size: 11px;
    color: #b33a3a;
    background-color: rgba(255, 228, 228, 0.92);
}

QWidget#chatMessageRequestPrompt {
    min-width: 420px;
    max-width: 520px;
    background-color: rgba(94, 110, 132, 0.98);
    border: 1px solid rgba(74, 90, 111, 0.98);
    border-radius: 22px;
}

QWidget#chatMessageRequestPrompt {
    outline: none;
}

QWidget#chatMessageRequestPromptPanel {
    border: 2px solid #f4f8fd;
    border-radius: 18px;
    background-color: rgba(198, 209, 222, 0.99);
}

QLabel#chatMessageRequestPromptTitle {
    font-size: 16px;
    font-weight: 600;
    color: #2f3a4b;
    background-color: transparent;
}

QLabel#chatMessageRequestPromptText {
    font-size: 13px;
    color: #556275;
    background-color: transparent;
}

QLabel#chatBubbleIncoming {
    padding: 7px 11px;
    border: 1px solid #d3d4d8;
    border-radius: 14px;
    color: #262626;
    background-color: #ffffff;
}

QLabel#chatBubbleOutgoing {
    padding: 7px 11px;
    border: 1px solid #5f9ff7;
    border-radius: 14px;
    color: #ffffff;
    background-color: #5f9ff7;
}

QLabel#chatBubbleOutgoingRejected {
    padding: 7px 11px;
    border: 1px solid #d56a6a;
    border-radius: 14px;
    color: #ffffff;
    background-color: #d95a5a;
}

QLabel#chatMessageStatus {
    padding: 0 4px;
    font-size: 11px;
    color: #999999;
    background-color: transparent;
}

QLabel#chatMessageStatusRejected {
    padding: 0 4px;
    font-size: 11px;
    color: #c54b4b;
    background-color: transparent;
}

QWidget#contactDetailPanel,
QWidget#friendRequestDetailPanel {
    background-color: #ffffff;
}

QLabel#contactDetailUsername {
    font-size: 18px;
    font-weight: 600;
    color: #2c2c2c;
}

QLabel#friendRequestDetailText {
    font-size: 15px;
    color: #2c2c2c;
}

QLabel#otpCell {
    min-width: 40px;
    max-width: 40px;
    min-height: 40px;
    max-height: 40px;
    border: 1px solid #9c9c9c;
    border-radius: 5px;
    font-size: 18px;
    font-weight: 600;
    color: #1a1a1a;
    background-color: #fbfbfb;
}

QLabel#otpCellActive {
    min-width: 40px;
    max-width: 40px;
    min-height: 40px;
    max-height: 40px;
    border: 1px solid #6f95cf;
    border-radius: 5px;
    font-size: 18px;
    font-weight: 600;
    color: #1a1a1a;
    background-color: #fbfbfb;
}
"""
