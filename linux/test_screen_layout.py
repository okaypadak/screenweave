import unittest
from screen_layout import Display, neighbor, transition


class LayoutTests(unittest.TestCase):
    def test_existing_three_screen_layout(self):
        left = Display("windows", "left", 0, 0, 2560, 1080)
        right = Display("windows", "right", 2560, 0, 1920, 1080)
        laptop = Display("linux", "laptop", 2560, 1080, 1920, 1080)
        displays = [left, right, laptop]
        self.assertIs(neighbor(displays, right, "bottom", 3000), laptop)
        self.assertIs(neighbor(displays, laptop, "top", 3000), right)
        self.assertIsNone(neighbor(displays, left, "bottom", 1000))
        self.assertIsNone(neighbor(displays, right, "bottom", 4480))

    def test_overlap_is_rejected(self):
        source = Display("a", "screen", 0, 0, 100, 100)
        a = Display("b", "one", 100, 0, 100, 100)
        b = Display("c", "two", 100, 0, 100, 100)
        with self.assertRaises(ValueError):
            neighbor([source, a, b], source, "right", 10)

    def test_transition_entry_coordinates(self):
        center = Display("a", "center", 0, 0, 100, 100)
        left = Display("b", "left", -80, 20, 80, 50)
        right = Display("c", "right", 100, -10, 40, 80)
        top = Display("d", "top", 10, -50, 40, 50)
        bottom = Display("e", "bottom", 25, 100, 60, 60)
        screens = [center, left, right, top, bottom]
        self.assertEqual(transition(screens, center, "left", 20), (left, -1, 20))
        self.assertEqual(transition(screens, center, "right", 69), (right, 100, 69))
        self.assertEqual(transition(screens, center, "top", 10), (top, 10, -1))
        self.assertEqual(transition(screens, center, "bottom", 84), (bottom, 84, 100))
        self.assertIsNone(transition(screens, center, "left", 70))
        self.assertIsNone(transition(screens, center, "bottom", 85))


if __name__ == "__main__":
    unittest.main()
