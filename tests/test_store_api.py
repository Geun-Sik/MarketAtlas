import unittest
from app.store_api import clean,fetch_page
class StoreApiTests(unittest.TestCase):
    def test_clean(self):
        row=dict(bizesId="id",signguCd="41192",lon=126.77,lat=37.5,indsLclsCd="I2")
        self.assertEqual(clean(row,"41192")[0],"id")
        for other in (dict(row,signguCd="41194"),dict(row,bizesId=""),dict(row,lon=float("nan")),dict(row,indsLclsCd="")):
            with self.assertRaises(ValueError):clean(other,"41192")
    def test_redaction(self):
        class Failure:
            def get(self,*args,**kw):raise Exception("secret-value")
        with self.assertRaisesRegex(RuntimeError,"district 41192, page 1") as result:
            fetch_page(Failure(),"secret-value","41192",1)
        self.assertNotIn("secret-value",str(result.exception))
