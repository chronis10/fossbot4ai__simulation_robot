// Gazebo Classic client overlay. All visuals are local to this viewer.
#include <array>
#include <atomic>
#include <chrono>
#include <cmath>
#include <mutex>
#include <unistd.h>

#include <gazebo/common/Events.hh>
#include <gazebo/gui/GuiPlugin.hh>
#include <gazebo/rendering/DynamicLines.hh>
#include <gazebo/rendering/LaserVisual.hh>
#include <gazebo/rendering/RenderingIface.hh>
#include <gazebo/rendering/Scene.hh>
#include <gazebo/rendering/UserCamera.hh>
#include <gazebo/rendering/ogre_gazebo.h>
#include <gazebo/transport/transport.hh>

namespace gazebo {
class ClassroomPreview : public GUIPlugin {
 public:
  void Load(sdf::ElementPtr) override {
    auto layout = new QVBoxLayout(this);
    layout->addWidget(new QLabel("Robot camera"));
    image = new QLabel("Waiting for robot camera…");
    layout->addWidget(image);
    setStyleSheet("QLabel { background: #192129; color: white; padding: 3px; }");
    setFixedSize(220, 192);
    move(10, 10);

    // VS Code owns gzclient and sends one byte per Show / Hide action.
    auto input = new QSocketNotifier(STDIN_FILENO, QSocketNotifier::Read, this);
    connect(input, &QSocketNotifier::activated, this, [this, input]() {
      char bytes[64];
      auto count = read(STDIN_FILENO, bytes, sizeof(bytes));
      if (count <= 0) { input->setEnabled(false); return; }
      for (ssize_t i = 0; i < count; ++i)
        if (bytes[i] == '1' || bytes[i] == '0') enabled = bytes[i] == '1';
    });
    auto timer = new QTimer(this);
    connect(timer, &QTimer::timeout, this, [this]() {
      setVisible(enabled);
      if (!enabled) return;
      std::lock_guard<std::mutex> guard(imageMutex);
      if (!frame.isNull()) {
        image->setPixmap(QPixmap::fromImage(frame).scaled(200, 150, Qt::KeepAspectRatio));
        frame = QImage();
      }
    });
    timer->start(100);
    render = event::Events::ConnectPreRender([this]() { updateScene(); });
  }

 private:
  void receiveImage(ConstImageStampedPtr &msg) {
    if (!enabled) return;
    const auto &im = msg->image();
    if (!im.width() || !im.height() || im.step() != im.width() * 3 ||
        im.data().size() != static_cast<size_t>(im.step()) * im.height()) return;
    QImage rgb(reinterpret_cast<const uchar *>(im.data().data()), im.width(),
               im.height(), im.step(), QImage::Format_RGB888);
    std::lock_guard<std::mutex> guard(imageMutex);
    frame = rgb.copy();
  }

  void addCamera(const msgs::Sensor &sensor, rendering::VisualPtr parent,
                 const std::string &topic) {
    auto cone = std::make_shared<rendering::Visual>("classroom_camera_fov", parent);
    cone->Load();
    cone->SetPose(msgs::ConvertIgn(sensor.pose()));
    auto lines = cone->CreateDynamicLine(rendering::RENDERING_LINE_LIST);
    const auto &cam = sensor.camera();
    const double depth = 0.35;  // Draw the near field, keeping the chassis visible.
    const double w = depth * std::tan(cam.horizontal_fov() / 2);
    const double h = w * cam.image_size().y() / cam.image_size().x();
    using Point = ignition::math::Vector3d;
    const std::array<Point, 4> corners{{{depth,w,h},{depth,-w,h},{depth,-w,-h},{depth,w,-h}}};
    for (size_t i = 0; i < corners.size(); ++i) {
      lines->AddPoint(Point::Zero);
      lines->AddPoint(corners[i]);
      lines->AddPoint(corners[i]);
      lines->AddPoint(corners[(i + 1) % corners.size()]);
    }
    GZ_OGRE_SET_MATERIAL_BY_NAME(lines, "Gazebo/GreenGlow");
    lines->Update();
    cone->SetVisibilityFlags(GZ_VISIBILITY_GUI);
    overlays.push_back(cone);
    cameraSub = node->Subscribe(topic + "/image", &ClassroomPreview::receiveImage, this);
  }

  void receiveLidar(ConstLaserScanStampedPtr &msg) {
    if (!enabled) return;
    std::lock_guard<std::mutex> guard(scanMutex);
    scan = msg;
  }

  void drawLidar() {
    boost::shared_ptr<const msgs::LaserScanStamped> sample;
    {
      std::lock_guard<std::mutex> guard(scanMutex);
      sample.swap(scan);
    }
    if (!sample || !lidarLines) return;
    const auto &s = sample->scan();
    lidarLines->Clear();
    // Sparse returns leave the short-range probes and chassis visible.
    for (int i = 0; i < s.ranges_size(); i += std::max(1, s.ranges_size() / 72)) {
      double r = s.ranges(i);
      if (!std::isfinite(r) || r < s.range_min() || r >= s.range_max()) continue;
      double angle = s.angle_min() + i * s.angle_step();
      lidarLines->AddPoint(0, 0, 0);
      lidarLines->AddPoint(r * std::cos(angle), r * std::sin(angle), 0);
    }
    lidarLines->Update();
  }

  void updateScene() {
    const bool show = enabled;
    if (!overlays.empty()) {
      if (shown != show)
        for (const auto &visual : overlays) visual->SetVisible(show);
      if (show) drawLidar();
      shown = show;
      return;
    }
    if (!show) return;
    auto scene = rendering::get_scene();
    if (!scene || !scene->Initialized() || !scene->GetVisual("fossbot::base_footprint")) return;
    auto now = std::chrono::steady_clock::now();
    if (now < nextLookup) return;
    nextLookup = now + std::chrono::seconds(1);
    auto reply = transport::request(scene->Name(), "entity_info", "fossbot", common::Time(0, 300000000));
    msgs::Model model;
    if (!reply || reply->type() != model.GetTypeName() || !model.ParseFromString(reply->serialized_data())) return;
    node.reset(new transport::Node());
    node->Init(scene->Name());
    auto viewer = scene->GetUserCamera(0);
    if (viewer) viewer->MoveToVisual("fossbot");
    for (const auto &link : model.link()) {
      for (const auto &sensor : link.sensor()) {
        auto parent = scene->GetVisual(sensor.parent());
        if (!parent) continue;
        std::string scoped = sensor.parent() + "::" + sensor.name();
        std::string topic = "~/" + scoped;
        for (auto pos = topic.find("::"); pos != std::string::npos; pos = topic.find("::"))
          topic.replace(pos, 2, "/");
        if (sensor.name() == "lidar" && sensor.has_ray()) {
          auto plane = std::make_shared<rendering::Visual>(scoped + "_classroom_returns", parent);
          plane->Load();
          plane->SetPose(msgs::ConvertIgn(sensor.pose()));
          lidarLines = plane->CreateDynamicLine(rendering::RENDERING_LINE_LIST);
          GZ_OGRE_SET_MATERIAL_BY_NAME(lidarLines, "Gazebo/RedGlow");
          plane->SetVisibilityFlags(GZ_VISIBILITY_GUI);
          overlays.push_back(plane);
          lidarSub = node->Subscribe(topic + "/scan", &ClassroomPreview::receiveLidar, this);
        } else if (sensor.has_ray()) {
          auto fan = std::make_shared<rendering::LaserVisual>(
              scoped + "_classroom_rays", parent, topic + "/scan");
          fan->Load();
          overlays.push_back(fan);
        } else if (sensor.name() == "camera" && sensor.camera().image_size().x() > 0) {
          addCamera(sensor, parent, topic);
        }
      }
    }
    shown = true;
  }

  QLabel *image = nullptr;
  std::atomic<bool> enabled{false};
  bool shown = false;
  std::mutex imageMutex;
  QImage frame;
  std::chrono::steady_clock::time_point nextLookup;
  std::vector<rendering::VisualPtr> overlays;
  transport::NodePtr node;
  std::mutex scanMutex;
  boost::shared_ptr<const msgs::LaserScanStamped> scan;
  rendering::DynamicLines *lidarLines = nullptr;
  transport::SubscriberPtr lidarSub, cameraSub;
  event::ConnectionPtr render;
};
GZ_REGISTER_GUI_PLUGIN(ClassroomPreview)
}  // namespace gazebo
