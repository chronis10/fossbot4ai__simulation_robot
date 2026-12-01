#include <algorithm>
#include <memory>
#include <OgreMaterialManager.h>
#include <OgrePass.h>
#include <OgreRectangle2D.h>
#include <OgreSceneNode.h>
#include <OgreTechnique.h>
#include <pluginlib/class_list_macros.hpp>
#include <rviz_common/render_panel.hpp>
#include <rviz_common/ros_topic_display.hpp>
#include <rviz_common/view_manager.hpp>
#include <rviz_default_plugins/displays/image/ros_image_texture.hpp>
#include <rviz_rendering/material_manager.hpp>

namespace fossbot_rviz
{
using Image = sensor_msgs::msg::Image;
using Texture = rviz_default_plugins::displays::ROSImageTexture;

class CameraInset : public rviz_common::RosTopicDisplay<Image>
{
public:
  ~CameraInset() override
  {
    rectangle_.reset();
    if (material_) {
      Ogre::MaterialManager::getSingleton().remove(material_->getHandle());
    }
  }

  void onInitialize() override
  {
    RTDClass::onInitialize();
    texture_ = std::make_unique<Texture>();
    material_ = rviz_rendering::MaterialManager::createMaterialWithNoLighting(
      "FossbotInset/" + texture_->getName());
    material_->setDepthWriteEnabled(false);
    material_->setDepthCheckEnabled(false);
    material_->setCullingMode(Ogre::CULL_NONE);
    auto * pass = material_->getTechnique(0)->getPass(0);
    pass->createTextureUnitState(texture_->getName())->setTextureFiltering(Ogre::TFO_BILINEAR);

    rectangle_ = std::make_unique<Ogre::Rectangle2D>(true);
    rectangle_->setMaterial(material_);
    rectangle_->setRenderQueueGroup(Ogre::RENDER_QUEUE_OVERLAY - 1);
    rectangle_->setBoundingBox(Ogre::AxisAlignedBox::BOX_INFINITE);
    rectangle_->setQueryFlags(0);
    rectangle_->setVisible(false);
    scene_node_->attachObject(rectangle_.get());
  }

  void reset() override
  {
    RTDClass::reset();
    if (texture_) {
      texture_->clear();
      rectangle_->setVisible(false);
    }
  }

  void update(float, float) override
  {
    try {
      if (texture_->update()) {
        rectangle_->setVisible(true);
        deleteStatus("Image");
      }
    } catch (const rviz_default_plugins::displays::UnsupportedImageEncoding & error) {
      rectangle_->setVisible(false);
      setStatus(rviz_common::properties::StatusProperty::Error, "Image", error.what());
    }
    const auto * panel = context_->getViewManager()->getRenderPanel();
    if (!panel || !rectangle_->isVisible() || !texture_->getWidth() ||
      panel->width() < 32 || panel->height() < 32) {
      return;
    }
    const float width = panel->width(), height = panel->height();
    const float aspect = float(texture_->getHeight()) / texture_->getWidth();
    if (aspect <= 0) {
      return;
    }
    const float inset = std::min({240.f, width * 0.30f, height * 0.30f / aspect});
    // Rectangle2D uses clip coordinates. Keep a 10-pixel margin as the map is resized.
    const float right = 1.f - 20.f / width, top = 1.f - 20.f / height;
    rectangle_->setCorners(right - 2 * inset / width, top, right,
      top - 2 * inset * aspect / height, false);
  }

protected:
  void processMessage(Image::ConstSharedPtr image) override {texture_->addMessage(image);}

private:
  std::unique_ptr<Texture> texture_;
  Ogre::MaterialPtr material_;
  std::unique_ptr<Ogre::Rectangle2D> rectangle_;
};
}  // namespace fossbot_rviz

PLUGINLIB_EXPORT_CLASS(fossbot_rviz::CameraInset, rviz_common::Display)
