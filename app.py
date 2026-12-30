import os
import sys
import time
import threading
from pathlib import Path

import chess
import chess.engine
import mss
from PIL import Image, ImageQt
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QApplication, QWidget, QLabel, QPushButton, QVBoxLayout, QHBoxLayout,
    QLineEdit, QTextEdit, QSpinBox, QGroupBox, QMessageBox, QCheckBox
)

APP_NAME = "Chess AI"
START_FEN = chess.STARTING_FEN

def resource_path(relative):
    root = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return root / relative

def find_engine():
    candidates = [
        resource_path("engine/stockfish.exe"),
        resource_path("stockfish.exe"),
        Path(__file__).resolve().parent / "engine" / "stockfish.exe",
    ]
    for path in candidates:
        if path.exists():
            return str(path)
    return None

class ChessAI(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("CHESS AI")
        self.setWindowFlags(
            Qt.WindowType.Window |
            Qt.WindowType.WindowStaysOnTopHint
        )
        self.setMinimumSize(370, 520)
        self.resize(410, 600)
        self.engine = None
        self.monitoring = False
        self.last_capture = None
        self.last_position_signature = None

        self.setStyleSheet("""
            QWidget { background: #11151d; color: #edf2f7; font-family: Segoe UI; }
            QGroupBox { border: 1px solid #303948; border-radius: 9px; margin-top: 10px; padding: 10px; font-weight: 600; }
            QGroupBox::title { subcontrol-origin: margin; left: 10px; padding: 0 4px; color: #aebbd0; }
            QLabel#muted { color: #9aa8bc; }
            QLineEdit, QTextEdit, QSpinBox { background: #1b2330; border: 1px solid #344154; border-radius: 6px; padding: 7px; color: #f4f7fb; }
            QPushButton { background: #263449; border: 1px solid #3b506c; border-radius: 7px; padding: 9px 12px; font-weight: 600; }
            QPushButton:hover { background: #31445e; }
            QPushButton#primary { background: #168653; border-color: #20a36a; }
            QPushButton#primary:hover { background: #1a9b60; }
        """)

        root = QVBoxLayout(self)
        root.setSpacing(10)

        header = QHBoxLayout()
        title = QLabel("♟  CHESS AI")
        title.setStyleSheet("font-size: 20px; font-weight: 800; letter-spacing: 1px;")
        self.monitor_badge = QLabel("● MONITOR OFF")
        self.monitor_badge.setStyleSheet("color: #f0b45c; font-size: 10px; font-weight: 700;")
        header.addWidget(title)
        header.addStretch()
        header.addWidget(self.monitor_badge)
        root.addLayout(header)

        intro = QLabel("Floating practice analyzer · local engine")
        intro.setObjectName("muted")
        root.addWidget(intro)

        screen_box = QGroupBox("SCREEN PREVIEW")
        screen_layout = QVBoxLayout(screen_box)
        self.preview = QLabel("Screen capture is off")
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview.setMinimumHeight(150)
        self.preview.setStyleSheet("background:#080b10; border:1px solid #263243; border-radius:6px; color:#718096;")
        screen_layout.addWidget(self.preview)
        controls = QHBoxLayout()
        self.monitor_btn = QPushButton("Start screen preview")
        self.monitor_btn.setObjectName("primary")
        self.monitor_btn.clicked.connect(self.toggle_monitor)
        controls.addWidget(self.monitor_btn)
        screen_layout.addLayout(controls)
        note = QLabel("Preview only: this prototype does not identify chess pieces from pixels yet.")
        note.setObjectName("muted")
        note.setWordWrap(True)
        note.setStyleSheet("font-size: 10px;")
        screen_layout.addWidget(note)
        root.addWidget(screen_box)

        pos_box = QGroupBox("POSITION")
        pos_layout = QVBoxLayout(pos_box)
        self.fen_input = QLineEdit(START_FEN)
        self.fen_input.setPlaceholderText("Paste a FEN position")
        pos_layout.addWidget(QLabel("FEN (paste a position to analyze)"))
        pos_layout.addWidget(self.fen_input)
        fen_buttons = QHBoxLayout()
        load_btn = QPushButton("Load position")
        load_btn.clicked.connect(self.load_position)
        start_btn = QPushButton("Starting position")
        start_btn.clicked.connect(lambda: self.fen_input.setText(START_FEN))
        fen_buttons.addWidget(load_btn)
        fen_buttons.addWidget(start_btn)
        pos_layout.addLayout(fen_buttons)
        root.addWidget(pos_box)

        engine_box = QGroupBox("ENGINE ANALYSIS")
        engine_layout = QVBoxLayout(engine_box)
        row = QHBoxLayout()
        row.addWidget(QLabel("Think time (seconds)"))
        self.depth_spin = QSpinBox()
        self.depth_spin.setRange(1, 15)
        self.depth_spin.setValue(5)
        row.addWidget(self.depth_spin)
        row.addStretch()
        engine_layout.addLayout(row)
        self.analyze_btn = QPushButton("Analyze position")
        self.analyze_btn.setObjectName("primary")
        self.analyze_btn.clicked.connect(self.analyze)
        engine_layout.addWidget(self.analyze_btn)
        self.result = QTextEdit()
        self.result.setReadOnly(True)
        self.result.setMinimumHeight(145)
        self.result.setPlaceholderText("The best move and alternatives will appear here.")
        engine_layout.addWidget(self.result)
        root.addWidget(engine_box)

        footer = QLabel("Practice and post-game analysis only. No guaranteed wins.")
        footer.setObjectName("muted")
        footer.setWordWrap(True)
        footer.setStyleSheet("font-size: 10px;")
        root.addWidget(footer)

        self.timer = QTimer(self)
        self.timer.setInterval(900)
        self.timer.timeout.connect(self.capture_screen)

    def toggle_monitor(self):
        if not self.monitoring:
            self.monitoring = True
            self.timer.start()
            self.monitor_btn.setText("Stop screen preview")
            self.monitor_badge.setText("● SCREEN PREVIEW ON")
            self.monitor_badge.setStyleSheet("color: #5de29b; font-size: 10px; font-weight: 700;")
            self.capture_screen()
        else:
            self.monitoring = False
            self.timer.stop()
            self.monitor_btn.setText("Start screen preview")
            self.monitor_badge.setText("● MONITOR OFF")
            self.monitor_badge.setStyleSheet("color: #f0b45c; font-size: 10px; font-weight: 700;")
            self.preview.setText("Screen capture is off")
            self.preview.setPixmap(QPixmap())

    def capture_screen(self):
        try:
            with mss.mss() as sct:
                monitor = sct.monitors[1]
                shot = sct.grab(monitor)
                image = Image.frombytes("RGB", shot.size, shot.rgb)
                image.thumbnail((340, 175))
                qimage = ImageQt.ImageQt(image)
                pixmap = QPixmap.fromImage(qimage)
                self.preview.setPixmap(pixmap)
        except Exception as exc:
            self.preview.setText("Screen capture unavailable")
            self.monitor_badge.setToolTip(str(exc))

    def load_position(self):
        try:
            board = chess.Board(self.fen_input.text().strip())
            if not board.is_valid():
                raise ValueError("The FEN describes an invalid chess position.")
            self.result.setPlainText("Position loaded. Select Analyze position.")
        except Exception as exc:
            QMessageBox.warning(self, "Invalid position", str(exc))

    def get_engine(self):
        if self.engine is not None:
            return self.engine
        path = find_engine()
        if not path:
            raise RuntimeError("Stockfish was not found in the packaged application.")
        self.engine = chess.engine.SimpleEngine.popen_uci(path)
        self.engine.configure({"Threads": 2, "Hash": 128})
        return self.engine

    def analyze(self):
        try:
            board = chess.Board(self.fen_input.text().strip())
            if not board.is_valid():
                raise ValueError("Please enter a valid FEN position.")
            self.analyze_btn.setEnabled(False)
            self.result.setPlainText("Analyzing…")
            QApplication.processEvents()
            engine = self.get_engine()
            limit = chess.engine.Limit(time=float(self.depth_spin.value()))
            infos = engine.analyse(board, limit, multipv=3)
            lines = []
            for idx, info in enumerate(infos, 1):
                move = info["pv"][0]
                san = board.san(move)
                piece = board.piece_at(move.from_square)
                piece_name = chess.piece_name(piece.piece_type).title()
                score = info["score"].pov(board.turn)
                score_text = score.score(mate_score=100000)
                if score.is_mate():
                    evaluation = f"Mate in {abs(score.mate())}"
                else:
                    evaluation = f"{score_text / 100:+.2f}"
                lines.append(
                    f"{idx}. {san}\n"
                    f"   Move: {piece_name} {chess.square_name(move.from_square)} → {chess.square_name(move.to_square)}\n"
                    f"   Evaluation: {evaluation}"
                )
            self.result.setPlainText("\n\n".join(lines))
        except Exception as exc:
            QMessageBox.warning(self, "Analysis error", str(exc))
        finally:
            self.analyze_btn.setEnabled(True)

    def closeEvent(self, event):
        self.timer.stop()
        if self.engine:
            try:
                self.engine.quit()
            except Exception:
                pass
        event.accept()

if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = ChessAI()
    window.show()
    sys.exit(app.exec())
