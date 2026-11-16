# One-Shot Visual Object Navigation with DINOv2 and ROS 2

A simulated mobile robot that drives to an object you show it in one or a few reference photos, **without training a detector for that object**. Built with **ROS 2 Jazzy**, **Gazebo Harmonic**, PyTorch on the GPU, and C++ control nodes.

> **Status: work in progress.** The furnished simulation room, the robot with an RGB-D camera, a YOLO detection baseline, and a C++ follower with a safety watchdog are working. The DINOv2 matcher (the one-shot part) is in development.

---

## The goal

Most robot detectors only know a fixed list of classes (for example, the 80 COCO classes in YOLO). This project aims for something more flexible: give the robot a photo of *a specific object*, such as a red toolbox, and it finds that object in its camera view and drives to it.

Target pipeline:

1. **DINOv2 matcher (Python, GPU).** Extracts dense patch features from each camera frame with DINOv2 (ViT-S/14), compares them with the features of the reference images by cosine similarity, and turns the similarity heatmap into a target region.
2. **3D projection (C++).** Combines the target region with the aligned depth image and the camera intrinsics, and projects the target to a 3D point with the pinhole model: X = (u − cx)·Z / fx, Y = (v − cy)·Z / fy, using a robust (median) depth.
3. **Navigation (C++).** Transforms the point into the robot's frame and drives to it, with a watchdog that stops the robot when perception goes silent.

This task is known in research as instance image-goal navigation. The aim here is a complete, measured ROS 2 system on modest hardware (a 4 GB laptop GPU), not a new method.

```mermaid
flowchart LR
    REF["Reference images"] --> MATCH
    subgraph Perception
        MATCH["dinov2_matcher<br/>(in development)"]
    end
    CAM["RGB-D camera"] -- "color" --> MATCH
    CAM -- "depth + camera_info" --> PROJ
    MATCH -- "target region" --> PROJ["3D projection, C++<br/>(planned)"]
    PROJ -- "PointStamped" --> NAV["Navigation, C++<br/>(planned)"]
    NAV -- "cmd_vel" --> ROBOT["Diff-drive robot"]
```

---

## Packages

| Package | Build type | Contents |
|---|---|---|
| `vision_interfaces` | `ament_cmake` | Custom messages: `BoundingBox`, `Detection`, `DetectionArray` |
| `vision_sim` | `ament_python` | Gazebo worlds, local models, bridge configuration, simulation launch file |
| `vision_perception` | `ament_python` | `yolo_detector` (deep learning baseline), `color_detector` (classical HSV baseline) |
| `vision_control` | `ament_cmake` (C++) | `person_follower`: steers and drives toward a detected target, with a watchdog |

### Message definitions

```
# BoundingBox.msg  (normalized coordinates, 0 to 1)
float32 x_min
float32 y_min
float32 x_max
float32 y_max

# Detection.msg
string class_name
int32 class_id
float32 confidence
BoundingBox box

# DetectionArray.msg
std_msgs/Header header
Detection[] detections
```

The header lives on the array rather than on each detection, because every detection in a frame shares the same source image.

### Worlds

| World | Contents | Purpose |
|---|---|---|
| `room_world.sdf` (default) | A furnished 10 m x 7 m room: realistic Fuel furniture, 3D-scanned household objects, look-alike distractors, and the robot | One-shot object navigation (main world) |
| `robot_world.sdf` | Four Fuel objects (person, chair, bicycle, car) and the robot on an open floor | Simple tests of control and depth |

### Topics bridged from Gazebo

| ROS topic | Type | Direction |
|---|---|---|
| `/camera/image_raw` | `sensor_msgs/Image` (RGB) | Gazebo → ROS |
| `/camera/depth/image_raw` | `sensor_msgs/Image` (`32FC1`, meters) | Gazebo → ROS |
| `/camera/camera_info` | `sensor_msgs/CameraInfo` | Gazebo → ROS |
| `/clock` | `rosgraph_msgs/Clock` | Gazebo → ROS |
| `/odom` | `nav_msgs/Odometry` | Gazebo → ROS |
| `/cmd_vel` | `geometry_msgs/Twist` | ROS → Gazebo |

The robot's camera has a 1.05 rad horizontal field of view, giving intrinsics fx = fy = 552.47 px, cx = 320, cy = 240, with no distortion.

---

## Setup and installation

### Requirements

- Ubuntu 24.04
- ROS 2 Jazzy (`ros-jazzy-desktop`)
- Gazebo Harmonic via `ros-jazzy-ros-gz`
- An NVIDIA GPU with a working driver (developed on an RTX 2050, 4 GB)
- Python 3.12 (the system interpreter; **not** conda)

### 1. System packages

```bash
sudo apt install ros-jazzy-desktop ros-dev-tools ros-jazzy-ros-gz \
                 ros-jazzy-cv-bridge python3-opencv python3-venv \
                 ros-jazzy-teleop-twist-keyboard
```

### 2. Clone and create the Python environment

```bash
git clone https://github.com/Sulojan2027/ros2-vision-autonomy.git
cd ros2-vision-autonomy

/usr/bin/python3 -m venv --system-site-packages .venv
touch .venv/COLCON_IGNORE
source .venv/bin/activate

pip install torch torchvision --index-url https://download.pytorch.org/whl/cu126
pip install -r requirements.txt
```

`--system-site-packages` lets the venv see ROS's Python packages (`rclpy`, `cv_bridge`). `requirements.txt` pins `numpy<2`, because ROS's `cv_bridge` is built against NumPy 1.x.

### 3. Model weights and scanned objects

```bash
mkdir -p models && (cd models && python -c "from ultralytics import YOLO; YOLO('yolo26n.pt')")
python3 src/vision_sim/tools/prepare_scanned_models.py
```

The second command makes local copies of the 3D-scanned household objects used in `room_world.sdf` (it fixes their texture paths and shrinks the textures to save GPU memory). Run it before the first build.

### 4. Build

```bash
source /opt/ros/jazzy/setup.bash
python -m colcon build --symlink-install
source install/setup.bash
```

Build with the venv's `python -m colcon`, not plain `colcon build`, so the nodes' shebangs point to the venv's Python.

### 5. Run

```bash
# Terminal 1: simulation and bridge (room_world.sdf by default)
ros2 launch vision_sim sim.launch.py

# Terminal 2: YOLO detector
ros2 run vision_perception yolo_detector --ros-args \
  -p use_sim_time:=true -p model_path:=$(pwd)/models/yolo26n.pt

# Terminal 3: camera view (select /camera/image_annotated)
ros2 run rqt_image_view rqt_image_view

# Terminal 4: C++ person follower
ros2 run vision_control person_follower --ros-args -p use_sim_time:=true
```

The first launch downloads the furniture models from Gazebo Fuel (about 110 MB). Before launching, check that no old simulation is still running (`pgrep -af "gz sim"`). Run on AC power: on battery, the GPU throttles and the simulation slows down.

---

## License

The packages in this repository are licensed under the Apache License 2.0.

This project uses [Ultralytics YOLO](https://github.com/ultralytics/ultralytics), which is licensed under **AGPL-3.0**. If you build on this project, review the Ultralytics license terms, especially before any closed-source or commercial use.

Gazebo Fuel models used in the worlds are subject to their respective authors' licenses (OpenRobotics models: CC-BY 4.0 or CC0; GoogleResearch scanned objects: CC-BY 4.0, Google LLC). The floor texture in `room_world.sdf` is generated by `src/vision_sim/tools/make_wood_floor.py`.
