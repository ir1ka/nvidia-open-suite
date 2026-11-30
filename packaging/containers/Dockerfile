ARG BASE=debian:13
FROM ${BASE}
ARG EXTRA_PACKAGES="gcc-14 g++-14"
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential ${EXTRA_PACKAGES} python3 git python3-yaml debhelper dh-sequence-dkms dkms kmod \
    initramfs-tools libelf-dev libssl-dev pahole patch ca-certificates xz-utils zstd \
    bc flex bison libncurses-dev rsync pciutils gawk \
    && rm -rf /var/lib/apt/lists/*
ENV PYTHONDONTWRITEBYTECODE=1
