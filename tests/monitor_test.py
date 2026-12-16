import pathlib
import sys
import unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "scripts"))
from monitor import fingerprint, observation

class Monitoring(unittest.TestCase):
    def test_ignore_scripts(self):
        text = "Public official rules " * 12
        self.assertEqual(fingerprint(f"<p>{text}</p><script>1</script>".encode(), "text/html"),
                         fingerprint(f"<p>{text}</p><script>2</script>".encode(), "text/html"))
        self.assertNotEqual(fingerprint(text.encode(), "text/plain"),
                            fingerprint((text + " changed").encode(), "text/plain"))
    def test_baseline_and_errors(self):
        a = observation({}, "https://example.com/rules", "rules", "2026-12-16T00:00:00Z", "ok", "a")
        self.assertEqual(a["changedAt"], "")
        b = observation(a, a["url"], "rules", "2026-12-16T06:00:00Z", "unavailable")
        self.assertEqual(b["digest"], "a")
        self.assertEqual(b["changedAt"], "")
        c = observation(b, b["url"], "rules", "2026-12-16T12:00:00Z", "ok", "b")
        self.assertEqual(c["changedAt"], c["checkedAt"])
        d = observation(c, c["url"], "rules", "2026-12-16T18:00:00Z", "ok", "b")
        self.assertEqual(d["changedAt"], c["changedAt"])
        e = observation(d, "https://example.com/new", "rules", "2026-12-17T00:00:00Z", "ok", "c")
        self.assertEqual(e["changedAt"], "")

    def test_public_only(self):
        from monitor import safe_url
        from unittest.mock import patch
        for ip in ("127.0.0.1","::1","10.0.0.1","169.254.169.254","224.0.0.1"):
            with patch("monitor.socket.getaddrinfo",return_value=[(0,0,0,"",(ip,443))]):
                with self.assertRaises(ValueError):
                    safe_url("https://example.org/")
        for url in ("http://example.org/","https://user@example.org/","https://example.org:8080/"):
            with self.assertRaises(ValueError):
                safe_url(url)

if __name__ == "__main__":
    unittest.main()
