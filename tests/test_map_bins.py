import unittest
from app.map_bins import grid_window

class MapBinsTest(unittest.TestCase):
    def test_complete_cell_even_when_viewport_clipped(self):
        step, bounds=grid_window(126.751,37.501,126.759,37.509,10)
        self.assertEqual(step,0.015625)
        self.assertEqual(bounds,(126.75,37.5,126.765625,37.515625))
        self.assertEqual(grid_window(126.755,37.504,126.764,37.514,10),(step,bounds))
    def test_stable_grid_on_pan_and_split_on_zoom(self):
        s,b=grid_window(126.7,37.4,126.9,37.6,10)
        self.assertEqual(grid_window(126.71,37.41,126.91,37.61,10)[0],s)
        self.assertEqual(grid_window(126.7,37.4,126.9,37.6,11)[0],s/2)
        self.assertEqual(grid_window(126.7,37.4,126.9,37.6,10,"cluster")[0],s*8)
    def test_world_request_bounded(self):
        s,(w,b,e,n)=grid_window(120,30,135,42,19)
        self.assertLessEqual(round((e-w)/s)*round((n-b)/s),2500)
    def test_invalid_bounds(self):
        with self.assertRaises(ValueError):grid_window(127,37,126,38,10)
