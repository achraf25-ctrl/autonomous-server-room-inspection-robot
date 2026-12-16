# Server room inspection robot

[Gazebo and RViz recording](docs/experiments/mission.mp4) / [Navigation and synthetic vision measurements](docs/experiments/README.md)

This ROS 2 workspace connects waypoint planning, camera-based inspection and a Flask dashboard. The planner, OpenCV fallback and HTTP reporting path run independently of ROS. The simulated TurtleBot3 reached 7 of 12 tour goals.

![Local dashboard showing three synthetic alerts](docs/demo/dashboard.gif)

[32-second dashboard recording](docs/demo/dashboard.webm) | [Mobile view](docs/demo/mobile.png) | [Final state](docs/demo/dashboard-3.png)

These are synthetic HTTP alerts. The score starts at 100 and deducts 5 per warning rack and 15 per critical rack. It measures the application's current alert state.

## Run without ROS

Use Python 3.11 in a virtual environment. The following checks ran on Windows.

```sh
python -m pip install -r requirements-offline.txt
python -m unittest test_offline test_dashboard
python benchmark.py
```

**Standalone dashboard.** Set `DASHBOARD_OFFLINE=1` in the environment and run `python src/inspection_bot_dashboard/app.py`. Open http://127.0.0.1:5000. In a second terminal, `python src/inspection_bot_dashboard/demo_simulate_inspection.py` submits synthetic alerts. The server keeps state in memory. Keep this unauthenticated demo on a trusted local network.

**Browser capture.** [capture_dashboard.py](capture_dashboard.py) starts an isolated HTTP server and checks the rendered score, rack count and PDF response. Install Playwright and point `CHROMIUM` to a Chromium executable. Run `python capture_dashboard.py`. The script blocks external requests to exercise the polling fallback. It records four states, a GIF and a video.

**MQTT delivery.** Install `amqtt==0.12.2` and `paho-mqtt>=2,<3` alongside the offline requirements. Run `python check_mqtt.py` with local port 18887 free. The script starts a loopback broker and sends ten synthetic QoS 1 alerts to the dashboard subscriber. It measures from publication through acknowledgement and observation in the Flask test client, including polling. One Windows run (Python 3.11.9, Intel family 6 model 154) received all ten alerts with a median of 6.87 ms and a range of 4.15 to 9.67 ms. Browser refresh and ROS camera processing are outside this measurement. The Docker Compose ports default to loopback because the demo allows anonymous access.

**Vision.** Run `python -m unittest test_offline.Offline.test_synthetic_led` to check a white frame and a synthetic red patch. [OpenCV](src/inspection_bot_vision/inspection_bot_vision/detectors.py) uses color and contour rules for red LEDs and open doors. The optional YOLO mapping expects red LED, open door, disconnected cable and smoke in that order. No trained checkpoint or labeled evaluation set ships here. The synthetic check gives no estimate of detection accuracy.

## Waypoint order

![Open route comparison on configured points](routes.png)

The [benchmark](benchmark.py) takes the first 4, 8 and 12 [configured waypoints](src/inspection_bot_nav/config/inspection_points.yaml), starts at the YAML pose and stops at the final waypoint. For each size, ten trials use seeds 0 through 9. Only the random permutation varies with seed. Timing covers order construction with a monotonic clock and excludes scoring and plotting.

| Points | File order | Random mean | Nearest | Nearest + 2-opt |
|---:|---:|---:|---:|---:|
| 4 | 12.35 m | 15.75 m | 13.69 m | 12.35 m |
| 8 | 24.85 m | 30.41 m | 18.26 m | 18.26 m |
| 12 | 37.35 m | 50.24 m | 28.57 m | 25.87 m |

For 12 points, nearest neighbor with 2-opt took 887 microseconds on average (sample SD 71 microseconds). [Raw trials](routes.csv) include relative changes and machine-dependent runtimes. These straight segments ignore walls, turning and the navigation costmap. The 30.7% reduction is geometric only.

## Simulation boundary

```mermaid
flowchart LR
  Y[Waypoint YAML] --> P[Nearest then 2-opt] --> C[Commander]
  C -->|goToPose| N[Nav2]
  C -->|Current rack during dwell| V[Vision node]
  I[Camera images] --> V
  V -->|AnomalyEvent when available| C
  V -->|MQTT inspection/alerts| D[Flask]
  H[HTTP demo] --> D
  D --> R[PDF report]
```

[Bringup](src/inspection_bot_bringup/launch/bringup.launch.py) passes a server room world argument to the TurtleBot3 launcher and includes SLAM Toolbox and Nav2. Check that the installed launcher honors that argument. The bringup uses online SLAM. Set the commander parameter `localizer` to `slam_toolbox` for that configuration. Its default `amcl` requires a separately launched AMCL node. Confirm that the robot publishes `/camera/image_raw` before enabling vision. The commander and vision executables, MQTT broker and dashboard are separate processes. The commander calls Nav2 through BasicNavigator and requests a report after the tour.

The HTTP test confirmed that a later warning cannot downgrade a critical rack and that the report endpoint returns a PDF. See the separate Gazebo trials for navigation and contact measurements. Hardware remains untested.
