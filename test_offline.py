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

    def test_installed_assets_exist(self):
        from pathlib import Path
        import re
        import xml.etree.ElementTree as xml

        packages = Path(__file__).parent / "src"
        for manifest in packages.glob("*/package.xml"):
            xml.parse(manifest)
        for cmake in packages.glob("*/CMakeLists.txt"):
            for group in re.findall(r"install\(DIRECTORY\s+(.*?)\s+DESTINATION", cmake.read_text(), re.S):
                for folder in group.split():
                    self.assertTrue((cmake.parent / folder).is_dir(), folder)
