# Server room experiments

[Gazebo and RViz mission video](mission.mp4) / [Camera](camera-60.jpg) / [Dashboard PDF](inspection.pdf) / [Trial data](missions.csv)

## ROS 2 Humble

The [eight jobs](https://github.com/achraf25-ctrl/autonomous-server-room-inspection-robot/actions/runs/49752920707) ran in isolated Ubuntu 22.04 containers with Gazebo Classic, a simulated TurtleBot3 Burger, SLAM Toolbox, Nav2, MQTT and the dashboard. To repeat a scenario, use the Gazebo inspection trial workflow and select its name. The workflow checks that the experiment collected data. Goal status 4 is the navigation success criterion.

| Scenario | Goals | Odometry m | Simulation s | Nav2 recoveries |
|---|---:|---:|---:|---:|
| [Static](static.json) | 1/1 | 1.755 | 12.85 | 0 |
| [Empty enclosed room](empty.json) | 1/1 | 1.774 | 13.29 | 0 |
| [LiDAR noise](noise.json) | 1/1 | 1.774 | 12.78 | 0 |
| [Blocked](blocked.json) | 0/1 | 0.086 | 21.28 | 16 |
| [Unreachable](unreachable.json) | 0/1 | 0.086 | 21.76 | 16 |
| [Dynamic](dynamic.json) | 0/1 | 0.086 | 21.22 | 16 |
| [Recovery](recovery.json) | 0/1 | 0.086 | 21.83 | 16 |
| [Tour](tour.json) | 7/12 | 18.365 | 237.83 | 74 |

Three of eight scenarios completed all requested goals. Ten of 19 goals succeeded. These totals include deliberate negative controls and only one run per condition. The base contact sensor recorded zero contact episodes. None of nine goals with recovery feedback succeeded, despite 138 reported recovery actions. The feedback cannot isolate individual recovery outcomes. Host CPU readings ranged from 20.8 to 71.8 percent and include other processes and rendering.

The recovery trial moved the barrier once but the planner still failed. Startup logs also showed a robot outside the initial global costmap. A persistent map of obstacles during online SLAM could confound removal tests. The tour failed five consecutive stops from rack_1_1 through rack_2_4. Geometric route ordering ignores map connectivity. These observations motivate a separate localization-only run with a prebuilt map.

The recording covers the single static goal through PDF generation. The left view includes the simulated laser and the right view shows the evolving occupancy map. Dwell is two simulated seconds. Alerts can be duplicated or tagged unknown outside dwell. Dark surfaces can trigger door alerts. Dashboard health is illustrative. The synthetic detector below was evaluated separately.

## Red indicator benchmark

[Training workflow](https://github.com/achraf25-ctrl/autonomous-server-room-inspection-robot/actions/runs/49564214265) / [Epochs](training.csv) / [Split hashes](manifest.csv)

Run `python led_trial.py --train` in a fresh checkout with dependencies from the Synthetic indicator benchmark workflow. YOLOv8n trained from scratch for 25 epochs on 192 procedural panels with 40 validation and 80 test panels. Seeds are disjoint and identical image hashes rejected. The generator is shared across splits. Test images contain 60 positive and 20 negative panels. The same inputs went to both detectors.

| CPU | Precision | Recall | F1 | AP50 | AP50-95 | Median ms |
|---|---:|---:|---:|---:|---:|---:|
| [OpenCV](opencv/predictions.json) | .852 | .867 | .860 | .809 | .574 | .085 |
| [YOLO](yolo/predictions.json) | 1.000 | .933 | .966 | .999 | .774 | 8.29 |

Object confusion counts at confidence and IoU 0.5 follow. Background true negatives have no finite box count. AP integrates ranked predictions over 101 recall points for the single class. Timings include inference and box extraction on the runner.

| Actual | OpenCV LED | OpenCV missed | YOLO LED | YOLO missed |
|---|---:|---:|---:|---:|
| LED | 52 | 8 | 56 | 4 |
| Background | 9 | n/a | 0 | n/a |

Green outlines show truth and blue shows accepted detections. [OpenCV localization error, seed 2002](opencv/failure.png) / [YOLO miss, seed 2018](yolo/failure.png) / [YOLO example](yolo/synthetic-2001.png)

The [public red LED candidate](https://universe.roboflow.com/scallion/red_led-xcfrc) could not be exported anonymously. No external images were used. Results measure only generated red lamps. They establish no field performance for server racks, doors or other anomalies.
