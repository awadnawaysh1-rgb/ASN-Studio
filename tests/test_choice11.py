"""Run the animation selector outside Blender."""
import runpy
import unittest
from pathlib import Path

choose = runpy.run_path(str(Path(__file__).resolve().parents[1] / 'blender_engine/choice11.py'))['choose']


class ChoiceTests(unittest.TestCase):
    def test_space(self):
        self.assertEqual(choose((8,7,6), .38).route, 'evade')
        self.assertEqual(choose((8,7,6), .379).route, 'guard')

    def test_lead(self):
        for lead, route in [(9.01,'watch'),(9,'evade'),(5.5,'evade'),(5.49,'guard'),(2.8,'guard'),(2.79,'late'),(0,'late')]:
            with self.subTest(lead=lead):
                self.assertEqual(choose((lead+2,lead+1,lead), .7).route, route)

    def test_track(self):
        for gaps in [(3,3,2),(1,2,3),(3,2,2.1)]:
            self.assertEqual(choose(gaps, .7).route, 'watch')

    def test_invalid(self):
        for gaps,room in [((2,1),0),((3,2,1),-1),((3,2,float('nan')),1),((3,2,1),float('inf'))]:
            with self.assertRaises(ValueError):
                choose(gaps,room)


if __name__ == '__main__':
    unittest.main()
