"""depth_probe: read the depth image at the YOLO target box and log it.

Learning tool for Step 9. Matches detections to depth frames by timestamp.
"""
from collections import OrderedDict

import numpy as np
import rclpy
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from rclpy.executors import ExternalShutdownException
from rcl_interfaces.msg import ParameterDescriptor, FloatingPointRange
from sensor_msgs.msg import Image
from cv_bridge import CvBridge

from vision_interfaces.msg import DetectionArray


class DepthProbe(Node):
    def __init__(self):
        super().__init__('depth_probe')

        self.declare_parameter(
            'target_class',
            'person',
            ParameterDescriptor(
                description='Class name to measure. Read live.',
            ),
        )

        self.declare_parameter(
            'cache_size',
            10,
            ParameterDescriptor(
                description='How many recent depth images to keep for stamp matching.',
                read_only=True,
            ),
        )

        self.declare_parameter(
            'patch_fraction',
            0.2,
            ParameterDescriptor(
                description='Patch size as a fraction of the box width/height. Read live.',
                floating_point_range=[
                    FloatingPointRange(from_value=0.01, to_value=1.0, step=0.0)
                ],
            ),
        )

        # Read-only value: read once at startup.
        self.cache_size = self.get_parameter('cache_size').value

        self.bridge = CvBridge()
        # key: (sec, nanosec) -> depth image as a NumPy float32 array (height x width)
        self.depth_cache = OrderedDict()

        self.depth_sub = self.create_subscription(
            msg_type=Image,
            topic='camera/depth/image_raw',
            callback=self.depth_callback,
            qos_profile=qos_profile_sensor_data,
        )
        self.detections_sub = self.create_subscription(
            msg_type=DetectionArray,
            topic='detections',
            callback=self.detections_callback,
            qos_profile=10,
        )

    def depth_callback(self, msg):
        img_cv = self.bridge.imgmsg_to_cv2(msg, desired_encoding='passthrough')
        key = (msg.header.stamp.sec, msg.header.stamp.nanosec)
        self.depth_cache[key] = img_cv
        if len(self.depth_cache) > self.cache_size:
            self.depth_cache.popitem(last=False)

    def detections_callback(self, msg):
        key = (msg.header.stamp.sec, msg.header.stamp.nanosec)
        if key not in self.depth_cache:
            self.get_logger().warn(
                'No depth image with this stamp in the cache.',
                throttle_duration_sec=2.0,
            )
            return
        depth_img = self.depth_cache[key]

        height, width = depth_img.shape
        center_depth = float(depth_img[height // 2, width // 2])
        target_class = self.get_parameter('target_class').value

        # Highest-confidence detection of the target class.
        best_detection = None
        max_conf = 0.0
        for det in msg.detections:
            if det.class_name == target_class and det.confidence > max_conf:
                max_conf = det.confidence
                best_detection = det

        if best_detection is None:
            self.get_logger().info(
                f"No '{target_class}' found. Center depth: {center_depth:.3f} m"
            )
            return

        box = best_detection.box
        # Box center in pixels, kept inside the image (x_max can be exactly 1.0).
        u = min(width - 1, int((box.x_min + box.x_max) / 2 * width))
        v = min(height - 1, int((box.y_min + box.y_max) / 2 * height))

        pixel_depth = float(depth_img[v, u])   # rows first
        patch_fraction = self.get_parameter('patch_fraction').value
        median_depth, valid_count = self.robust_depth(depth_img, box, patch_fraction)

        median_text = f'{median_depth:.3f} m' if median_depth is not None else 'none'
        self.get_logger().info(
            f'center={center_depth:.3f} m | {target_class} '
            f'(conf {max_conf:.2f}) at (u={u}, v={v}): '
            f'pixel={pixel_depth:.3f} m, median={median_text} '
            f'from {valid_count} valid px'
        )

    def robust_depth(self, depth, box, fraction):
        """Median of the finite depth values in the middle patch of the box.

        Returns (median_or_None, number_of_valid_pixels).
        """
        height, width = depth.shape

        # Box center in pixels
        u = (box.x_min + box.x_max) / 2 * width
        v = (box.y_min + box.y_max) / 2 * height
        # Box size in pixels
        box_w = (box.x_max - box.x_min) * width
        box_h = (box.y_max - box.y_min) * height

        # Half the patch size, at least 1 pixel
        half_w = max(1, int(box_w * fraction / 2))
        half_h = max(1, int(box_h * fraction / 2))
        # Patch edges, clamped to the image
        u0 = max(0, int(u) - half_w)
        u1 = min(width, int(u) + half_w)
        v0 = max(0, int(v) - half_h)
        v1 = min(height, int(v) + half_h)

        patch = depth[v0:v1, u0:u1]            # rows first
        valid = patch[np.isfinite(patch)]

        if valid.size == 0:
            return (None, 0)
        return (float(np.median(valid)), int(valid.size))


def main(args=None):
    rclpy.init(args=args)
    node = DepthProbe()
    try:
        rclpy.spin(node)
    except (KeyboardInterrupt, ExternalShutdownException):
        pass
    finally:
        node.destroy_node()
        rclpy.try_shutdown()


if __name__ == '__main__':
    main()
