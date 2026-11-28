# QEMU in a container, for hosts where installing it needs a password nobody has handy.
# vm/up builds and uses this automatically when qemu-system-x86_64 is not on the host.
# It needs /dev/kvm and the host's X display (XWayland is fine); vm/up passes both in.
FROM ubuntu:24.04
RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
      qemu-system-x86 qemu-system-gui qemu-utils ovmf seabios ipxe-qemu \
      xorriso openssh-client curl ca-certificates \
      libpulse0 fonts-dejavu-core \
 && rm -rf /var/lib/apt/lists/*
