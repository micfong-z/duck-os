# The VM's desktop as a container, for machines without KVM (Macs: Docker Desktop has none).
# vm/up builds and runs it there; on Linux with KVM it boots the QEMU guest instead. docs/VM.md.
#
# The guest itself is defined once, in vm/user-data (the QEMU guest's cloud-init file):
# apply-user-data installs its packages, users and files here, so the two stay the same.
FROM debian:trixie
ENV DEBIAN_FRONTEND=noninteractive LANG=C.UTF-8

# What stands in for the VM's hardware and display: an Xorg with a dummy screen that reads the
# kernel's input devices through udev, as the VM's Xorg does; TigerVNC's module inside it, which
# shows that screen (its own input is switched off: input goes through the kernel, see
# oos-vnc-hw); noVNC for the browser. The desktop packages are repeated from vm/user-data only so
# this big layer stays cached.
RUN apt-get update && apt-get install -y \
      xorg xserver-xorg-video-dummy xserver-xorg-input-libinput udev xauth \
      xfce4 xfce4-terminal dbus-x11 mousepad \
      tigervnc-xorg-extension novnc websockify \
      python3 python3-evdev python3-yaml sudo procps psmisc ca-certificates \
 && rm -rf /var/lib/apt/lists/*

COPY user-data apply-user-data /tmp/oos/
RUN python3 /tmp/oos/apply-user-data /tmp/oos/user-data && rm -rf /var/lib/apt/lists/* /tmp/oos

COPY xorg.conf /etc/oos/xorg.conf
COPY oos-vm-init oos-vnc-hw /usr/local/bin/
# The same viewer page the browser desktop uses (web/desktop.html), served next to noVNC.
COPY desktop.html /usr/share/novnc/oos.html
RUN mkdir -p /etc/oos/xorg.conf.d && touch /etc/oos/vnc-tokens && chmod 600 /etc/oos/vnc-tokens

# Sound (issue #68). The container has no sound card: PipeWire's default output is a null sink,
# "speakers"; oos-audio-stream sends what it plays through websockify ("<token>-audio") to
# oos-audio.js, which is added to the viewer page here (web/desktop.html itself stays as it is).
# parec and pactl come from pulseaudio-utils (vm/user-data's packages normally bring it). The real
# pulseaudio daemon must never start beside pipewire-pulse: no autospawn, and no session autostart
# entry for it (its start-pulseaudio-x11 only runs pactl, so that is belt and braces).
COPY oos-speakers.conf /etc/pipewire/pipewire.conf.d/
COPY oos-audio oos-audio-stream /usr/local/bin/
COPY oos-audio.js /usr/share/novnc/
RUN { command -v parec >/dev/null && command -v pactl >/dev/null || { apt-get update \
      && apt-get install -y --no-install-recommends pulseaudio-utils && rm -rf /var/lib/apt/lists/*; }; } \
 && mkdir -p /etc/pulse/client.conf.d \
 && printf 'autospawn = no\n' > /etc/pulse/client.conf.d/00-oos-no-autospawn.conf \
 && rm -f /etc/xdg/autostart/pulseaudio.desktop \
 && sed -i 's|</body>|<script type="module" src="oos-audio.js"></script>\n</body>|' /usr/share/novnc/oos.html \
 && grep -q 'src="oos-audio.js"' /usr/share/novnc/oos.html

EXPOSE 6080
ENTRYPOINT ["/usr/local/bin/oos-vm-init"]
