# Out of Sync MVP: container desktop + agent + control server in one image.
# This is a development harness, not the demo platform (see docs/MVP.md).
FROM debian:trixie-slim

ENV DEBIAN_FRONTEND=noninteractive LANG=C.UTF-8

RUN apt-get update && apt-get install -y --no-install-recommends \
      xfce4 xfce4-terminal xfce4-notifyd mousepad galculator \
      dbus-x11 at-spi2-core adwaita-icon-theme tango-icon-theme fonts-dejavu-core xfonts-base \
      tigervnc-standalone-server tigervnc-common novnc websockify \
      picom xdotool wmctrl xinput x11-xserver-utils x11-utils x11-apps x11-xkb-utils \
      imagemagick libnotify-bin \
      python3 python3-evdev python3-xlib python3-pil python3-tk \
      python3-aiohttp python3-websockets python3-segno \
      iproute2 iputils-ping procps psmisc faketime ca-certificates curl \
    && rm -rf /var/lib/apt/lists/*

# The volunteer's web browser: Firefox ESR only, no Chromium (issue #30). Its own layer, above the
# effects block, so adding an effects package never downloads Firefox again. sensible-utils is the
# link from XFCE's Web Browser launcher to it (exo-open -> sensible-browser -> x-www-browser);
# without it the launcher asks the volunteer to choose a browser.
RUN apt-get update && apt-get install -y --no-install-recommends firefox-esr sensible-utils \
    && rm -rf /var/lib/apt/lists/*

# Packages that effects need. Effects owners: add yours here, one per line, in alphabetical
# order. It is a separate layer so the big base layer above stays cached and nobody edits it.
RUN apt-get update && apt-get install -y --no-install-recommends \
      gir1.2-gtk-3.0 \
      python3-gi \
      python3-gi-cairo \
      xclip \
    && rm -rf /var/lib/apt/lists/*

# A normal desktop user. The panel config is pre-seeded so XFCE does not open its first-run dialog.
RUN useradd -m -s /bin/bash demo \
    && mkdir -p /home/demo/.config/xfce4/xfconf/xfce-perchannel-xml /home/demo/Desktop \
    && cp /etc/xdg/xfce4/panel/default.xml /home/demo/.config/xfce4/xfconf/xfce-perchannel-xml/xfce4-panel.xml \
    && printf 'Type this sentence while the audience plays:\n\nthe quick brown fox jumps over the lazy dog\n\n' > /home/demo/notes.txt \
    && chown -R demo:demo /home/demo

COPY docker/oos-desktop docker/oos-reset /usr/local/bin/
# Firefox without first-run pages, prompts or telemetry. vm/user-data carries the same policy
# for the VM: change both together. Firefox reads /etc/firefox/policies, not /etc/firefox-esr.
COPY docker/firefox-policies.json /etc/firefox/policies/policies.json
COPY agent /opt/oos/agent
COPY server /opt/oos/server
COPY web /opt/oos/web
COPY tests /opt/oos/tests
# Our own viewer page, served by websockify alongside noVNC's modules.
RUN ln -s /opt/oos/web/desktop.html /usr/share/novnc/oos.html
# The shell trolls' hook (effects/shell.py): every interactive bash sources it; inert until the
# agent turns a troll on. vm/agent adds the same line to the VM guests.
RUN echo '[ -r /opt/oos/agent/oos_agent/shellhook.bash ] && . /opt/oos/agent/oos_agent/shellhook.bash' \
      >> /etc/bash.bashrc

ENV PYTHONPATH=/opt/oos/agent PYTHONUNBUFFERED=1 OOS_WEB_DIR=/opt/oos/web
EXPOSE 6080 8080
