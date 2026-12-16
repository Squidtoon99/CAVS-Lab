"""Exercise the live preview without a physical camera or vehicle."""
import os
import json
import time
from unittest.mock import Mock

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

from PyQt5.QtCore import QByteArray, QBuffer, QIODevice
from PyQt5.QtGui import QImage
from PyQt5.QtWidgets import QApplication

from gui_visualizer.main_window import MainWindow


def test_route_override_uses_the_learner_file(tmp_path, monkeypatch):
    app = QApplication.instance() or QApplication([])
    route = {'points': [[1, 2], [3, 4]]}
    path = tmp_path / 'learner route.json'
    path.write_text(json.dumps(route), encoding='utf-8')
    monkeypatch.setenv('CAVS_ROUTE_FILE', str(path))
    window = MainWindow(Mock())
    try:
        assert window._candidate_route == route
    finally:
        window.close()
        app.processEvents()


def test_live_preview_and_stale_frame():
    app = QApplication.instance() or QApplication([])
    image = QImage(816, 818, QImage.Format_RGB32)
    image.fill(0)
    data = QByteArray()
    buffer = QBuffer(data)
    assert buffer.open(QIODevice.WriteOnly)
    assert image.save(buffer, 'JPEG')
    buffer.close()
    now = time.time()
    telemetry = {
        'preview': bytes(data), 'preview_time': now,
        'image_pose': (400.0, 70.0, 0.0), 'image_pose_time': now,
        'image_trail': [(400.0, 70.0), (390.0, 70.0)],
        'reply': None, 'reply_time': 0.0,
        'command': None, 'command_time': 0.0,
        'track_status': None, 'track_status_time': 0.0,
        'track_ready': False, 'service_ready': False, 'service_message': '',
    }
    bridge = Mock()
    bridge.vehicle_id = 5
    bridge.telemetry.return_value = telemetry
    window = MainWindow(bridge)
    try:
        window._tick()
        assert window.camera_label.pixmap() is not None
        assert window.lbl_status.text() == 'Tracking tag 5'
        telemetry['preview_time'] = now - 3
        window._tick()
        assert window.camera_label.text() == 'Camera preview unavailable or stale'
    finally:
        window.close()
        app.processEvents()
