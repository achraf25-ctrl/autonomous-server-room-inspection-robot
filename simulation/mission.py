"""Collect actual ROS messages and Nav2 results from one Gazebo trial."""
import json
import math
from pathlib import Path
import sys
import time

from gazebo_msgs.msg import ContactsState
from gazebo_msgs.srv import SetEntityState
from nav2_msgs.action import NavigateToPose
from nav_msgs.msg import OccupancyGrid, Odometry
import psutil
import rclpy
from rclpy.action import ActionClient
from rclpy.qos import qos_profile_sensor_data
import requests
from sensor_msgs.msg import Image, LaserScan
from std_msgs.msg import String
from tf2_ros import Buffer, TransformListener

from inspection_bot_nav.tsp_planner import load_inspection_points, solve_tsp


def main(scenario):
    rclpy.init()
    node = rclpy.create_node("inspection_trial")
    out = Path("evidence")
    buf = Buffer()
    listener = TransformListener(buf, node)
    nav = ActionClient(node, NavigateToPose, "navigate_to_pose")
    publish = node.create_publisher(String, "/current_inspection_target", 5)
    move = node.create_client(SetEntityState, "/gazebo/set_entity_state")
    seen = dict(scan=0, camera=0, map=0, odom=0, contacts=0)
    points = []
    stats = dict(scenario=scenario, messages=seen, goals=[], contacts=0,
                 recoveries=0, trajectory_m=0., barrier_moves=0)
    contact = False

    def receive(key, msg):
        nonlocal contact
        seen[key] += 1
        if key == "odom":
            pos = msg.pose.pose.position
            points.append([msg.header.stamp.sec + msg.header.stamp.nanosec / 1e9, pos.x, pos.y])
        if key == "contacts":
            if msg.states and not contact:
                stats["contacts"] += 1
            contact = bool(msg.states)
        if key == "camera" and seen[key] in (3, 60, 120):
            import cv2
            from cv_bridge import CvBridge
            cv2.imwrite(str(out/f"camera-{seen[key]}.jpg"), CvBridge().imgmsg_to_cv2(msg, "bgr8"))

    for key, cls, topic in [("scan", LaserScan, "/scan"), ("camera", Image, "/camera/image_raw"),
                            ("odom", Odometry, "/odom"), ("map", OccupancyGrid, "/map"),
                            ("contacts", ContactsState, "/contacts")]:
        node.create_subscription(cls, topic, lambda msg, k=key: receive(k, msg), qos_profile_sensor_data)

    def spin():
        rclpy.spin_once(node, timeout_sec=.05)

    def wait(predicate, seconds):
        start = time.monotonic()
        while not predicate():
            if time.monotonic()-start > seconds:
                raise TimeoutError(str(seen))
            spin()

    def ready():
        if not nav.server_is_ready() or not all(seen[k] for k in ("camera", "scan", "map", "odom")):
            return False
        return all(buf.can_transform("map", frame, rclpy.time.Time()) for frame in
                   ("odom", "base_footprint", "base_link", "base_scan", "camera_optical"))

    def shift(y):
        req = SetEntityState.Request()
        req.state.name = "barrier"
        req.state.pose.position.y = float(y)
        req.state.pose.position.z = .4
        req.state.pose.orientation.w = 1.
        future = move.call_async(req)
        wait(future.done, 4)
        if not future.result().success:
            raise RuntimeError("barrier movement rejected")
        stats["barrier_moves"] += 1

    def feedback(msg):
        nonlocal count
        count = max(count, int(msg.feedback.number_of_recoveries))

    try:
        wait(ready, 100)
        start, racks = load_inspection_points(str(out/"points.yaml"))
        origin = buf.lookup_transform("map", "base_footprint", rclpy.time.Time()).transform.translation
        stats["tf_ready"] = True
        route, stats["full_geometric_m"] = solve_tsp(start, racks)
        stats["planned_order"] = [r["id"] for r in route]
        targets = route if scenario == "tour" else [next(r for r in racks if r["id"] == "rack_3_3")]
        first = len(points)-1
        wall = time.monotonic()
        psutil.cpu_percent()
        for target in targets:
            count = 0
            goal = NavigateToPose.Goal()
            goal.pose.header.frame_id = "map"
            pose = goal.pose.pose
            pose.position.x = origin.x + target["x"] - start[0]
            pose.position.y = origin.y + target["y"] - start[1]
            if scenario == "unreachable":
                pose.position.y += 12.
            pose.orientation.z = pose.orientation.w = math.sqrt(.5)
            sent = nav.send_goal_async(goal, feedback_callback=feedback)
            wait(sent.done, 15)
            handle = sent.result()
            if not handle.accepted:
                stats["goals"].append(dict(rack=target["id"], status="rejected"))
                continue
            result = handle.get_result_async()
            began = points[-1][0]
            dispatched = time.monotonic()
            while not result.done():
                spin()
                elapsed = points[-1][0]-began
                if scenario == "recovery" and not stats["barrier_moves"] and elapsed > 8:
                    shift(20)
                if scenario == "dynamic" and elapsed > (stats["barrier_moves"]+1)*.5 and elapsed < 12:
                    shift(-3.45+.6*math.sin(elapsed))
                if elapsed > 50 or time.monotonic()-dispatched > 85:
                    handle.cancel_goal_async()
                    wait(result.done, 10)
            status = int(result.result().status)
            stats["recoveries"] += count
            stats["goals"].append(dict(rack=target["id"], status=status, recoveries=count))
            if status == 4:
                publish.publish(String(data=target["id"]))
                until = points[-1][0] + 2.
                wait(lambda: points[-1][0] >= until, 15)
                publish.publish(String(data="unknown"))
            if time.monotonic()-wall > 490:
                break
        reached = sum(g["status"] == 4 for g in stats["goals"])
        stats.update(success=reached == len(targets), goal_fraction=reached/len(targets),
                     sim_s=points[-1][0]-points[first][0], wall_s=time.monotonic()-wall,
                     host_cpu_pct=psutil.cpu_percent(),
                     trajectory_m=sum(math.dist(a[1:], b[1:]) for a, b in zip(points[first:], points[first+1:])))
        if not seen["contacts"]:
            stats["contacts"] = None
        base = "http://127.0.0.1:5000"
        alerts = requests.get(base+"/api/alerts", timeout=5).json()
        stats["alerts"] = len(alerts)
        stats["tags"] = [[a["rack_id"], a["anomaly_type"]] for a in alerts]
        report = requests.post(base+"/api/generate_report", timeout=10).json()
        pdf = requests.get(base+"/reports/"+report["filename"], timeout=5).content
        if not pdf.startswith(b"%PDF"):
            raise ValueError("no report")
        (out/"inspection.pdf").write_bytes(pdf)
    finally:
        (out/"odometry.json").write_text(json.dumps(points))
        (out/"trial.json").write_text(json.dumps(stats, indent=2))
        print(json.dumps(stats))
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main(sys.argv[1])
