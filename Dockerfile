FROM ros:humble-ros-base-jammy

ENV DEBIAN_FRONTEND=noninteractive
ENV PYTHONPATH=/usr/local/lib/python3/dist-packages

RUN apt-get update && apt-get install -y --no-install-recommends \
  git \
  g++ \
  cmake \
  ninja-build \
  pkg-config \
  python3 \
  python3-pip \
  python3-setuptools \
  python3-wheel \
  python3-yaml \
  python3-jinja2 \
  python3-ply \
  libboost-dev \
  libboost-program-options-dev \
  libgnutls28-dev \
  libssl-dev \
  pybind11-dev \
  libjpeg-dev \
  libtiff-dev \
  libpng-dev \
  libdrm-dev \
  libepoxy-dev \
  libexif-dev \
  libglib2.0-dev \
  libgstreamer-plugins-base1.0-dev \
  v4l-utils \
  && pip3 install --no-cache-dir "meson>=1.0.1" \
  && meson --version \
  && rm -rf /var/lib/apt/lists/*

WORKDIR /repos
RUN git clone --depth=1 https://github.com/raspberrypi/libcamera.git
RUN git clone --depth=1 https://github.com/raspberrypi/rpicam-apps.git

WORKDIR /repos/libcamera
RUN meson setup build \
  --buildtype=release \
  --prefix=/usr/local \
  -Dpipelines=rpi/vc4,rpi/pisp \
  -Dipas=rpi/vc4,rpi/pisp \
  -Dv4l2=true \
  -Dgstreamer=enabled \
  -Dtest=false \
  -Dlc-compliance=disabled \
  -Dcam=disabled \
  -Dqcam=disabled \
  -Ddocumentation=disabled \
  -Dpycamera=enabled \
    && ninja -C build \
    && ninja -C build install

WORKDIR /repos/rpicam-apps
RUN meson setup build \
      --prefix=/usr/local \
      -Denable_libav=disabled \
      -Denable_drm=enabled \
      -Denable_egl=disabled \
      -Denable_qt=disabled \
      -Denable_opencv=disabled \
      -Denable_tflite=disabled \
      -Denable_hailo=disabled \
    && meson compile -C build \
    && meson install -C build
RUN ldconfig

RUN apt-get update && apt-get install -y --no-install-recommends \
  python3-numpy \
  python3-prctl \
  python3-pil \
  python3-av \
  && rm -rf /var/lib/apt/lists/*

RUN pip3 install --no-cache-dir --no-deps git+https://github.com/raspberrypi/picamera2.git
RUN pip3 install --no-cache-dir \
  videodev2 \
  simplejpeg \
  piexif \
  jsonschema \
  tqdm \
  libarchive-c \
  pidng

RUN python3 - <<'PY'
from __future__ import annotations

import re
import sysconfig
from pathlib import Path

purelib = Path(sysconfig.get_paths()["purelib"])

previews_init = purelib / "picamera2" / "previews" / "__init__.py"
if previews_init.exists():
  previews_init.write_text(
    """from .null_preview import NullPreview

try:
  from .drm_preview import DrmPreview
except Exception:
  DrmPreview = NullPreview

try:
  from .qt_previews import QtGlPreview, QtPreview
except Exception:
  QtGlPreview = NullPreview
  QtPreview = NullPreview
""",
    encoding="utf-8",
  )
  print("Patched", previews_init)
else:
  print("Skip patch; not found:", previews_init)

picamera2_py = purelib / "picamera2" / "picamera2.py"
if picamera2_py.exists():
  text = picamera2_py.read_text(encoding="utf-8")
  replacement = """from picamera2.previews.null_preview import NullPreview

try:
  from picamera2.previews.drm_preview import DrmPreview
except Exception:
  DrmPreview = NullPreview

try:
  from picamera2.previews.qt_previews import QtGlPreview, QtPreview
except Exception:
  QtGlPreview = NullPreview
  QtPreview = NullPreview
"""

  patterns = [
    "from picamera2.previews import DrmPreview, NullPreview, QtGlPreview, QtPreview\n",
    r"^from picamera2\.previews import .*\bNullPreview\b.*$",
  ]
  updated = False
  for pat in patterns:
    if pat.startswith("from "):
      if pat in text:
        text = text.replace(pat, replacement)
        updated = True
        break
    else:
      new_text, n = re.subn(pat, replacement.rstrip("\n"), text, count=1, flags=re.M)
      if n:
        text = new_text
        updated = True
        break

  if updated:
    picamera2_py.write_text(text, encoding="utf-8")
    print("Patched", picamera2_py)
  else:
    print("Skip patch; expected import not found in:", picamera2_py)
else:
  print("Skip patch; not found:", picamera2_py)
PY
WORKDIR /app
COPY picam2_webstreamer.py /app/picam2_webstreamer.py
RUN chmod +x /app/picam2_webstreamer.py

EXPOSE 5000
ENTRYPOINT ["/app/picam2_webstreamer.py"]
CMD ["--host", "0.0.0.0", "--port", "5000"]


