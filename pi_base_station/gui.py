# gui.py
# Ethan Rudman (e.rudman2005@gmail.com - rudmane)
# Last Updated: 12/18/2026
# Front-end display layer for monitor

"""Display layer: terminal preview (--headless) and PyQt6 Lead II ECG monitor."""
from __future__ import annotations

from typing import Callable

import numpy as np
from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import (
    QButtonGroup,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from ecg_engine import EngineStatus

# Terminal substate considered "arrived" for each macro target button
TARGET_STEADY_STATE: dict[str, str] = {
    "NSR": "NSR",
    "TACHY": "SEVERE_TACHY",
    "BRADY": "EXTREME_BRADY",
    "VTACH": "SUSTAINED_VT",
    "VFIB": "COARSE_VF",
    "ASYSTOLE": "ASYSTOLE",
}


class ConsoleECGDisplay:
    """Lightweight SSH/terminal preview kept for --headless testing."""

    def render(self, status: EngineStatus) -> None:
        pos = int((status.ecg_mv + 0.6) / 2.2 * 24)
        pos = max(0, min(24, pos))
        bar = " " * pos + "*" + " " * (24 - pos)
        print(
            f"[{status.timestamp_s:5.1f}s] {status.substate:<24} | "
            f"HR {status.heart_rate_bpm:5.1f} bpm | "
            f"Ade {status.drugs['adenosine']:4.1f} | "
            f"Epi {status.drugs['epinephrine']:4.1f} | "
            f"|{bar}|"
        )


class ECGCanvas(QWidget):
    """Rolling 4.0 s clinical Lead II ECG waveform canvas using QPainter."""

    def __init__(
        self,
        fs: int = 250,
        window_s: float = 4.0,
        y_min: float = -1.8,
        y_max: float = 2.5,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.fs = fs
        self.window_s = window_s
        self.buffer_len = int(round(fs * window_s))
        self.y_min = y_min
        self.y_max = y_max
        self.buffer = np.zeros(self.buffer_len, dtype=np.float64)
        self.setMinimumHeight(280)

    def clear(self) -> None:
        self.buffer[:] = 0.0
        self.update()

    def push_samples(self, samples: list[float]) -> None:
        n = len(samples)
        if n == 0:
            return
        arr = np.asarray(samples, dtype=np.float64)
        if n >= self.buffer_len:
            self.buffer[:] = arr[-self.buffer_len :]
        else:
            self.buffer[:-n] = self.buffer[n:]
            self.buffer[-n:] = arr
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        full_rect = self.rect()
        painter.fillRect(full_rect, QColor("#0b1116"))

        left_pad, right_pad, top_pad, bottom_pad = 48, 24, 18, 28
        plot_w = max(1, full_rect.width() - left_pad - right_pad)
        plot_h = max(1, full_rect.height() - top_pad - bottom_pad)
        plot_rect = QRectF(left_pad, top_pad, plot_w, plot_h)

        def to_y(mv: float) -> float:
            return top_pad + (self.y_max - mv) / (self.y_max - self.y_min) * plot_h

        # Minor grid: 0.2 s horizontal (ECG large box) / 0.5 mV vertical
        painter.setPen(QPen(QColor("#14222c"), 1, Qt.PenStyle.SolidLine))
        t_grid = 0.0
        while t_grid <= self.window_s + 1e-9:
            x = left_pad + (t_grid / self.window_s) * plot_w
            painter.drawLine(QPointF(x, top_pad), QPointF(x, top_pad + plot_h))
            t_grid += 0.2
        v_grid = -1.5
        while v_grid <= self.y_max + 1e-9:
            y = to_y(v_grid)
            painter.drawLine(QPointF(left_pad, y), QPointF(left_pad + plot_w, y))
            v_grid += 0.5

        # Major 1.0 s markers and 0 mV baseline
        painter.setPen(QPen(QColor("#1e3645"), 1, Qt.PenStyle.SolidLine))
        for sec in range(int(self.window_s) + 1):
            x = left_pad + (sec / self.window_s) * plot_w
            painter.drawLine(QPointF(x, top_pad), QPointF(x, top_pad + plot_h))

        painter.setPen(QPen(QColor("#2c4c5e"), 1, Qt.PenStyle.DotLine))
        y0 = to_y(0.0)
        painter.drawLine(QPointF(left_pad, y0), QPointF(left_pad + plot_w, y0))

        # Axis labels
        painter.setPen(QPen(QColor("#8aa2b2")))
        painter.setFont(QFont("Sans Serif", 9))
        for mv in (-1.5, -1.0, -0.5, 0.0, 0.5, 1.0, 1.5, 2.0, 2.5):
            y = to_y(mv)
            painter.drawText(
                QRectF(4, y - 8, left_pad - 10, 16),
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                f"{mv:+.1f}",
            )
        for sec in range(int(self.window_s) + 1):
            x = left_pad + (sec / self.window_s) * plot_w
            painter.drawText(
                QRectF(x - 20, top_pad + plot_h + 6, 40, 16),
                Qt.AlignmentFlag.AlignCenter,
                f"{sec - self.window_s:.0f} s",
            )
        painter.drawText(
            QRectF(left_pad + 8, top_pad + 4, 240, 16),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            "Lead II  |  25 mm/s eq.  |  mV",
        )

        # Plot border
        painter.setPen(QPen(QColor("#2e4452"), 1))
        painter.drawRect(plot_rect)

        # Live waveform trace clipped inside plot area
        painter.setClipRect(plot_rect)
        path = QPainterPath()
        dx = plot_w / max(1, self.buffer_len - 1)
        path.moveTo(left_pad, to_y(float(self.buffer[0])))
        for i in range(1, self.buffer_len):
            path.lineTo(left_pad + i * dx, to_y(float(self.buffer[i])))

        painter.setPen(QPen(QColor("#00e676"), 2.0, Qt.PenStyle.SolidLine))
        painter.drawPath(path)
        painter.end()


class ECGMonitorWindow(QMainWindow):
    """Clinical Lead II monitor window with interactive mock remote & drug controls."""

    def __init__(
        self,
        fs: int,
        on_rhythm: Callable[[str], None],
        on_bolus: Callable[[str, float], None],
        on_infusion: Callable[[str, float], None],
        on_reset_drugs: Callable[[], None],
        on_pause_toggle: Callable[[bool], None],
        on_reset_sim: Callable[[], None],
    ) -> None:
        super().__init__()
        self._on_rhythm = on_rhythm
        self._on_bolus = on_bolus
        self._on_infusion = on_infusion
        self._on_reset_drugs = on_reset_drugs
        self._on_pause_toggle = on_pause_toggle
        self._on_reset_sim = on_reset_sim
        self._rhythm_buttons: dict[str, QPushButton] = {}

        self.setWindowTitle("ECG Simulator — Lead II ECG & Pharmacology Monitor")
        self.resize(1120, 680)
        self.setStyleSheet(
            """
            QMainWindow, QWidget { background-color: #101820; color: #e6eef2; }
            QGroupBox {
                border: 1px solid #2e4452;
                border-radius: 6px;
                margin-top: 10px;
                padding-top: 8px;
                font-weight: bold;
            }
            QGroupBox::title { subcontrol-origin: margin; left: 10px; padding: 0 4px; }
            QPushButton {
                background-color: #1b2832;
                border: 1px solid #355061;
                border-radius: 4px;
                padding: 8px 12px;
                color: #e6eef2;
            }
            QPushButton:hover { background-color: #243644; }
            QPushButton:checked {
                background-color: #0d5c3a;
                border: 1px solid #00e676;
                color: #ffffff;
                font-weight: bold;
            }
            QPushButton#pauseBtn:checked {
                background-color: #664d03;
                border: 1px solid #ffca28;
                color: #fff3cd;
                font-weight: bold;
            }
            QPushButton#resetSimBtn {
                border: 1px solid #7d3c3c;
                color: #ffab91;
            }
            QPushButton#resetSimBtn:hover {
                background-color: #3a1f1f;
            }
            """
        )

        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(14, 12, 14, 12)
        root.setSpacing(10)

        # --- Top Telemetry Bar ---
        top_bar = QHBoxLayout()
        self.lbl_substate = QLabel("Substate: NSR")
        self.lbl_substate.setFont(QFont("Sans Serif", 14, QFont.Weight.Bold))
        self.lbl_substate.setStyleSheet("color: #4fc3f7;")

        self.lbl_hr = QLabel("HR:  75 bpm")
        self.lbl_hr.setFont(QFont("Sans Serif", 22, QFont.Weight.Bold))
        self.lbl_hr.setStyleSheet("color: #00e676;")

        self.lbl_drugs = QLabel("Epi: 0.0  |  NE: 0.0  |  Sal: 0.0  |  Ade: 0.0")
        self.lbl_drugs.setFont(QFont("Sans Serif", 11, QFont.Weight.Bold))
        self.lbl_drugs.setStyleSheet("color: #ff8a80;")

        top_bar.addWidget(self.lbl_substate)
        top_bar.addStretch(1)
        top_bar.addWidget(self.lbl_drugs)
        top_bar.addStretch(1)
        top_bar.addWidget(self.lbl_hr)
        root.addLayout(top_bar)

        # --- Rolling 4.0 s ECG Plot ---
        self.canvas = ECGCanvas(fs=fs, window_s=4.0, y_min=-1.8, y_max=2.5)
        root.addWidget(self.canvas, stretch=1)

        # --- Bottom Interactive Controls ---
        controls = QHBoxLayout()
        controls.setSpacing(12)

        # Left: Mock Remote + Pause / Reset Sim directly underneath
        rhythm_box = QGroupBox("Rhythm Trigger (Mock Remote)")
        rhythm_layout = QVBoxLayout(rhythm_box)
        rhythm_layout.setSpacing(10)

        rhythm_grid = QGridLayout()
        rhythm_grid.setSpacing(8)
        self.rhythm_group = QButtonGroup(self)
        self.rhythm_group.setExclusive(True)
        rhythms = [
            ("NSR", 0, 0),
            ("TACHY", 0, 1),
            ("BRADY", 0, 2),
            ("VTACH", 1, 0),
            ("VFIB", 1, 1),
            ("ASYSTOLE", 1, 2),
        ]
        for label, row, col in rhythms:
            btn = QPushButton(label)
            btn.setCheckable(True)
            if label == "NSR":
                btn.setChecked(True)
            btn.clicked.connect(lambda _checked, r=label: self._on_rhythm(r))
            self.rhythm_group.addButton(btn)
            self._rhythm_buttons[label] = btn
            rhythm_grid.addWidget(btn, row, col)
        rhythm_layout.addLayout(rhythm_grid)

        # Pause & Reset buttons directly under the rhythm triggers
        sim_btn_row = QHBoxLayout()
        sim_btn_row.setSpacing(8)

        self.btn_pause = QPushButton("Pause")
        self.btn_pause.setObjectName("pauseBtn")
        self.btn_pause.setCheckable(True)
        self.btn_pause.clicked.connect(self._handle_pause_clicked)

        self.btn_reset_sim = QPushButton("Reset Sim")
        self.btn_reset_sim.setObjectName("resetSimBtn")
        self.btn_reset_sim.clicked.connect(self._on_reset_sim)

        sim_btn_row.addWidget(self.btn_pause)
        sim_btn_row.addWidget(self.btn_reset_sim)
        rhythm_layout.addLayout(sim_btn_row)
        rhythm_layout.addStretch(1)

        controls.addWidget(rhythm_box, stretch=1)

        # Right: IV Drug Controls (matches ECGSimulator_mk3 dosing & scaling)
        drug_box = QGroupBox("IV Drug Interventions (Mock Controls)")
        drug_grid = QGridLayout(drug_box)

        # 1. Adenosine
        drug_grid.addWidget(QLabel("Adenosine:"), 0, 0)
        btn_ade = QPushButton("Push 6 mg Bolus")
        btn_ade.clicked.connect(lambda: self._on_bolus("adenosine", 20.0))
        drug_grid.addWidget(btn_ade, 0, 1)
        ade_note = QLabel("(Transient AV block)")
        ade_note.setStyleSheet("color: #8aa2b2;")
        drug_grid.addWidget(ade_note, 0, 2, 1, 2)

        # 2. Epinephrine
        drug_grid.addWidget(QLabel("Epinephrine:"), 1, 0)
        btn_epi = QPushButton("1 mg ACLS Bolus")
        btn_epi.clicked.connect(lambda: self._on_bolus("epinephrine", 30.0))
        drug_grid.addWidget(btn_epi, 1, 1)
        self.sld_epi = QSlider(Qt.Orientation.Horizontal)
        self.sld_epi.setRange(0, 20)
        self.lbl_epi = QLabel("0 mcg/min")
        self.lbl_epi.setMinimumWidth(85)
        self.sld_epi.valueChanged.connect(self._handle_epi_slider)
        drug_grid.addWidget(self.sld_epi, 1, 2)
        drug_grid.addWidget(self.lbl_epi, 1, 3)

        # 3. Norepinephrine
        drug_grid.addWidget(QLabel("Norepinephrine:"), 2, 0)
        self.sld_nor = QSlider(Qt.Orientation.Horizontal)
        self.sld_nor.setRange(0, 30)
        self.lbl_nor = QLabel("0 mcg/min")
        self.lbl_nor.setMinimumWidth(85)
        self.sld_nor.valueChanged.connect(self._handle_nor_slider)
        drug_grid.addWidget(self.sld_nor, 2, 2)
        drug_grid.addWidget(self.lbl_nor, 2, 3)

        # 4. Normal Saline
        drug_grid.addWidget(QLabel("Normal Saline:"), 3, 0)
        btn_sal = QPushButton("500 mL Bolus")
        btn_sal.clicked.connect(lambda: self._on_bolus("saline", 25.0))
        drug_grid.addWidget(btn_sal, 3, 1)
        self.sld_sal = QSlider(Qt.Orientation.Horizontal)
        self.sld_sal.setRange(0, 500)
        self.lbl_sal = QLabel("0 mL/hr")
        self.lbl_sal.setMinimumWidth(85)
        self.sld_sal.valueChanged.connect(self._handle_sal_slider)
        drug_grid.addWidget(self.sld_sal, 3, 2)
        drug_grid.addWidget(self.lbl_sal, 3, 3)

        # Flush / Reset Drugs Only
        btn_reset_drugs = QPushButton("Flush / Reset All Drugs")
        btn_reset_drugs.setStyleSheet("color: #ff8a80; border-color: #7d3c3c;")
        btn_reset_drugs.clicked.connect(self._handle_reset_drugs)
        drug_grid.addWidget(btn_reset_drugs, 4, 2, 1, 2)

        controls.addWidget(drug_box, stretch=2)
        root.addLayout(controls)

    def _handle_pause_clicked(self, checked: bool) -> None:
        self.btn_pause.setText("Resume" if checked else "Pause")
        self._on_pause_toggle(checked)

    def _handle_epi_slider(self, value: int) -> None:
        self.lbl_epi.setText(f"{value} mcg/min")
        self._on_infusion("epinephrine", value * 0.15)

    def _handle_nor_slider(self, value: int) -> None:
        self.lbl_nor.setText(f"{value} mcg/min")
        self._on_infusion("norepinephrine", value * 0.10)

    def _handle_sal_slider(self, value: int) -> None:
        self.lbl_sal.setText(f"{value} mL/hr")
        self._on_infusion("saline", value * 0.005)

    def _clear_drug_sliders(self) -> None:
        for slider, label, text in (
            (self.sld_epi, self.lbl_epi, "0 mcg/min"),
            (self.sld_nor, self.lbl_nor, "0 mcg/min"),
            (self.sld_sal, self.lbl_sal, "0 mL/hr"),
        ):
            slider.blockSignals(True)
            slider.setValue(0)
            slider.blockSignals(False)
            label.setText(text)

    def _handle_reset_drugs(self) -> None:
        self._clear_drug_sliders()
        self._on_reset_drugs()

    def _sync_rhythm_button(self, macro: str) -> None:
        btn = self._rhythm_buttons.get(macro)
        if btn is not None and not btn.isChecked():
            btn.setChecked(True)  # Programmatic check does not emit .clicked

    def reset_ui(self, status: EngineStatus) -> None:
        self._clear_drug_sliders()
        self._sync_rhythm_button("NSR")
        self.btn_pause.setChecked(False)
        self.btn_pause.setText("Pause")
        self.canvas.clear()
        self.update_status_labels(status, paused=False)

    def update_status_labels(self, status: EngineStatus, paused: bool = False) -> None:
        steady = TARGET_STEADY_STATE.get(status.target_macro)
        if paused:
            text = f"Substate: {status.substate}  [PAUSED]"
            self.lbl_substate.setStyleSheet("color: #ffca28;")
        elif steady is not None and status.substate != steady:
            text = f"Substate: {status.substate}  →  {status.target_macro}"
            self.lbl_substate.setStyleSheet("color: #4fc3f7;")
        else:
            text = f"Substate: {status.substate}"
            self.lbl_substate.setStyleSheet("color: #4fc3f7;")

        self.lbl_substate.setText(text)
        self.lbl_hr.setText(f"HR: {status.heart_rate_bpm:3.0f} bpm")
        d = status.drugs
        self.lbl_drugs.setText(
            f"Epi: {d['epinephrine']:4.1f}  |  "
            f"NE: {d['norepinephrine']:4.1f}  |  "
            f"Sal: {d['saline']:4.1f}  |  "
            f"Ade: {d['adenosine']:4.1f}"
        )
        self._sync_rhythm_button(status.target_macro)

    def push_samples(
        self,
        samples: list[float],
        status: EngineStatus,
        paused: bool = False,
    ) -> None:
        self.canvas.push_samples(samples)
        self.update_status_labels(status, paused=paused)