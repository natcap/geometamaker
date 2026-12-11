# syntax=docker/dockerfile:1

# Build stage: compilers and headers needed to build the GDAL python bindings
# and pygeoprocessing.
FROM debian:trixie-slim AS build

RUN apt-get update && \
  apt-get install -y --no-install-recommends \
    python3-full=3.13.5-1 \
    python3-dev=3.13.5-1 \
    g++=4:14.2.0-1 \
    git=1:2.47.3-0+deb13u1 \
    libgdal-dev=3.10.3+dfsg-1 && \
  rm -rf /var/lib/apt/lists/*

# .git is needed so setuptools_scm can determine the version.
COPY . /tmp/gmm

# The GDAL python bindings must match the system libgdal version.
RUN python3 -m venv /opt/env && \
  /opt/env/bin/python3 -m pip --no-cache-dir install /tmp/gmm gdal==3.10.3

# Runtime stage: only the shared libraries needed at runtime.
FROM debian:trixie-slim

RUN apt-get update && \
  apt-get install -y --no-install-recommends \
    python3=3.13.5-1 \
    libgdal36=3.10.3+dfsg-1 \
    ca-certificates=20250419+deb13u1 && \
  rm -rf /var/lib/apt/lists/*

COPY --from=build /opt/env /opt/env
ENV PATH="/opt/env/bin:$PATH"

ENTRYPOINT ["/opt/env/bin/geometamaker"]
