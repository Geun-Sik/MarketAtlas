import unittest
from app.pipeline import coordinate
from app.permits import iso,coords

class TestQuality(unittest.TestCase):
    def test_coordinate(self):
        self.assertEqual(coordinate("127.1","37.5"),(127.1,37.5))
        for x,y in [("0","0"),("nan","37"),("127",""),("37","127"),("inf","37")]:
            self.assertEqual(coordinate(x,y),(None,None))
    def test_permit_dates(self):
        self.assertEqual(iso("20261222"),"2026-12-22")
        self.assertIsNone(iso("00000000"))
        with self.assertRaises(ValueError):iso("20261301")
    def test_permit_coordinates(self):
        self.assertEqual(coords("200000","450000"),(200000,450000))
        self.assertEqual(coords("a","1"),(None,None))
if __name__=="__main__":unittest.main()
