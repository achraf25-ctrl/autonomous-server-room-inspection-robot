"""Static validation only. Integration requires the Gazebo workflow."""
from pathlib import Path
import tempfile
import unittest
import xml.etree.ElementTree as ET

from simulation.prepare import prepare, SCENARIOS


class Preparation(unittest.TestCase):
    def test_world_and_sensors(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            robot = root / "source.sdf"
            robot.write_text('<sdf><model><link name="base_link"><collision name="body"/>'
                             '<ray><noise><stddev>.01</stddev></noise></ray></link></model></sdf>')
            for scenario in SCENARIOS:
                prepare(robot, scenario, root)
                world = ET.parse(root/"room.world")
                self.assertEqual(world.find(".//model[@name='barrier']") is not None,
                                 scenario in ("dynamic", "blocked", "recovery"))
                self.assertEqual(world.find(".//model[@name='rack_3_3']") is None, scenario == "empty")
                sdf = ET.parse(root/"burger.sdf")
                self.assertEqual(sdf.findtext(".//contact/collision"), "body")
                self.assertEqual(sdf.findtext(".//ray/noise/stddev"), ".06" if scenario == "noise" else ".01")
