"""Only one studio answers on the port, and a newer one takes over from an older one."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import socket
import sys
import threading
import unittest
import urllib.error
import urllib.request
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import studio


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def run(server):
    """Serve in a thread the way the studio's start-up code does: until told to stop, then let go of the port."""
    def loop():
        try:
            server.serve_forever()
        finally:
            server.server_close()
    thread = threading.Thread(target=loop, daemon=True)
    thread.start()
    return thread


class OldStudio(BaseHTTPRequestHandler):
    """Stands in for a studio from before /quit existed: every POST is 'Not found'."""
    def log_message(self, *a):
        pass

    def do_POST(self):
        self.send_response(404)
        self.send_header("Content-Length", "0")
        self.end_headers()


class SingleInstanceTests(unittest.TestCase):
    def test_newer_studio_takes_over(self):
        with patch.object(studio, "PORT", free_port()), patch("builtins.print"):
            first = studio.open_server()
            self.assertIsNotNone(first)
            first_thread = run(first)
            second = studio.open_server()
            try:
                self.assertIsNotNone(second, "the second studio should get the port once the first closes")
                first_thread.join(timeout=10)
                self.assertFalse(first_thread.is_alive(), "the first studio should have stopped serving")
            finally:
                if second:
                    second.server_close()
                elif first_thread.is_alive():
                    first.shutdown()

    def test_quit_needs_the_header(self):
        with patch.object(studio, "PORT", free_port()), patch("builtins.print"):
            server = studio.open_server()
            thread = run(server)
            try:
                req = urllib.request.Request(f"http://127.0.0.1:{studio.PORT}/quit", data=b"", method="POST")
                with self.assertRaises(urllib.error.HTTPError) as caught:
                    urllib.request.urlopen(req, timeout=5)
                self.assertEqual(caught.exception.code, 404)
                caught.exception.close()
                thread.join(timeout=1.5)
                self.assertTrue(thread.is_alive(), "a plain POST from a web page must not close the studio")
            finally:
                server.shutdown()
                thread.join(timeout=10)

    def test_gives_up_on_a_program_that_will_not_close(self):
        with patch.object(studio, "PORT", free_port()), patch("builtins.print"):
            old = ThreadingHTTPServer(("127.0.0.1", studio.PORT), OldStudio)
            thread = run(old)
            try:
                self.assertIsNone(studio.open_server())
            finally:
                old.shutdown()
                thread.join(timeout=10)

    def test_page_warns_when_code_changed_after_start(self):
        self.assertNotIn("out of date", studio.page("t", "<p>body</p>"))
        with patch.object(studio, "LOADED_CODE", [(0, 0)]):
            self.assertIn("This studio is out of date", studio.page("t", "<p>body</p>"))


if __name__ == "__main__":
    unittest.main()
