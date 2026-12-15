import unittest
import numpy as np
from benchmark import planner
from src.inspection_bot_vision.inspection_bot_vision.detectors import detect_anomalies


class Offline(unittest.TestCase):
    def test_open_path(self):
        points = [dict(x=x, y=0) for x in [3, 1, 2]]
        self.assertEqual(planner.solve_tsp((0, 0), points), ([points[1], points[2], points[0]], 3))
        self.assertEqual(planner.solve_tsp((0, 0), []), ([], 0))
        self.assertEqual(planner.two_opt((0, 0), points, [0, 2, 1]), [1, 2, 0])

    def test_synthetic_led(self):
        image = np.full((200, 200, 3), 255, np.uint8)
        self.assertFalse(detect_anomalies(image))
        image[40:52, 80:92] = (0, 0, 255)
        self.assertIn("red_led", [d.anomaly_type for d in detect_anomalies(image)])
