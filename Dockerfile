# syntax=docker/dockerfile:1

# Create the container for distribution that has runtime dependencies.
FROM debian:trixie-slim

COPY . /tmp/gmm

# Installing all of the heftier dependencies
RUN apt-get update && \ 
  apt-get install -y \ 
    python3-full=3.13.5-1 \ 
    g++=4:14.2.0-1 \ 
    git=1:2.47.3-0+deb13u1 \ 
    cython3=3.0.11+dfsg-2+b1 \ 
    python3-fsspec=2025.3.2-1 \ 
    python3-scipy=1.15.3-1 \ 
    python3-pandas=2.2.3+dfsg-9 \ 
    python3-yaml=6.0.2-1+b2 \ 
    python3-gdal=3.10.3+dfsg-1 \ 
    libgdal-dev=3.10.3+dfsg-1 \ 
    python3-shapely=2.1.0-1 \ 
    python3-pip=25.1.1+dfsg-1 \ 
    python3-rtree=1.4.0-1 && \ 
  rm -rf /var/lib/apt/lists/*

# Important to use the same GDAL version here
RUN python3 -m venv /opt/env && \ 
  /opt/env/bin/python3 -m pip --no-cache-dir install /tmp/gmm gdal==3.10.3

ENTRYPOINT ["/opt/env/bin/geometamaker"]
