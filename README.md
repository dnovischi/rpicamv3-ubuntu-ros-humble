# ROS 2 Humble + Raspberry Pi Camera Module 3 (Wide)

Containerized demo of Raspberry Pi’s **libcamera/rpicam** stack (IMX708 / Camera Module 3 Wide) running inside **ROS 2 Humble** and serving a minimal **MJPEG HTTP stream**.

- Default stream URL: `http://<pi-host>:5000/`
- Entrypoint: `picam2_webstreamer.py` (Picamera2 + Python standard library)

Base image: `ros:humble-ros-base-jammy`.

## Requirements

**Hardware**
- Raspberry Pi with CSI camera connector (Pi 4/5)
- Raspberry Pi Camera Module 3 (Wide)

**Host software**
- Ubuntu 24.04 on Raspberry Pi with the camera stack enabled
- Docker + Docker Compose plugin (`docker compose version`)

**Device access**
The host provides the kernel drivers/firmware. The container must be granted access to V4L2/media/libcamera device nodes.

On Ubuntu 24.04, `/dev/media*` and `/dev/v4l-subdev*` numbering can vary; if the container can’t open the camera, update the device list in [compose.yaml](compose.yaml) to match your host.

## Image names

This project is typically used in one of these modes:

- **Docker Hub image** (recommended for consumption): `dnovischi/humble-base-rpicamv3-imx708:v1.0.0`
- **Local image** (built from this repo): `humble-perception-imx708:v1.0.0`

## Quick start (Docker Hub)

```bash
docker pull dnovischi/humble-base-rpicamv3-imx708:v1.0.0
```

Run (stream on port 5000):

```bash
docker run -d --name picam2stream \
  --privileged \
  --net=host \
  --ipc=host \
  -v /run/udev:/run/udev:ro \
  --device=/dev/video0 \
  --device=/dev/video1 \
  --device=/dev/media0 \
  --device=/dev/media1 \
  --device=/dev/media4 \
  --device=/dev/v4l-subdev0 \
  --device=/dev/v4l-subdev1 \
  --device=/dev/dma_heap \
  --group-add video \
  --security-opt seccomp=unconfined \
  -e PYTHONUNBUFFERED=1 \
  dnovischi/humble-base-rpicamv3-imx708:v1.0.0
```

Open `http://<pi-host>:5000/`.

## Run with Docker Compose (recommended)

[compose.yaml](compose.yaml) includes the privileges and device mappings required for libcamera/Picamera2.

```bash
docker compose up
```

Stop:

```bash
docker compose down
```

## Changing stream settings

The container `ENTRYPOINT` is the streamer script, so you pass settings as command-line arguments.

Supported arguments (see [picam2_webstreamer.py](picam2_webstreamer.py)):
- `--host` (default `0.0.0.0`)
- `--port` (default `5000`)
- `--fps` (default `30`)
- `--quality` (default `80`)
- `--hflip` / `--no-hflip` (defaults to enabled)
- `--vflip` / `--no-vflip` (defaults to enabled)

### Docker Compose

In Compose you usually override **command** (arguments passed to the entrypoint).

Option A — edit [compose.yaml](compose.yaml):

```yaml
services:
  picam2-webstreamer:
    command: ["--port", "8080", "--fps", "15", "--no-hflip", "--no-vflip"]
```

Option B — one-off override (no file changes):

```bash
docker compose run --rm picam2-webstreamer --port 8080 --fps 15 --no-hflip --no-vflip
```

### Docker run

Example (port 8080, 15 fps, no flips):

```bash
docker run --rm -it \
  --privileged --network host --ipc host \
  -v /run/udev:/run/udev:ro \
  --device=/dev/video0 \
  --device=/dev/video1 \
  --device=/dev/media0 \
  --device=/dev/media1 \
  --device=/dev/media4 \
  --device=/dev/v4l-subdev0 \
  --device=/dev/v4l-subdev1 \
  --device=/dev/dma_heap \
  --group-add video \
  --security-opt seccomp=unconfined \
  humble-perception-imx708:v1.0.0 \
  --port 8080 --fps 15 --no-hflip --no-vflip
```

## Build locally (on Raspberry Pi / arm64)

```bash
docker build -t humble-perception-imx708:v1.0.0 .
```

Run:

```bash
docker run --rm -it \
  --privileged --network host --ipc host \
  -v /run/udev:/run/udev:ro \
  --device=/dev/video0 \
  --device=/dev/video1 \
  --device=/dev/media0 \
  --device=/dev/media1 \
  --device=/dev/media4 \
  --device=/dev/v4l-subdev0 \
  --device=/dev/v4l-subdev1 \
  --device=/dev/dma_heap \
  --group-add video \
  --security-opt seccomp=unconfined \
  humble-perception-imx708:v1.0.0
```

## What’s inside

- Builds Raspberry Pi `libcamera` from source with RPi pipelines enabled
- Builds `rpicam-apps`
- Installs `picamera2` and runtime Python dependencies
- Patches Picamera2 preview imports to avoid hard failures in headless/container environments
- Serves an MJPEG stream using Picamera2

## Troubleshooting

- **Camera cannot be opened**: confirm camera works on the host first, then verify device nodes exist and match your compose/device list:
  `ls -l /dev/video* /dev/media* /dev/v4l-subdev* /dev/dma_heap`
- **Stream not reachable**: this setup uses host networking; browse `http://<pi-host>:5000/`.
- **Low performance**: lower `--fps` and/or `--quality`.

## Notes for ROS users

This is a minimal camera demo that runs inside a ROS 2 Humble image. A typical next step is wrapping Picamera2 capture into a ROS 2 node and publishing `sensor_msgs/Image` (+ `camera_info`).

---

## License

MIT — see [LICENSE](LICENSE).
