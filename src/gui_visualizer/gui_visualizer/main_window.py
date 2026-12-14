"""Live camera view and SCALEXIO controller controls."""

import codecs
import time
import math
import json
import hashlib
import sys
from pathlib import Path

from PyQt5.QtCore import Qt, QTimer, QPointF, QProcess
from PyQt5.QtGui import QPixmap, QPainter, QPainterPath, QPen, QColor, QFont, QTextCursor
from PyQt5.QtWidgets import (
    QApplication,
    QCheckBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPlainTextEdit,
    QPushButton,
    QSplitter,
    QSpinBox,
    QSizePolicy,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from .ros_bridge import ROSBridge


class MainWindow(QMainWindow):

    def __init__(self, bridge: ROSBridge, parent=None):
        super().__init__(parent)
        self._bridge = bridge
        self._controller_path = None
        self._deployed_hash = None
        self._pending_hash = None
        self._deployment = None
        self._deployment_error = ''
        self._deployment_decoder = codecs.getincrementaldecoder('utf-8')(errors='replace')
        self._candidate_route = None
        route_file = Path(__file__).resolve().parents[3] / 'config' / 'candidate_route.json'
        if route_file.exists():
            try:
                self._candidate_route = json.loads(route_file.read_text(encoding='utf-8'))
            except (ValueError, OSError):
                pass
        self.setWindowTitle("CAVS Lab — SCALEXIO / PiRacer demonstration")
        self.resize(1400, 850)

        self._apply_style()
        self._build_ui()

        # 20 Hz GUI refresh
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(50)

    # ── Theme ──────────────────────────────────────────────────────

    @staticmethod
    def _apply_style():
        QApplication.instance().setStyleSheet("""
            QMainWindow, QWidget#central { background-color: #14162a; }
            QGroupBox {
                color: #9898c0;
                border: 1px solid #2e3048;
                border-radius: 5px;
                margin-top: 10px;
                padding: 14px 8px 8px 8px;
                font-weight: bold;
                font-size: 12px;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 10px;
                padding: 0 4px;
            }
            QLabel { color: #b8b8d0; font-size: 12px; }
            QPushButton {
                background-color: #262848;
                color: #d0d0e8;
                border: 1px solid #3e4068;
                border-radius: 4px;
                padding: 6px 14px;
                font-size: 12px;
            }
            QPushButton:hover  { background-color: #32325a; }
            QPushButton:pressed { background-color: #3e4068; }
            QToolButton {
                background-color: #262848;
                color: #d0d0e8;
                border: 1px solid #3e4068;
                border-radius: 4px;
                padding: 6px;
            }
            QPlainTextEdit {
                background-color: #101222;
                color: #d0d0e8;
                border: 1px solid #3e4068;
                font-family: Consolas, monospace;
            }
            QCheckBox { color: #b8b8d0; spacing: 6px; font-size: 12px; }
            QCheckBox::indicator { width: 15px; height: 15px; }
            QSpinBox, QDoubleSpinBox {
                background-color: #1e2038;
                color: #d0d0e8;
                border: 1px solid #3e4068;
                border-radius: 3px;
                padding: 2px 4px;
                font-size: 12px;
            }
        """)

    # ── Layout ─────────────────────────────────────────────────────

    def _build_ui(self):
        central = QWidget()
        central.setObjectName("central")
        self.setCentralWidget(central)
        root = QHBoxLayout(central)
        root.setContentsMargins(6, 6, 6, 6)
        root.setSpacing(6)

        # ── Left: live camera preview ──
        camera_box = QGroupBox("Basler camera · live preview")
        camera_layout = QVBoxLayout(camera_box)
        self.camera_label = QLabel("Waiting for camera preview…")
        self.camera_label.setAlignment(Qt.AlignCenter)
        self.camera_label.setMinimumSize(400, 300)
        self.camera_label.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Expanding)
        camera_layout.addWidget(self.camera_label, stretch=1)
        self.camera_status = QLabel("Preview unavailable")
        camera_layout.addWidget(self.camera_status)
        # ── Right: controls ──
        right = QWidget()
        rcol = QVBoxLayout(right)
        rcol.setContentsMargins(0, 0, 0, 0)
        rcol.setSpacing(6)

        # --- View Controls ---
        vg = QGroupBox("View Controls")
        vl = QVBoxLayout(vg)

        btn_row = QHBoxLayout()
        self.btn_clear = QPushButton("Clear Trails")
        btn_row.addWidget(self.btn_clear)
        vl.addLayout(btn_row)

        self.btn_clear.clicked.connect(self._clear_trails)

        self.chk_trails = QCheckBox("Trails")
        self.chk_trails.setChecked(True)
        self.chk_candidate_route = QCheckBox("Show reference track route")
        self.chk_candidate_route.setChecked(True)
        for cb in (self.chk_trails, self.chk_candidate_route):
            vl.addWidget(cb)
        rcol.addWidget(vg)

        demo = QGroupBox("Controller · SCALEXIO / PiRacer")
        dl = QVBoxLayout(demo)
        self.lbl_target = QLabel("SCALEXIO output: waiting")
        self.lbl_command = QLabel("Drive command: waiting")
        for label in (self.lbl_target, self.lbl_command):
            label.setWordWrap(True)
            dl.addWidget(label)
        self.lbl_model = QLabel("No Simulink controller selected")
        self.lbl_model.setWordWrap(True)
        dl.addWidget(self.lbl_model)
        self.lbl_deployment = QLabel("Select a compatible .slx model to load it onto SCALEXIO.")
        self.lbl_deployment.setWordWrap(True)
        dl.addWidget(self.lbl_deployment)
        model_buttons = QHBoxLayout()
        self.btn_browse = QPushButton("Choose model…")
        self.btn_deploy = QPushButton("Build and load")
        self.btn_browse.clicked.connect(self._choose_controller)
        self.btn_deploy.clicked.connect(self._deploy_controller)
        model_buttons.addWidget(self.btn_browse)
        model_buttons.addWidget(self.btn_deploy)
        dl.addLayout(model_buttons)
        self.btn_log = QToolButton()
        self.btn_log.setText("Show build log")
        self.btn_log.setCheckable(True)
        self.btn_log.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.btn_log.setArrowType(Qt.RightArrow)
        self.btn_log.toggled.connect(self._toggle_build_log)
        dl.addWidget(self.btn_log)
        self.build_log = QPlainTextEdit()
        self.build_log.setReadOnly(True)
        self.build_log.setPlaceholderText("Build output will appear here.")
        self.build_log.setMaximumBlockCount(20000)
        self.build_log.setMinimumHeight(130)
        self.build_log.setMaximumHeight(240)
        self.build_log.hide()
        dl.addWidget(self.build_log)
        self.lbl_track = QLabel("Track controller: unavailable")
        self.lbl_track.setWordWrap(True)
        dl.addWidget(self.lbl_track)
        self.lbl_action = QLabel("")
        self.lbl_action.setWordWrap(True)
        dl.addWidget(self.lbl_action)
        track_buttons = QHBoxLayout()
        self.btn_track_start = QPushButton("Run controller")
        self.btn_track_stop = QPushButton("Stop")
        self.btn_track_start.clicked.connect(lambda: self._bridge.request_track(True))
        self.btn_track_stop.clicked.connect(lambda: self._bridge.request_track(False))
        track_buttons.addWidget(self.btn_track_start)
        track_buttons.addWidget(self.btn_track_stop)
        dl.addLayout(track_buttons)
        rcol.addWidget(demo)

        # --- Settings ---
        sg = QGroupBox("Settings")
        sl = QFormLayout(sg)

        self.spin_trail = QSpinBox()
        self.spin_trail.setRange(10, 5000)
        self.spin_trail.setValue(300)
        self.spin_trail.setSingleStep(50)
        self.spin_trail.valueChanged.connect(self._set_trail_len)
        sl.addRow("Trail pts:", self.spin_trail)
        rcol.addWidget(sg)

        rcol.addStretch(1)

        # --- Status bar ---
        self.lbl_status = QLabel("Waiting for observations…")
        self.lbl_status.setStyleSheet(
            "color:#6868a0; font-size:11px; padding:4px;"
        )
        rcol.addWidget(self.lbl_status)

        # ── Splitter ──
        splitter = QSplitter(Qt.Horizontal)
        splitter.addWidget(camera_box)
        splitter.addWidget(right)
        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([1050, 350])
        splitter.setHandleWidth(4)
        root.addWidget(splitter)

    # ── Helpers ────────────────────────────────────────────────────

    def _clear_trails(self):
        self._bridge.clear_trails()

    def _set_trail_len(self, maxlen: int):
        self._bridge.set_trail_length(maxlen)

    def _toggle_build_log(self, expanded):
        self.build_log.setVisible(expanded)
        self.btn_log.setText("Hide build log" if expanded else "Show build log")
        self.btn_log.setArrowType(Qt.DownArrow if expanded else Qt.RightArrow)

    def _append_build_log(self, text):
        self.build_log.moveCursor(QTextCursor.End)
        self.build_log.insertPlainText(text)
        self.build_log.moveCursor(QTextCursor.End)

    def _choose_controller(self):
        selected, _ = QFileDialog.getOpenFileName(self, "Choose Simulink controller", str(Path(__file__).resolve().parents[4]), "Simulink models (*.slx)")
        if selected:
            self._controller_path = Path(selected)
            self._deployed_hash = None
            self.lbl_model.setText(self._controller_path.name)
            self.lbl_model.setToolTip(str(self._controller_path))
            self.lbl_deployment.setText("Ready to build and load. The car must be disarmed.")

    def _deploy_controller(self):
        telemetry = self._bridge.telemetry()
        track = telemetry['track_status']
        if (not self._controller_path or not telemetry['track_ready'] or not track or
                time.time() - telemetry['track_status_time'] >= 1 or track.get('armed')):
            self.lbl_deployment.setText("Controller must be disarmed and connected before deployment.")
            return
        self._deployed_hash = None
        self._deployment_error = ''
        self._deployment_decoder.reset()
        self.build_log.clear()
        try:
            self._pending_hash = hashlib.sha256(self._controller_path.read_bytes()).hexdigest()
        except OSError as exc:
            self.lbl_deployment.setText(f"Cannot read model: {exc}")
            return
        self._deployment = QProcess(self)
        self._deployment.setProcessChannelMode(QProcess.MergedChannels)
        self._deployment.readyReadStandardOutput.connect(self._deployment_output)
        self._deployment.finished.connect(self._deployment_finished)
        self._deployment.errorOccurred.connect(self._deployment_process_error)
        self.lbl_deployment.setText("Building and loading controller…")
        self._deployment.start(sys.executable, ['-m', 'gui_visualizer.deploy_controller', str(self._controller_path)])

    def _deployment_output(self):
        if self._deployment is None:
            return
        output = self._deployment_decoder.decode(bytes(self._deployment.readAllStandardOutput()))
        if output:
            self._append_build_log(output)

    def _deployment_process_error(self, error):
        if error == QProcess.FailedToStart:
            self._deployment_error = 'Could not start the deployment process.'
            self.lbl_deployment.setText(self._deployment_error)
            self._append_build_log(self._deployment_error + '\n')
            self.btn_log.setChecked(True)
            self._deployment = None

    def _deployment_finished(self, exit_code, exit_status):
        self._deployment_output()
        self._append_build_log(self._deployment_decoder.decode(b'', final=True))
        if exit_code == 0 and exit_status == QProcess.NormalExit:
            try:
                current_hash = hashlib.sha256(self._controller_path.read_bytes()).hexdigest()
                if current_hash != self._pending_hash:
                    raise OSError('The model changed during deployment. Build and load it again.')
                self._deployed_hash = current_hash
                self.lbl_deployment.setText("Controller loaded. Place the car on the route, facing the direction of travel.")
            except OSError as exc:
                self.lbl_deployment.setText(f"Model cannot be verified: {exc}")
        else:
            self._deployed_hash = None
            for line in self.build_log.toPlainText().splitlines():
                if 'Deployment failed:' in line:
                    self._deployment_error = line.strip()[-350:]
            self.lbl_deployment.setText(self._deployment_error or "Build or deployment failed; inspect MATLAB and ConfigurationDesk.")
            self.btn_log.setChecked(True)
        self._deployment = None

    # ── Refresh tick (20 Hz) ───────────────────────────────────────

    def _tick(self):
        now = time.time()
        telemetry = self._bridge.telemetry()
        self._update_preview(telemetry, now)
        self._update_controls(telemetry, now)

    def _update_preview(self, telemetry, now):
        preview_age = now - telemetry['preview_time']
        if telemetry['preview'] and preview_age < 2:
            pixmap = QPixmap()
            if pixmap.loadFromData(telemetry['preview']):
                if self.chk_candidate_route.isChecked() and self._candidate_route:
                    points = self._candidate_route['points']
                    p = QPainter(pixmap)
                    p.setRenderHint(QPainter.Antialiasing)
                    p.setPen(QPen(QColor(0, 210, 255), 3, Qt.DashLine))
                    for i in range(len(points) - 1):
                        a, b = points[i], points[i + 1]
                        p.drawLine(QPointF(a[0], 818-a[1]), QPointF(b[0], 818-b[1]))
                    stop = points[self._candidate_route['stop_waypoint']]
                    p.setPen(QPen(QColor(255, 40, 40), 5))
                    p.drawEllipse(QPointF(stop[0], 818-stop[1]), 9, 9)
                    p.setPen(QPen(QColor(60, 255, 100), 5))
                    p.drawEllipse(QPointF(points[0][0], 818-points[0][1]), 9, 9)
                    p.end()
                trail = telemetry.get('image_trail', [])
                if self.chk_trails.isChecked() and trail:
                    path = QPainterPath()
                    new_segment = True
                    for point in trail:
                        if point is None:
                            new_segment = True
                        elif new_segment:
                            path.moveTo(point[0], 818 - point[1])
                            new_segment = False
                        else:
                            path.lineTo(point[0], 818 - point[1])
                    p = QPainter(pixmap)
                    p.setRenderHint(QPainter.Antialiasing)
                    p.setPen(QPen(QColor(255, 190, 40), 4, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
                    p.drawPath(path)
                    p.end()
                pose = telemetry['image_pose']
                if pose and now - telemetry['image_pose_time'] < 0.5:
                    p = QPainter(pixmap)
                    p.setRenderHint(QPainter.Antialiasing)
                    p.setPen(QPen(QColor(255, 60, 60), 4))
                    x, y, angle = pose
                    start = QPointF(x, 818 - y)
                    end = QPointF(x + 40 * math.cos(angle), 818 - y - 40 * math.sin(angle))
                    p.drawLine(start, end)
                    p.drawEllipse(end, 4, 4)
                    p.end()
                p = QPainter(pixmap)
                p.setRenderHint(QPainter.Antialiasing)
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(10, 13, 25, 210))
                p.drawRoundedRect(12, 12, 350, 66, 6, 6)
                p.setPen(QColor(245, 245, 250))
                p.setFont(QFont('Segoe UI', 11, QFont.DemiBold))
                if pose and now - telemetry['image_pose_time'] < 0.5:
                    p.drawText(24, 38, f"TAG {self._bridge.vehicle_id}   x {pose[0]:.1f}  y {pose[1]:.1f} px")
                    p.setFont(QFont('Segoe UI', 10))
                    p.drawText(24, 62, f"Heading {math.degrees(pose[2]):+.0f}°  ·  image frame")
                else:
                    p.drawText(24, 49, f"TAG {self._bridge.vehicle_id}  ·  position unavailable")
                p.end()
                self.camera_label.setPixmap(pixmap.scaled(self.camera_label.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation))
            self.camera_status.setText(f"Live preview · {preview_age:.1f} s old")
        else:
            self.camera_label.clear()
            self.camera_label.setText("Camera preview unavailable or stale")
            self.camera_status.setText("No recent camera frame")
    def _update_controls(self, telemetry, now):
        pose = telemetry['image_pose']
        reply = telemetry['reply']
        if reply and now - telemetry['reply_time'] < 0.5:
            if telemetry['track_ready']:
                self.lbl_target.setText(f"SCALEXIO output · throttle {reply[0]:+.3f}  steering {reply[1]:+.3f}  code {reply[2]:.0f}")
            else:
                self.lbl_target.setText(f"SCALEXIO output · throttle {reply[0]:+.3f}  steering {reply[1]:+.3f}  enable {reply[2]:.0f}")
        else:
            self.lbl_target.setText("SCALEXIO output: stale or unavailable")
        command = telemetry['command']
        if command and now - telemetry['command_time'] < 0.5:
            self.lbl_command.setText(f"Published command · {'ENABLED' if command[0] else 'DISABLED'}  throttle {command[1]:+.3f}  steering {command[2]:+.3f}")
        else:
            self.lbl_command.setText("Drive command: no recent message")
        service_ready = telemetry['service_ready']
        track_ready = telemetry['track_ready']
        self.btn_track_stop.setEnabled(track_ready)
        track = telemetry['track_status']
        track_fresh = track and now - telemetry['track_status_time'] < 1
        self.lbl_action.setText(telemetry['service_message'])
        busy = self._deployment is not None
        self.btn_browse.setEnabled(not busy)
        self.btn_deploy.setEnabled(bool(not busy and self._controller_path and track_ready and track_fresh and not track.get('armed')))
        model_matches = False
        if self._controller_path and self._deployed_hash:
            try:
                model_matches = hashlib.sha256(self._controller_path.read_bytes()).hexdigest() == self._deployed_hash
            except OSError:
                pass
        self.btn_track_start.setEnabled(bool(not busy and model_matches and track_ready and not service_ready and track_fresh and
                                            track.get('full_loop_guarded') and track.get('repeat_laps') and not track.get('armed')))
        if track and now - telemetry['track_status_time'] < 1:
            names = {0: 'disarmed', 1: 'driving', 2: 'intersection stop', 3: 'complete', 4: 'fault'}
            phase = names.get(track.get('controller_status'), 'waiting')
            if track.get('armed') and track.get('data_paused'):
                phase = 'recovering tracking'
            self.lbl_track.setText(f"Track: {phase} · laps {track.get('laps_completed', 0)} · {track.get('reason', '')}")
        else:
            self.lbl_track.setText('Track controller: unavailable or stale')
        self.lbl_status.setText(f"Tracking tag {self._bridge.vehicle_id}" if pose and now - telemetry['image_pose_time'] < 0.5 else f"Waiting for tag {self._bridge.vehicle_id}")
