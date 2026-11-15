# One-Shot Visual Object Navigation with DINOv2 and ROS 2

A simulated mobile robot that drives to an object you show it in one or a few reference photos, **without training a detector for that object**. Built with **ROS 2 Jazzy**, **Gazebo Harmonic**, PyTorch on the GPU, and C++ control nodes.

> **Status: work in progress.** The robot, the RGB-D camera, a YOLO detection baseline, depth reading, and a C++ follower with a safety watchdog are working. The DINOv2 matcher (the one-shot part) is the next step. Results below are only for what is built so far.

![YOLO detections in the Gazebo world](docs/detection_demo.png)

*YOLO26n detecting a person, car, chair, and bicycle in the simulated `detection_world`.*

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
        MATCH["dinov2_matcher<br/>(planned)"]
    end
    CAM["RGB-D camera"] -- "color" --> MATCH
    CAM -- "depth + camera_info" --> PROJ
    MATCH -- "target region" --> PROJ["3D projection, C++<br/>(planned)"]
    PROJ -- "PointStamped" --> NAV["Navigation, C++<br/>(planned)"]
    NAV -- "cmd_vel" --> ROBOT["Diff-drive robot"]
```

---

## Progress

- [x] ROS 2 fundamentals: nodes, topics, parameters, launch files, custom messages
- [x] Gazebo simulation bridged into ROS 2 on sim time
- [x] Classical detection with OpenCV (HSV baseline)
- [x] Deep learning detection with YOLO on the GPU (baseline for COCO objects)
- [x] Differential-drive robot with an onboard camera
- [x] C++ person follower (proportional control) with a sim-time watchdog
- [x] RGB-D camera: depth image and camera intrinsics bridged into ROS 2, depth verified against ground truth
- [ ] DINOv2 one-shot matcher (reference images → target region)
- [ ] C++ 3D projection node (target region + depth → 3D point)
- [ ] TF tree and navigation to the 3D target
- [ ] Evaluation, demo video, write-up

---

## Current system

```mermaid
flowchart LR
    subgraph Gazebo["Gazebo Harmonic"]
        CAM["RGB-D camera<br/>640x480 @ 30 FPS"]
        DD["DiffDrive plugin"]
        CLK["Simulation clock"]
    end

    BR["gz_bridge<br/>(ros_gz_bridge)"]

    subgraph ROS["ROS 2 Jazzy"]
        DET["yolo_detector<br/>(PyTorch, CUDA)"]
        FOL["person_follower<br/>(C++)"]
        PROBE["depth_probe"]
        VIEW["rqt_image_view"]
    end

    CAM -- "color, depth, camera_info" --> BR
    CLK -- "clock" --> BR
    DD -- "odom" --> BR
    BR -- "/camera/image_raw" --> DET
    BR -- "/camera/depth/image_raw" --> PROBE
    DET -- "/detections" --> FOL
    DET -- "/detections" --> PROBE
    DET -- "/camera/image_annotated" --> VIEW
    FOL -- "/cmd_vel" --> BR
    BR -- "cmd_vel" --> DD
```

Key design points:

- **Sim time throughout.** Every node runs with `use_sim_time: true`, so timestamps and timers follow Gazebo's clock, including when the simulation is paused or runs slower than real time.
- **Outputs stay tied to their frame.** Every `DetectionArray` and annotated image carries the header (sim-time stamp and `frame_id`) of the source image. Color and depth frames share the same stamp, so nodes can match them exactly.
- **Empty arrays are meaningful.** Detectors publish every frame, even with zero detections, so silence means "stalled or crashed," not "nothing seen."
- **Silence stops the robot.** Gazebo's DiffDrive keeps executing the last command forever. The follower runs a sim-time watchdog that publishes a zero command when detections stop arriving.
- **Sensor-data QoS.** Image subscriptions use best-effort delivery with a small queue, so stale frames are dropped rather than queued.

---

## Packages

| Package | Build type | Contents |
|---|---|---|
| `vision_interfaces` | `ament_cmake` | Custom messages: `BoundingBox`, `Detection`, `DetectionArray` |
| `vision_sim` | `ament_python` | Gazebo worlds, bridge configuration, simulation launch file |
| `vision_perception` | `ament_python` | `yolo_detector` (deep learning), `color_detector` (classical HSV baseline), `depth_probe` (reads depth at a detection) |
| `vision_control` | `ament_cmake` (C++) | `person_follower`: steers and drives toward a detected target, with a watchdog |
| `my_first_pkg` | `ament_python` | Learning exercises, and a `fake_detector` for testing controllers without simulation |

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
| `camera_world.sdf` | Primitive shapes and a static camera | Bridge and color-detector testing |
| `detection_world.sdf` | Person, car, chair, and bicycle from Gazebo Fuel, static camera | YOLO detection (COCO classes) |
| `robot_world.sdf` | The same objects plus a differential-drive robot with an RGB-D camera | Control, depth, and (next) one-shot navigation |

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

## Requirements

- Ubuntu 24.04
- ROS 2 Jazzy (`ros-jazzy-desktop`)
- Gazebo Harmonic via `ros-jazzy-ros-gz`
- An NVIDIA GPU with a working driver (developed on an RTX 2050, 4 GB)
- Python 3.12 (the system interpreter; **not** conda)

---

## Setup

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
```

`--system-site-packages` lets the venv see ROS's apt-installed Python packages (`rclpy`, `cv_bridge`). `COLCON_IGNORE` stops colcon from treating the venv as a package.

### 3. Install PyTorch and the detector dependencies

Install PyTorch with CUDA using the command from [pytorch.org](https://pytorch.org/get-started/locally/), for example:

```bash
pip install torch torchvision --index-url https://download.pytorch.org/whl/cu126
pip install -r requirements.txt
```

`requirements.txt` pins `numpy<2` and `opencv-python<4.12`. ROS's `cv_bridge` is compiled against NumPy 1.x and fails to import if NumPy 2 shadows the system version.

Verify the environment:

```bash
source /opt/ros/jazzy/setup.bash
python check_env.py
```

Expected: NumPy 1.26 loaded from `/usr/lib/python3/dist-packages`, `cv_bridge` from `/opt/ros/jazzy`, `torch` and `ultralytics` from `.venv`, and `torch.cuda.is_available(): True`.

### 4. Download the model weights

Weights are not committed to the repository.

```bash
mkdir -p models && cd models
python -c "from ultralytics import YOLO; YOLO('yolo26n.pt')"
cd ..
```

### 5. Build with the venv's Python

```bash
source /opt/ros/jazzy/setup.bash
python -m colcon build --symlink-install
source install/setup.bash
```

Building through the venv's Python writes it into each node's shebang, so `ros2 run` and `ros2 launch` use the venv automatically without activating it. Plain `colcon build` uses the system Python instead, and the detector then fails with `No module named 'ultralytics'`. Check with:

```bash
head -1 install/vision_perception/lib/vision_perception/yolo_detector
# expected: #!/<path to repo>/.venv/bin/python
```

---

## Running

Run each command in its own terminal, after `source install/setup.bash`. The launch file sets the NVIDIA PRIME offload variables, so Gazebo renders on the discrete GPU on hybrid-graphics laptops. The first launch may pause while Fuel models download.

### Robot world: follow a person

```bash
# Terminal 1: simulation and bridge
ros2 launch vision_sim sim.launch.py world:=robot_world.sdf

# Terminal 2: YOLO detector
ros2 run vision_perception yolo_detector --ros-args \
  -p use_sim_time:=true \
  -p model_path:=$(pwd)/models/yolo26n.pt

# Terminal 3: view detections (select /camera/image_annotated)
ros2 run rqt_image_view rqt_image_view

# Terminal 4: C++ person follower
ros2 run vision_control person_follower --ros-args -p use_sim_time:=true
```

To drive manually instead, close the follower and run `ros2 run teleop_twist_keyboard teleop_twist_keyboard`. Run only one node that publishes `cmd_vel` at a time.

### Robot world: read depth at a detection

With Terminals 1 and 2 running (and the robot standing still):

```bash
ros2 run vision_perception depth_probe --ros-args -p use_sim_time:=true
```

It matches each `DetectionArray` to the depth frame with the same stamp and logs the depth at the box center and the median depth over a small patch in the middle of the box.

### Static camera worlds

```bash
ros2 launch vision_sim sim.launch.py world:=detection_world.sdf   # YOLO on COCO objects
ros2 launch vision_sim sim.launch.py                               # shapes world
ros2 run vision_perception color_detector --ros-args -p use_sim_time:=true
```

The color detector publishes the same `DetectionArray` type, so downstream nodes work with either detector.

### Parameters

`yolo_detector`

| Parameter | Default | Live | Description |
|---|---|---|---|
| `model_path` | absolute path on the author's machine | No | Path to the weights. **Always pass it**, as shown above |
| `confidence_threshold` | `0.5` | **Yes** | Minimum confidence, 0.01 to 1.0 |
| `device` | `'0'` | No | `'0'` for the first GPU, or `'cpu'` |
| `image_size` | `640` | No | Inference resolution, a multiple of 32 |

`person_follower` (all read live)

| Parameter | Default | Description |
|---|---|---|
| `target_class` | `person` | Class to follow |
| `k_angular` | `1.0` | Steering gain on the horizontal offset of the box center |
| `k_linear` | `1.0` | Speed gain on (target box height − box height) |
| `target_box_height` | `0.6` | Box height (fraction of the image) at which the robot stops |
| `center_deadband` | `0.05` | Horizontal offset treated as centered |
| `max_linear` | `0.5` | Speed limit, m/s (never reverses) |
| `max_angular` | `1.0` | Turn-rate limit, rad/s |
| `watchdog_timeout` | `1.0` | Seconds of sim time without detections before stopping |

`depth_probe`

| Parameter | Default | Live | Description |
|---|---|---|---|
| `target_class` | `person` | Yes | Class to measure |
| `patch_fraction` | `0.2` | Yes | Patch size as a fraction of the box, 0.01 to 1.0 |
| `cache_size` | `10` | No | Number of recent depth frames kept for stamp matching |

Example of live tuning:

```bash
ros2 param set /yolo_detector confidence_threshold 0.3
ros2 param set /person_follower k_angular 2.0
```

---

## Results so far

Measured on an RTX 2050 (4 GB), Intel i5-12450H, **on AC power with the performance power profile**. On battery, both CPU and GPU throttle and timings are significantly worse.

| Measurement | Value |
|---|---|
| `color_detector` (HSV, CPU) | about 3 ms per frame |
| `yolo_detector` (YOLO26n, GPU) | about 8.7 ms per frame, spikes to about 17 ms when sharing the GPU with Gazebo |
| YOLO warm-up (first inference) | 1.7 to 2.4 s, done at startup before subscribing |
| YOLO confidence in `detection_world` | person 0.90, bicycle 0.90, car 0.82, chair 0.81 |
| GPU memory, robot world with RGB-D camera and YOLO | about 1.06 GB of 4 GB (Gazebo server 362 MB, GUI 449 MB, detector 186 MB) |
| Depth rendering cost | about 200 MB of extra GPU memory |
| Follower steering | stable for `k_angular` about 1 to 4; oscillates from about 8 |
| Watchdog | robot stops about 1 s after the detector is killed (`watchdog_timeout` 1.0) |
| Depth to the person (median of a patch of 20% of the box) | 2.925 m; the person's origin is 3.10 m ahead, the difference is body thickness |
| Pinhole check | box center at u = 157 gives X = (157 − 320) × 2.925 / 552.47 = −0.86 m, against a true sideways offset of 0.85 m |

The frame budget at 30 FPS is 33 ms, so YOLO leaves plenty of room. Most of the GPU is still free for DINOv2.

### Evaluation plan (not yet done)

The finished system will be judged on numbers, not only a demo:

- Success rate of reaching the correct object with similar distractors present, across distance, viewing angle, and number of reference images
- 3D localization error against Gazebo ground truth
- End-to-end latency, frame rate, and GPU memory
- DINOv2 against the YOLO baseline on COCO objects, and DINOv2 alone on objects YOLO does not know

---

## Troubleshooting notes

Lessons learned while building this, in case they save you time:

- **`ros2` or `gz` not found:** source `/opt/ros/jazzy/setup.bash`. In Jazzy, Gazebo is installed as ROS vendor packages, so `gz` also needs it.
- **`cv_bridge` crashes with a NumPy 1.x/2.x error:** NumPy 2 is shadowing the system NumPy. Reinstall with `pip install "numpy<2"` in the venv.
- **Node can't import `torch` or `ultralytics`:** check the executable's shebang. Rebuild with `python -m colcon build` from the activated venv.
- **CMake builds use the wrong Python** (for example, `No module named 'em'`): another Python on `PATH` (such as a uv-managed interpreter in `~/.local/bin`) is being picked up. Remove it or pin `-DPython3_EXECUTABLE=/usr/bin/python3`, then delete that package's `build/` folder.
- **`No module named 'ament_package'` during a C++ build:** ROS is not sourced in that terminal.
- **C++ timer ignores sim time:** use `create_timer`, not `create_wall_timer`.
- **GUI tools fail from the VS Code terminal:** VS Code installed as a snap can leak library paths. Run Gazebo, RViz, and `rqt` from a normal terminal.
- **RGB-D camera topics:** for an `rgbd_camera` sensor, Gazebo treats `<topic>` as a prefix (color on `<topic>/image`, depth on `<topic>/depth_image`). Check names with `gz topic -l` before writing the bridge config.
- **Depth values are `inf`:** nothing within the clip range at that pixel (sky, empty space). Filter with `np.isfinite` and use a median.
- **Low real-time factor or slow inference:** plug in the laptop and set the performance power profile.
- **`nvidia-smi`: driver/library version mismatch:** the driver was updated in the background. Reboot.
- **Topic exists but no data arrives:** check names and QoS with `ros2 topic info -v`. Wrong topic names and incompatible QoS fail silently.
- **YOLO detects nothing in the shapes world:** expected. The model only knows the 80 COCO classes; use `detection_world.sdf`.

---

## License

The packages in this repository are licensed under the Apache License 2.0.

This project uses [Ultralytics YOLO](https://github.com/ultralytics/ultralytics), which is licensed under **AGPL-3.0**. If you build on this project, review the Ultralytics license terms, especially before any closed-source or commercial use.

Gazebo Fuel models used in the worlds are subject to their respective authors' licenses.
