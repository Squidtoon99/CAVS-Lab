FROM ros:jazzy-ros-base
RUN apt-get update && apt-get install -y --no-install-recommends \
    python3-colcon-common-extensions python3-smbus2 ros-jazzy-fastrtps \
    && rm -rf /var/lib/apt/lists/*
