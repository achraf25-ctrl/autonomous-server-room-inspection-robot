"""Prepare a Gazebo Classic world and instrument the installed Burger SDF."""
from pathlib import Path
import sys
import xml.etree.ElementTree as ET

import yaml

ROOT = Path(__file__).resolve().parents[1]
SCENARIOS = ("tour", "empty", "static", "dynamic", "blocked", "unreachable", "noise", "recovery")


def prepare(source, scenario, out):
    if scenario not in SCENARIOS:
        raise ValueError(scenario)
    out.mkdir(exist_ok=True, parents=True)
    world = ET.parse(ROOT / "src/inspection_bot_description/worlds/server_room.world")
    room = world.find("world")
    for model in room.findall("model"):
        name = model.get("name")
        if scenario == "empty" and not name.startswith("wall"):
            room.remove(model)
        elif scenario == "empty":
            # Four boundary walls within the Burger's laser range. An empty
            # 10 x 8 m room only returned the south wall at the start pose.
            if name not in ("wall_north", "wall_east", "wall_south"):
                room.remove(model)
                continue
            pose = model.find("pose")
            if name == "wall_north":
                pose.text = "0 -1 1.25 0 0 0"
            if name == "wall_east":
                pose.text = "2 -2.5 1.25 0 0 1.5708"
        elif name.startswith("red_led"):
            # Face the aisle and the simulated low-mounted camera.
            x, y, *_ = map(float, model.findtext("pose").split())
            model.find("pose").text = f"{x} {y-1.03} 0.22 0 0 0"
    if scenario == "empty":
        import copy
        west = copy.deepcopy(room.find("model[@name='wall_east']"))
        west.set("name", "west_boundary")
        west.find("pose").text = "-2.8 -2.5 1.25 0 0 1.5708"
        room.append(west)
    if scenario != "empty":
        room.append(ET.fromstring("""<model name="trial_led"><static>true</static>
          <pose>1 -3.03 .22 0 0 0</pose><link name="link"><visual name="red">
          <geometry><sphere><radius>0.035</radius></sphere></geometry>
          <material><ambient>1 0 0 1</ambient><emissive>1 0 0 1</emissive></material>
          </visual></link></model>"""))
    if scenario in ("blocked", "dynamic", "recovery"):
        width = 10 if scenario != "dynamic" else .45
        room.append(ET.fromstring(f"""<model name="barrier"><static>true</static>
          <pose>0 -3.45 .4 0 0 0</pose><link name="body">
          <collision name="wall"><geometry><box><size>.12 {width} .8</size></box></geometry></collision>
          <visual name="wall"><geometry><box><size>.12 {width} .8</size></box></geometry></visual>
          </link></model>"""))
        room.append(ET.fromstring('<plugin name="state" filename="libgazebo_ros_state.so"><ros><namespace>/gazebo</namespace></ros><update_rate>10</update_rate></plugin>'))
    room.append(ET.fromstring("""<gui><camera name="user_camera">
        <pose>0 -4.4 3.6 0 1.3 1.5708</pose></camera></gui>"""))
    world.write(out / "room.world")
    robot = ET.parse(source)
    link = robot.find(".//link[@name='base_link']")
    collision = link.find("collision").get("name")
    link.append(ET.fromstring(f"""<sensor name="impact" type="contact">
      <always_on>true</always_on><update_rate>20</update_rate>
      <contact><collision>{collision}</collision></contact>
      <plugin name="bumper" filename="libgazebo_ros_bumper.so">
        <ros><remapping>bumper_states:=/contacts</remapping></ros><frame_name>base_link</frame_name>
      </plugin></sensor>"""))
    link.append(ET.fromstring("""<sensor name="inspection" type="camera">
      <pose>.10 0 .18 0 0 0</pose><always_on>true</always_on><update_rate>5</update_rate>
      <camera><horizontal_fov>1.3</horizontal_fov><image><width>320</width><height>240</height>
      <format>R8G8B8</format></image><clip><near>.02</near><far>12</far></clip></camera>
      <plugin name="camera" filename="libgazebo_ros_camera.so">
      <camera_name>camera</camera_name><frame_name>camera_optical</frame_name></plugin></sensor>"""))
    if scenario == "noise":
        sigma = robot.find(".//ray/noise/stddev")
        if sigma is None:
            raise ValueError("missing ray noise model")
        sigma.text = ".06"
    robot.write(out / "burger.sdf")
    config = yaml.safe_load((ROOT / "src/inspection_bot_nav/config/inspection_points.yaml").read_text())
    # Keep the original YAML unchanged. Allow clearance for the Nav2 footprint.
    for p in config["inspection_points"]:
        p["y"] -= .25
    config["start_pose"] = dict(x=-.95, y=-3.45, yaw_deg=0)
    (out/"points.yaml").write_text(yaml.safe_dump(config))


if __name__ == "__main__":
    prepare(Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3]))
