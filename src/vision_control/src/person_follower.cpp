#include <algorithm>
#include <chrono>
#include <cmath>
#include <memory>
#include <optional>
#include <string>

#include "rclcpp/rclcpp.hpp"
#include "geometry_msgs/msg/twist.hpp"
#include "vision_interfaces/msg/detection_array.hpp"

using namespace std::chrono_literals;
using DetectionArray = vision_interfaces::msg::DetectionArray;
using Detection = vision_interfaces::msg::Detection;
using Twist = geometry_msgs::msg::Twist;

class PersonFollower : public rclcpp::Node
{
public:
  PersonFollower()
  : Node("person_follower")
  {
    declare_parameter<std::string>("target_class", "person");
    declare_parameter<double>("k_angular", 1.0);
    declare_parameter<double>("k_linear", 1.0);
    declare_parameter<double>("target_box_height", 0.6);
    declare_parameter<double>("center_deadband", 0.05);
    declare_parameter<double>("max_linear", 0.5);
    declare_parameter<double>("max_angular", 1.0);
    declare_parameter<double>("watchdog_timeout", 1.0);

    cmd_pub_ = create_publisher<Twist>("cmd_vel", 10);

    det_sub_ = create_subscription<DetectionArray>(
      "detections", 10,
      [this](DetectionArray::ConstSharedPtr msg) { on_detections(msg); });

    watchdog_timer_ = create_timer(100ms, [this]() { watchdog_check(); });

    RCLCPP_INFO(get_logger(), "Person follower ready");
  }

  void stop()
  {
    cmd_pub_->publish(Twist());
  }

private:
  void on_detections(DetectionArray::ConstSharedPtr msg)
  {
    last_detection_time_ = now();

    const std::string target = get_parameter("target_class").as_string();
    const double k_ang = get_parameter("k_angular").as_double();
    const double k_lin = get_parameter("k_linear").as_double();
    const double box_h_target = get_parameter("target_box_height").as_double();
    const double deadband = get_parameter("center_deadband").as_double();
    const double max_lin = get_parameter("max_linear").as_double();
    const double max_ang = get_parameter("max_angular").as_double();

    // Pick the highest-confidence detection of the target class.
    const Detection * best = nullptr;
    for (const auto & det : msg->detections) {
      if (det.class_name == target &&
        (best == nullptr || det.confidence > best->confidence))
      {
        best = &det;
      }
    }

    // Target not in this frame: stop (later this could become a search).
    if (best == nullptr) {
      stop();
      RCLCPP_INFO_THROTTLE(get_logger(), *get_clock(), 1000,
        "No '%s' in view, stopped", target.c_str());
      return;
    }

    // Steering: horizontal offset of the box center from the image center.
    const double cx =
      (static_cast<double>(best->box.x_min) + static_cast<double>(best->box.x_max)) / 2.0;
    double e_x = 0.5 - cx;
    if (std::abs(e_x) < deadband) {
      e_x = 0.0;
    }

    // Distance proxy: a taller box means a closer target.
    const double h =
      static_cast<double>(best->box.y_max) - static_cast<double>(best->box.y_min);

    double w = k_ang * e_x;
    double v = k_lin * (box_h_target - h);

    w = std::clamp(w, -max_ang, max_ang);
    v = std::clamp(v, 0.0, max_lin);  // never reverse: the camera can't see behind

    Twist cmd;
    cmd.linear.x = v;
    cmd.angular.z = w;
    cmd_pub_->publish(cmd);

    RCLCPP_INFO_THROTTLE(get_logger(), *get_clock(), 1000,
      "target=%s conf=%.2f e_x=%.2f h=%.2f -> v=%.2f w=%.2f",
      target.c_str(), best->confidence, e_x, h, v, w);
  }

  void watchdog_check()
  {
    if (!last_detection_time_) {
      return;  // no detections yet
    }

    const double age = (now() - *last_detection_time_).seconds();
    if (age > get_parameter("watchdog_timeout").as_double()) {
      stop();
      RCLCPP_WARN_THROTTLE(get_logger(), *get_clock(), 1000,
        "No detections for %.1f s, robot stopped by watchdog", age);
    }
  }

  rclcpp::Publisher<Twist>::SharedPtr cmd_pub_;
  rclcpp::Subscription<DetectionArray>::SharedPtr det_sub_;
  rclcpp::TimerBase::SharedPtr watchdog_timer_;
  std::optional<rclcpp::Time> last_detection_time_;
};

int main(int argc, char ** argv)
{
  rclcpp::init(argc, argv);
  auto node = std::make_shared<PersonFollower>();
  rclcpp::spin(node);

  if (rclcpp::ok()) {
    node->stop();
  }

  rclcpp::shutdown();
  return 0;
}