import pathlib
import sys
import unittest
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/"scripts"))
from rss_probe import count_feed

class FeedTest(unittest.TestCase):
    def test_count(self):
        self.assertEqual(count_feed(b"<rss><channel><item/><item/></channel></rss>"),2)
        self.assertEqual(count_feed(b'<feed xmlns="http://www.w3.org/2005/Atom"><entry/></feed>'),1)
        with self.assertRaises(ValueError):
            count_feed(b"<html/>")
        with self.assertRaises(ValueError):
            count_feed(b'<!DOCTYPE rss [<!ENTITY x "x">]><rss/>')

if __name__=="__main__":
    unittest.main()
