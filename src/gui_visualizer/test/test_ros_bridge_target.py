"""The GUI must subscribe to the configured car, not a fixed tag ID."""
from unittest.mock import Mock

from gui_visualizer import ros_bridge


def test_selected_vehicle_topics(monkeypatch):
    node = Mock()
    monkeypatch.setenv('CAVS_VEHICLE_ID', '8')
    monkeypatch.setattr(ros_bridge, 'Node', lambda name: node)
    bridge = ros_bridge.ROSBridge(num_vehicles=0)
    topics = [call.args[1] for call in node.create_subscription.call_args_list]
    assert bridge.vehicle_id == 8
    assert '/vehicle_8/image_pose' in topics
    assert '/vehicle_8/drive_command' in topics
    assert '/vehicle_5/image_pose' not in topics
