import unittest
from led_trial import scene, metrics, iou


class LampTest(unittest.TestCase):
    def test_duplicate_detection(self):
        box = [0, 0, 3, 3]
        scores = metrics([dict(truth=[box], pred=[(.9, box), (.8, box)])])
        self.assertEqual((scores["tp"], scores["fp"], scores["fn"]), (1, 1, 0))
        self.assertEqual(scores["precision"], .5)
        self.assertEqual(iou(box, [3, 0, 3, 3]), 0)

    def test_negative_and_miss(self):
        self.assertFalse(scene(2000)[1])
        truth = scene(2001)[1]
        self.assertEqual(metrics([dict(truth=truth, pred=[])])["fn"], 1)
