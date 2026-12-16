import math
import sys
import time
import numpy as np

import rclpy
from rclpy.node import Node
from rclpy.qos import QoSProfile, ReliabilityPolicy
from ips_interfaces.msg import VehicleObservation
from sensor_msgs.msg import CompressedImage
from geometry_msgs.msg import PointStamped
if __package__:
    from .image_pose import image_pose
    from .tag_retry import TargetRetry
else:
    from image_pose import image_pose
    from tag_retry import TargetRetry

import cv2
from pupil_apriltags import Detector
from pypylon import pylon, genicam

class VehicleDetectionNode(Node):
    def __init__(self):
        super().__init__('vehicle_detection_node')

        # 1. Declare ROS 2 Parameters with defaults from your config
        self.declare_parameters(
            namespace='',
            parameters=[
                ('camera.exposure', 771.0),              # microseconds
                ('camera.gain', 5.0),                    # dB
                ('camera.black_level', 15.0),            # Offset
                ('camera.fps', 30.0),                    # Target framerate
                ('apriltag.threads', 8),                 # Detection threads
                ('apriltag.quad_decimate', 2.0),         # Image resolution down-scaling
                ('apriltag.fallback_decimate', 1.0),     # Full-resolution retry for target tag
                ('apriltag.fallback_sharpen_strength', 0.0), # Optional unsharp-mask retry
                ('apriltag.min_track_margin', 20.0),     # Minimum decision margin for image pose
                ('apriltag.quad_sigma', 0.0),            # Gaussian blur noise correction
                ('apriltag.refine_edges', 1),            # Snap quads to gradients
                ('apriltag.decode_sharpening', 0.2),     # Sharpening of decoded images
                ('apriltag.tag_size', 0.15),             # Tag size in meters
                ('apriltag.camera_coefficients',[1800.0, 1800.0, 1024.0, 1024.0]), # [fx, fy, cx, cy]
                ('system.debug', False),                 # Debug UI disabled by default
                ('system.preview_fps', 5.0),             # JPEG preview for visualizers
                ('system.tag_front_edge', 'unset'),       # Calibrate using numbered corners
                ('system.target_tag_id', -1),             # -1 disables fallback retry
                ('system.number_vehicles', 20),          # Max vehicle ID to track
                ('system.dropout_timeout', 1.0)          # Seconds before a missing tag is considered lost
            ]
        )

        # 2. Fetch Parameters
        self.camera_params = self.get_parameter('apriltag.camera_coefficients').value
        self.tag_size = self.get_parameter('apriltag.tag_size').value
        self.debug_mode = self.get_parameter('system.debug').value
        self.number_vehicles = self.get_parameter('system.number_vehicles').value
        self.dropout_timeout = self.get_parameter('system.dropout_timeout').value
        camera_fps = self.get_parameter('camera.fps').value

        # 3. Initialize AprilTag Detector
        self.detector = Detector(
            families='tag36h11',
            nthreads=self.get_parameter('apriltag.threads').value,
            quad_decimate=self.get_parameter('apriltag.quad_decimate').value,
            quad_sigma=self.get_parameter('apriltag.quad_sigma').value,
            refine_edges=self.get_parameter('apriltag.refine_edges').value,
            decode_sharpening=self.get_parameter('apriltag.decode_sharpening').value,
        )
        self.target_tag_id = self.get_parameter('system.target_tag_id').value
        self.min_track_margin = self.get_parameter('apriltag.min_track_margin').value
        self.fallback_sharpen_strength = self.get_parameter('apriltag.fallback_sharpen_strength').value
        if not math.isfinite(self.fallback_sharpen_strength) or self.fallback_sharpen_strength < 0:
            raise ValueError('apriltag.fallback_sharpen_strength must be finite and nonnegative')
        self.fallback_detector = None
        if self.target_tag_id >= 0:
            self.fallback_detector = Detector(
                families='tag36h11', nthreads=self.get_parameter('apriltag.threads').value,
                quad_decimate=self.get_parameter('apriltag.fallback_decimate').value,
                quad_sigma=self.get_parameter('apriltag.quad_sigma').value,
                refine_edges=self.get_parameter('apriltag.refine_edges').value,
                decode_sharpening=self.get_parameter('apriltag.decode_sharpening').value)
        self.target_retry = (TargetRetry(self.fallback_detector, self.target_tag_id, self.min_track_margin,
                                         self.camera_params, self.tag_size, self.fallback_sharpen_strength)
                             if self.fallback_detector is not None else None)

        # 4. Initialize Camera & Format Converter
        self.camera = None
        self.converter = pylon.ImageFormatConverter()
        self.converter.OutputPixelFormat = pylon.PixelType_Mono8
        self.converter.OutputBitAlignment = pylon.OutputBitAlignment_MsbAligned
        self.initialise_camera()

        # 5. Setup ROS Publishers
        qos = QoSProfile(depth=10, reliability=ReliabilityPolicy.BEST_EFFORT)
        self.preview_publisher = self.create_publisher(CompressedImage, '/ips/camera/preview/compressed', qos)
        self.preview_interval = 1.0 / max(0.1, self.get_parameter('system.preview_fps').value)
        self.last_preview = 0.0
        self.tag_front_edge = self.get_parameter('system.tag_front_edge').value
        if self.tag_front_edge not in ('unset', 'edge01', 'edge12', 'edge23', 'edge30'):
            raise ValueError('system.tag_front_edge must be unset or a calibrated corner pair')
        self.image_pose_publishers = {}
        self.observation_publishers = {}

        for i in range(0, self.number_vehicles):
            topic_name = f'vehicle_{i}/vehicleObservation'
            self.observation_publishers[i] = self.create_publisher(VehicleObservation, topic_name, qos)
            self.image_pose_publishers[i] = self.create_publisher(PointStamped, f'vehicle_{i}/image_pose', qos)

        # 6. Setup Debug Window & Timing
        if self.debug_mode:
            self.window_name = 'IPS AprilTag Debug'
            cv2.namedWindow(self.window_name, cv2.WINDOW_NORMAL)
            cv2.resizeWindow(self.window_name, 800, 800)

            self.last_seen = {}
            self.last_centers = {}
            self.lost_tags = set()
            self.failure_heatmap = None

        self.fps_start = time.time()
        self.frames = 0
        self.fps = 0.0

        # 7. Start Timer Loop
        timer_period = 1.0 / camera_fps
        self.timer = self.create_timer(timer_period, self.timer_callback)
        self.get_logger().info("AprilTag Positioning Node Initialized Successfully.")

    def initialise_camera(self):
        try:
            tl_factory = pylon.TlFactory.GetInstance()
            self.camera = pylon.InstantCamera(tl_factory.CreateFirstDevice())
            self.camera.Open()

            self.get_logger().info(f"Opened camera: {self.camera.GetDeviceInfo().GetModelName()}")

            self.camera.ExposureAuto.Value = 'Off'
            self.camera.ExposureTime.Value = self.get_parameter('camera.exposure').value
            self.camera.GainAuto.Value = 'Off'
            self.camera.Gain.Value = self.get_parameter('camera.gain').value
            self.camera.BlackLevel.Value = self.get_parameter('camera.black_level').value

            self.camera.StartGrabbing(pylon.GrabStrategy_LatestImageOnly)

        except genicam.GenericException as e:
            self.get_logger().error(f"Error while opening camera: {e.GetDescription()}")
            sys.exit(1)

    def timer_callback(self):
        if self.camera is None or not self.camera.IsGrabbing():
            return

        try:
            grabResult = self.camera.RetrieveResult(10, pylon.TimeoutHandling_Return)
        except genicam.GenericException as e:
            self.get_logger().error(f"Camera Grab Exception: {e.GetDescription()}")
            return

        # Record the exact time the frame was grabbed for latency compensation
        frame_time = self.get_clock().now().to_msg()

        if not grabResult or not grabResult.GrabSucceeded():
            if grabResult:
                grabResult.Release()
            return

        # Convert Image
        image = self.converter.Convert(grabResult)
        gray_img = image.GetArray()
        
        # AprilTag Detection
        detected = self.detector.detect(
            gray_img, 
            estimate_tag_pose=True, 
            camera_params=self.camera_params, 
            tag_size=self.tag_size
        )
        if self.target_retry is not None:
            self.target_retry.observe(detected)
            if not any(self.target_retry.valid(tag) for tag in detected):
                accepted = self.target_retry.detect(gray_img)
                if accepted:
                    detected = [tag for tag in detected if tag.tag_id != self.target_tag_id] + accepted

        if time.monotonic() - self.last_preview >= self.preview_interval:
            self.publish_preview(gray_img, detected, frame_time)

        # Track dropped AprilTag detections in debug mode
        if self.debug_mode:
            self.update_debug_tracking(detected, gray_img)

        self.publish_observations(detected, gray_img.shape, frame_time)

        # Debug Visualization
        if self.debug_mode:
            self.render_debug_view(gray_img, detected)

        # Release the buffer back to Pylon
        grabResult.Release()

    def publish_preview(self, gray_img, detected, frame_time):
        """Publish a brightened preview; detection uses the original frame."""
        preview = cv2.cvtColor(cv2.convertScaleAbs(gray_img, alpha=1.8), cv2.COLOR_GRAY2BGR)
        for tag in detected:
            corners = tag.corners.astype(int)
            cv2.polylines(preview, [corners], True, (30, 220, 60), 5)
            center = tuple(tag.center.astype(int))
            cv2.putText(preview, f'ID {tag.tag_id}', (center[0] + 25, center[1] - 25),
                        cv2.FONT_HERSHEY_SIMPLEX, 1.2, (30, 220, 60), 3)
        preview = cv2.resize(preview, (816, 818))
        ok, encoded = cv2.imencode('.jpg', preview, [cv2.IMWRITE_JPEG_QUALITY, 75])
        if ok:
            msg = CompressedImage()
            msg.header.stamp = frame_time
            msg.format = 'jpeg'
            msg.data = encoded.tobytes()
            self.preview_publisher.publish(msg)
        self.last_preview = time.monotonic()

    def publish_observations(self, detected, image_shape, frame_time):
        """Publish each detected vehicle and, when calibrated, its image pose."""
        for tag in detected:
            vehicle_id = tag.tag_id
            if vehicle_id not in self.observation_publishers:
                continue
            observation = VehicleObservation()
            observation.vehicle_id = vehicle_id
            observation.header.stamp = frame_time
            observation.header.frame_id = 'map'
            observation.valid_after_stamp = frame_time
            observation.pose.position.x = float(tag.pose_t[0][0])
            observation.pose.position.y = float(tag.pose_t[1][0])
            observation.pose.position.z = float(tag.pose_t[2][0])

            # Preserve the existing legacy orientation field; it is not a
            # calibrated quaternion. The demo uses image_pose instead.
            observation.pose.orientation.x = math.atan2(float(tag.pose_t[1][0]), float(tag.pose_t[0][0]))
            observation.pose.orientation.y = 0
            observation.pose.orientation.z = 0
            observation.pose.orientation.w = 0
            self.observation_publishers[vehicle_id].publish(observation)
            if (self.tag_front_edge != 'unset' and tag.hamming == 0 and
                    tag.decision_margin >= self.min_track_margin):
                try:
                    x, y, heading = image_pose(
                        tag.center, tag.corners, image_shape[1], image_shape[0], self.tag_front_edge)
                    pose = PointStamped()
                    pose.header.stamp = frame_time
                    pose.header.frame_id = 'camera_image_pixels'
                    pose.point.x, pose.point.y, pose.point.z = x, y, heading
                    self.image_pose_publishers[vehicle_id].publish(pose)
                except ValueError as exc:
                    self.get_logger().warning(f'Invalid image pose: {exc}')

    def update_debug_tracking(self, detected, gray_img):
        now = time.time()

        if self.failure_heatmap is None:
            self.failure_heatmap = np.zeros(gray_img.shape, dtype=np.float32)

        detected_ids = set()

        for tag in detected:
            tag_id = tag.tag_id

            if tag_id not in self.observation_publishers:
                continue

            detected_ids.add(tag_id)
            self.last_seen[tag_id] = now
            self.last_centers[tag_id] = tuple(tag.center.astype(int))

            # Allow a new dropout to be recorded if the tag returns
            self.lost_tags.discard(tag_id)

        for tag_id, last_seen in self.last_seen.items():
            if tag_id in detected_ids:
                continue

            if tag_id in self.lost_tags:
                continue

            if now - last_seen < self.dropout_timeout:
                continue

            x, y = self.last_centers[tag_id]
            self.failure_heatmap[y, x] += 1.0

            # Count only one event for this continuous dropout
            self.lost_tags.add(tag_id)

    def apply_heatmap_overlay(self, display_img):
        if self.failure_heatmap is None or not np.any(self.failure_heatmap):
            return display_img

        # Blur individual failure points into visible regions
        blurred = cv2.GaussianBlur(
            self.failure_heatmap,
            (0, 0),
            sigmaX=30
        )

        # Normalize heat intensity to 0-255
        normalized = cv2.normalize(
            blurred,
            None,
            0,
            255,
            cv2.NORM_MINMAX
        ).astype(np.uint8)

        # Convert normalized intensity to heat-map colors
        heatmap = cv2.applyColorMap(normalized, cv2.COLORMAP_JET)

        # Blend heat map with the camera image
        blended = cv2.addWeighted(
            display_img,
            0.75,
            heatmap,
            0.25,
            0
        )

        # Leave areas without failure data unchanged
        mask = normalized > 0
        display_img[mask] = blended[mask]

        return display_img

    def render_debug_view(self, gray_img, detected):
        display_img = cv2.cvtColor(gray_img, cv2.COLOR_GRAY2BGR)

        # Heat Map Overlay
        display_img = self.apply_heatmap_overlay(display_img)
        
        # FPS Calculation
        self.frames += 1
        current_time = time.time()
        if current_time - self.fps_start > 1.0:
            self.fps = self.frames / (current_time - self.fps_start)
            self.frames = 0
            self.fps_start = current_time

        # Status Overlay
        info_color = (0, 255, 0) if len(detected) > 0 else (0, 0, 255)
        cv2.putText(display_img, f"FPS: {self.fps:.1f}", (20, 50), cv2.FONT_HERSHEY_SIMPLEX, 1, info_color, 2)
        cv2.putText(display_img, f"Tags: {len(detected)}", (20, 90), cv2.FONT_HERSHEY_SIMPLEX, 1, info_color, 2)
        
        for tag in detected:
            # Draw Tag Bounding Box
            for idx in range(len(tag.corners)):
                pt1 = tuple(tag.corners[idx - 1].astype(int))
                pt2 = tuple(tag.corners[idx].astype(int))
                cv2.line(display_img, pt1, pt2, (0, 255, 0), 2)
            
            # Draw Orientation Arrow
            center = tuple(tag.center.astype(int))
            top = tuple(((tag.corners[2] + tag.corners[3]) / 2).astype(int))
            cv2.arrowedLine(display_img, center, top, (0, 0, 255), 4, tipLength=0.3)

            # Draw Tag ID
            cv2.putText(display_img, str(tag.tag_id), (center[0]-10, center[1]+10), 
                        cv2.FONT_HERSHEY_SIMPLEX, 1, (255, 255, 0), 2)

        cv2.imshow(self.window_name, display_img)
        cv2.waitKey(1)

    def destroy_node(self):
        self.get_logger().info("Shutting down AprilTag node and releasing camera...")
        if self.camera is not None and self.camera.IsOpen():
            self.camera.StopGrabbing()
            self.camera.Close()
        if self.debug_mode:
            cv2.destroyAllWindows()
        super().destroy_node()


def main(args=None):
    rclpy.init(args=args)
    node = VehicleDetectionNode()
    
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()
