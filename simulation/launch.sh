#!/usr/bin/env bash
set -eo pipefail
scenario=${1:-static}
mkdir -p evidence
source /opt/ros/humble/setup.bash
source install/setup.bash
export TURTLEBOT3_MODEL=burger LIBGL_ALWAYS_SOFTWARE=1
export GAZEBO_MODEL_DATABASE_URI=""
pkg=$(ros2 pkg prefix --share turtlebot3_gazebo)
export GAZEBO_MODEL_PATH="$pkg/models:/usr/share/gazebo-11/models:$GAZEBO_MODEL_PATH"
python3 simulation/prepare.py "$pkg/models/turtlebot3_burger/model.sdf" "$scenario" evidence
pids=()
start() {
  local title=$1
  shift
  setsid "$@" >"evidence/$title.log" 2>&1 &
  pids+=("$!")
}
cleanup() {
  for pid in "${pids[@]}"; do kill -INT -- "-$pid" 2>/dev/null || true; done
  sleep 2
  for pid in "${pids[@]}"; do kill -TERM -- "-$pid" 2>/dev/null || true; done
}
trap cleanup EXIT
start broker mosquitto -p 1883
start dashboard python3 src/inspection_bot_dashboard/app.py
start physics gzserver --verbose -s libgazebo_ros_init.so -s libgazebo_ros_factory.so "$PWD/evidence/room.world"
start state ros2 launch turtlebot3_gazebo robot_state_publisher.launch.py use_sim_time:=true
start optical ros2 run tf2_ros static_transform_publisher .1 0 .18 -1.570796 0 -1.570796 base_link camera_optical
ros2 run gazebo_ros spawn_entity.py -entity burger -file evidence/burger.sdf -x -0.95 -y -3.45 -z .01 -timeout 90
start slam ros2 launch slam_toolbox online_async_launch.py use_sim_time:=true
start navigation ros2 launch nav2_bringup navigation_launch.py use_sim_time:=true autostart:=true
start detector ros2 run inspection_bot_vision anomaly_detector --ros-args -p use_sim_time:=true
if [[ ${RECORD:-0} == 1 ]]; then
  start wm openbox
  sleep 1
  start gui gzclient
  start rviz rviz2 -d "$PWD/simulation/inspection.rviz" --ros-args -p use_sim_time:=true
  sleep 12
  wmctrl -l > evidence/windows.log
  wmctrl -r Gazebo -b remove,maximized_vert,maximized_horz || true
  wmctrl -r RViz -b remove,maximized_vert,maximized_horz || true
  wmctrl -r Gazebo -e 0,0,0,710,770 || true
  wmctrl -r 'RViz' -e 0,720,0,710,770 || true
  start capture ffmpeg -loglevel error -f x11grab -video_size 1440x810 -framerate 5 -i "$DISPLAY" -t 90 -pix_fmt yuv420p -threads 2 -preset veryfast -crf 28 evidence/mission.mp4
fi
timeout 650 python3 -u simulation/mission.py "$scenario"
if [[ "$RECORD" == 1 ]]; then
  pdftoppm -scale-to 760 -singlefile -png evidence/inspection.pdf evidence/report
  start preview feh -g 540x780+440+0 evidence/report.png
  sleep 4
fi
