#!/usr/bin/env python3
"""Minimal Picamera2 HTTP live-stream server.

Serves an MJPEG multipart stream directly at:
- http://<pi-host>:5000/

This is intentionally dependency-light (standard library + Picamera2).
"""

from __future__ import annotations

import argparse
import io
import signal
import sys
import threading
from http import server
from socketserver import ThreadingMixIn

from picamera2 import Picamera2
from picamera2.encoders import MJPEGEncoder
from picamera2.outputs import FileOutput

class StreamingOutput(io.BufferedIOBase):
    """Buffered sink that publishes the latest JPEG frame.

    Picamera2's FileOutput requires an instance of io.BufferedIOBase.
    """

    def __init__(self) -> None:
        super().__init__()
        self._data = bytearray()
        self._condition = threading.Condition()
        self.frame: bytes | None = None

    def writable(self) -> bool:
        return True

    def readable(self) -> bool:
        return False

    def seekable(self) -> bool:
        return False

    def write(self, buf: bytes | bytearray | memoryview) -> int:
        if isinstance(buf, memoryview):
            buf = buf.tobytes()
        else:
            buf = bytes(buf)

        if not buf:
            return 0

        self._data.extend(buf)

        # Extract complete JPEGs by SOI/EOI markers.
        soi = b"\xff\xd8"
        eoi = b"\xff\xd9"

        while True:
            start = self._data.find(soi)
            if start < 0:
                if len(self._data) > 1:
                    del self._data[:-1]
                break

            end = self._data.find(eoi, start + 2)
            if end < 0:
                if start > 0:
                    del self._data[:start]
                break

            frame = bytes(self._data[start : end + 2])
            del self._data[: end + 2]
            with self._condition:
                self.frame = frame
                self._condition.notify_all()

        return len(buf)

    def flush(self) -> None:
        return

    def get_frame(self) -> bytes:
        with self._condition:
            while self.frame is None:
                self._condition.wait()
            return self.frame


class ThreadingHTTPServer(ThreadingMixIn, server.HTTPServer):
    daemon_threads = True

    def handle_error(self, request: object, client_address: object) -> None:  # noqa: ARG002
        # Browsers can reset connections during probing; don't spam stacktraces.
        return


class StreamingHandler(server.BaseHTTPRequestHandler):
    def do_GET(self) -> None:  # noqa: N802 (BaseHTTPRequestHandler naming)
        if self.path != "/":
            self.send_error(404)
            return

        self.send_response(200)
        self.send_header("Age", "0")
        self.send_header("Cache-Control", "no-cache, private")
        self.send_header("Pragma", "no-cache")
        self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=FRAME")
        self.end_headers()
        try:
            while True:
                frame = self.server.streaming_output.get_frame()  # type: ignore[attr-defined]
                self.wfile.write(b"--FRAME\r\n")
                self.wfile.write(b"Content-Type: image/jpeg\r\n")
                self.wfile.write(f"Content-Length: {len(frame)}\r\n\r\n".encode("ascii"))
                self.wfile.write(frame)
                self.wfile.write(b"\r\n")
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError):
            return
        except Exception:
            return

    def log_message(self, fmt: str, *args: object) -> None:
        sys.stderr.write("%s - - [%s] %s\n" % (self.address_string(), self.log_date_time_string(), fmt % args))


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Serve Picamera2 live MJPEG at http://HOST:PORT/")
    p.add_argument("--host", default="0.0.0.0", help="Bind address (default: 0.0.0.0)")
    p.add_argument("--port", type=int, default=5000, help="HTTP port (default: 5000)")
    p.add_argument("--fps", type=int, default=30)
    p.add_argument("--quality", type=int, default=80, help="JPEG quality 1-100 (default: 80)")
    p.add_argument("--hflip", action="store_true", help="Enable horizontal flip")
    p.add_argument("--vflip", action="store_true", help="Enable vertical flip")
    p.add_argument("--no-hflip", dest="hflip", action="store_false", help="Disable horizontal flip")
    p.add_argument("--no-vflip", dest="vflip", action="store_false", help="Disable vertical flip")
    p.set_defaults(hflip=True, vflip=True)
    return p.parse_args()


def main() -> None:
    args = parse_args()

    picam2 = Picamera2()

    transform = None
    if args.hflip or args.vflip:
        try:
            from libcamera import Transform

            transform = Transform(hflip=bool(args.hflip), vflip=bool(args.vflip))
        except Exception:
            transform = None

    # Fixed 1280x720 as requested.
    config_kwargs = {"main": {"size": (1280, 720)}}
    if transform is not None:
        config_kwargs["transform"] = transform

    video_config = picam2.create_video_configuration(**config_kwargs)
    picam2.configure(video_config)

    try:
        frame_duration_us = int(1_000_000 / int(args.fps))
        picam2.set_controls({"FrameDurationLimits": (frame_duration_us, frame_duration_us)})
    except Exception:
        pass

    output = StreamingOutput()

    encoder = None
    try:
        from picamera2.encoders import JpegEncoder

        try:
            encoder = JpegEncoder(q=int(args.quality))
        except TypeError:
            try:
                encoder = JpegEncoder(quality=int(args.quality))
            except TypeError:
                encoder = JpegEncoder()
    except Exception:
        encoder = None

    if encoder is None:
        try:
            encoder = MJPEGEncoder(q=int(args.quality))
        except TypeError:
            encoder = MJPEGEncoder()

    httpd = ThreadingHTTPServer((args.host, int(args.port)), StreamingHandler)
    httpd.streaming_output = output  # type: ignore[attr-defined]

    def shutdown(*_sig: object) -> None:
        try:
            httpd.shutdown()
        finally:
            try:
                picam2.stop_recording()
            except Exception:
                pass

    signal.signal(signal.SIGINT, shutdown)
    signal.signal(signal.SIGTERM, shutdown)

    picam2.start_recording(encoder, FileOutput(output))
    try:
        httpd.serve_forever()
    finally:
        shutdown()


if __name__ == "__main__":
    main()
