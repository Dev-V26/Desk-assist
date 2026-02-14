# app.py
import os
import sys
import time

from PySide6 import QtCore, QtGui, QtWidgets

from config import GEMINI_API_KEY
from friday.theme import Theme
from friday.waveform import Waveform
from friday.agent import VoiceAgent


class MainWindow(QtWidgets.QWidget):
    # thread-safe bridge from agent thread -> GUI
    levelSignal = QtCore.Signal(float)

    def __init__(self):
        super().__init__()
        self.setWindowTitle("Friday AI")
        self.resize(900, 640)
        self._apply_style()

        # ---------- header ----------
        title = QtWidgets.QLabel("Friday AI")
        title.setAlignment(QtCore.Qt.AlignCenter)
        title.setStyleSheet(f"font-size:28px; font-weight:800; color:{Theme.text}")

        subtitle = QtWidgets.QLabel(
            "Listening animation above • What you say appears below"
        )
        subtitle.setAlignment(QtCore.Qt.AlignCenter)
        subtitle.setStyleSheet(f"font-size:13px; color:{Theme.text_sub}")

        # ---------- card ----------
        card = QtWidgets.QFrame()
        card.setObjectName("card")
        card.setStyleSheet(
            f"""
            #card {{
                background-color: {Theme.card};
                border: 1px solid {Theme.border};
                border-radius: 16px;
            }}
        """
        )
        cardLay = QtWidgets.QVBoxLayout(card)
        cardLay.setContentsMargins(16, 16, 16, 16)
        cardLay.setSpacing(10)

        # waveform
        self.wave = Waveform(bars=42)
        cardLay.addWidget(self.wave)

        # live user line
        liveRow = QtWidgets.QHBoxLayout()
        liveLbl = QtWidgets.QLabel("User (live):")
        liveLbl.setStyleSheet(f"color:{Theme.text}; font-weight:600;")
        self.liveText = QtWidgets.QLabel("—")
        self.liveText.setStyleSheet(f"color:{Theme.text_sub};")
        self.liveText.setTextInteractionFlags(QtCore.Qt.TextSelectableByMouse)
        liveRow.addWidget(liveLbl)
        liveRow.addWidget(self.liveText, 1)
        cardLay.addLayout(liveRow)

        # transcript
        trLbl = QtWidgets.QLabel("Transcript")
        trLbl.setStyleSheet(f"color:{Theme.text}; font-weight:700;")
        self.transcript = QtWidgets.QTextEdit()
        self.transcript.setReadOnly(True)
        self.transcript.setStyleSheet(
            f"""
            QTextEdit {{
                background-color: #10141d;
                border: 1px solid {Theme.border};
                border-radius: 10px;
                color: {Theme.text};
                padding: 8px;
                font-size: 13px;
            }}
        """
        )
        cardLay.addWidget(trLbl)
        cardLay.addWidget(self.transcript, 1)

        # controls
        self.btnStart = QtWidgets.QPushButton("Start")
        self.btnStop = QtWidgets.QPushButton("Stop")
        self.btnChat = QtWidgets.QPushButton("Open Chat Logs")
        self.btnGem = QtWidgets.QPushButton("Open Gemini Logs")

        for b in (self.btnStart, self.btnStop, self.btnChat, self.btnGem):
            b.setCursor(QtCore.Qt.PointingHandCursor)

        self.btnStart.setStyleSheet(
            "background:#36d399; color:#0b1512; font-weight:700; padding:10px 16px; border-radius:10px;"
        )
        self.btnStop.setStyleSheet(
            "background:#ef5b5b; color:white; font-weight:700; padding:10px 16px; border-radius:10px;"
        )
        secStyle = (
            f"background:{Theme.card}; color:{Theme.text}; border:1px solid {Theme.border}; "
            f"padding:10px 16px; border-radius:10px;"
        )
        self.btnChat.setStyleSheet(secStyle)
        self.btnGem.setStyleSheet(secStyle)

        ctrlRow1 = QtWidgets.QHBoxLayout()
        ctrlRow1.setSpacing(12)
        ctrlRow1.addWidget(self.btnStart, 1)
        ctrlRow1.addWidget(self.btnStop, 1)

        ctrlRow2 = QtWidgets.QHBoxLayout()
        ctrlRow2.setSpacing(12)
        ctrlRow2.addWidget(self.btnChat, 1)
        ctrlRow2.addWidget(self.btnGem, 1)

        # status pill
        self.status = QtWidgets.QLabel("Idle.")
        self.status.setAlignment(QtCore.Qt.AlignCenter)
        self.status.setStyleSheet(
            f"""
            background:{Theme.card};
            color:{Theme.text_sub};
            border:1px solid {Theme.border};
            padding:8px 12px; border-radius:999px;
        """
        )

        # root layout
        root = QtWidgets.QVBoxLayout(self)
        root.setContentsMargins(20, 16, 20, 16)
        root.setSpacing(10)
        root.addWidget(title)
        root.addWidget(subtitle)
        root.addSpacing(6)
        root.addWidget(card, 1)
        root.addSpacing(8)
        root.addLayout(ctrlRow1)
        root.addLayout(ctrlRow2)
        root.addSpacing(8)
        root.addWidget(self.status, alignment=QtCore.Qt.AlignCenter)

        # --- signal from agent -> waveform ---
        self.levelSignal.connect(self.wave.set_level, QtCore.Qt.QueuedConnection)

        # --- agent ---
        self.agent = VoiceAgent(gemini_api_key=GEMINI_API_KEY)
        self.agent.on_listening = self.on_listening
        self.agent.on_speaking = self.on_speaking
        self.agent.on_idle = self.on_idle
        self.agent.on_status = self.on_status
        self.agent.on_error = self.on_status
        self.agent.on_go_home = self.on_go_home
        self.agent.on_audio_level = self.on_audio_level
        self.agent.on_user_partial = self.on_user_partial
        self.agent.on_user_final = self.on_user_final

        # buttons
        self.btnStart.clicked.connect(self.agent.start)
        self.btnStop.clicked.connect(self.stop_agent)
        self.btnChat.clicked.connect(self.open_chat_logs)
        self.btnGem.clicked.connect(self.open_gemini_logs)

        self.wave.stop()

        # auto-start agent if you want
        self.agent.start()
        self.status.setText("Agent started. Say something to Friday.")

    # ---- agent -> UI slots ----
    @QtCore.Slot()
    def on_listening(self):
        self.wave.start()
        self.status.setText("Listening…")

    @QtCore.Slot()
    def on_speaking(self):
        self.wave.stop()
        self.status.setText("Speaking…")

    @QtCore.Slot()
    def on_idle(self):
        self.wave.stop()

    @QtCore.Slot(str)
    def on_status(self, msg: str):
        self.status.setText(msg)

    @QtCore.Slot()
    def on_go_home(self):
        """
        Called when agent says 'go back' (handle_go_back).
        - Stop waveform
        - Restore window if minimized
        - Bring Friday UI to front
        """
        self.wave.stop()
        self.showNormal()
        self.raise_()
        self.activateWindow()
        self.status.setText("Back to Home. Ready.")

    @QtCore.Slot(str)
    def on_user_partial(self, text: str):
        self.liveText.setText(text)

    @QtCore.Slot(str)
    def on_user_final(self, text: str):
        self.liveText.setText("—")
        ts = time.strftime("%H:%M:%S")
        self.transcript.append(
            f"<span style='color:#9FA8BA'>[{ts}]</span> <b>You:</b> {QtGui.QGuiApplication.translate('', text)}"
        )

    @QtCore.Slot(float)
    def on_audio_level(self, lvl: float):
        self.levelSignal.emit(float(lvl))

    # ---- buttons ----
    @QtCore.Slot()
    def stop_agent(self):
        self.agent.stop()
        self.status.setText("Stopped.")
        self.wave.stop()

    @QtCore.Slot()
    def open_chat_logs(self):
        path = os.path.abspath("Chat Logs")
        if not os.path.exists(path):
            os.makedirs(path, exist_ok=True)
        os.startfile(path)

    @QtCore.Slot()
    def open_gemini_logs(self):
        path = os.path.abspath("Gemini")
        if not os.path.exists(path):
            os.makedirs(path, exist_ok=True)
        os.startfile(path)

    def _apply_style(self):
        self.setStyleSheet(
            f"""
            QWidget {{
                background: {Theme.bg};
                color:{Theme.text};
                font-family: 'Segoe UI', 'Inter', Arial;
            }}
        """
        )


def main():
    app = QtWidgets.QApplication(sys.argv)
    app.setStyle("Fusion")
    win = MainWindow()
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
