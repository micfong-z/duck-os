#!/usr/bin/env bash
# Stubbed checks of the stage scripts: vm/agent's handover to the VM, tools/mvp's browser-desktop
# commands while the VM holds the game, and how tools/demo finds the desktop that holds the game.
#
#   bash tests/stage_tools_stubbed.sh [CHECKOUT]    the scripts of CHECKOUT (default: this one)
#
# Nothing real is touched. Each case runs a copy of the scripts with only fakes of docker, ssh and
# git on PATH (PATH is the fakes, /usr/bin and /bin; DOCKER_HOST points nowhere), against a fake
# stack and a fake guest, both plain files in a temporary directory. It runs anywhere with bash,
# macOS's bash 3.2 included. tools/mvp test doesn't run it: the desktop image has no vm/ or tools/.
#
# OOS_STUB_GUEST=real runs the QEMU cases against this machine's own systemd instead of a fake one,
# with a fake /usr/bin/python3 as the agent. Only in a throwaway container with systemd running.
set -uo pipefail
SRC="$(cd "${1:-$(dirname "$0")/..}" && pwd)"
GUEST="${OOS_STUB_GUEST:-sim}"
real() { [ "$GUEST" = real ]; }
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
STUBS="$WORK/stubs"
mkdir -p "$STUBS/guest" "$STUBS/real"

# ---- the fakes ------------------------------------------------------------------------------
# Each fake finds the case's files through OOS_STUB_* (plain S, G or T would clash with the scripts'
# own variables: tools/demo sets G for its colours).
stub() {
  { IFS= read -r first; printf '%s\n' "$first" 'S="$OOS_STUB_S" G="$OOS_STUB_G" T="$OOS_STUB_T" STUBS="$OOS_STUBS"'; cat; } > "$1"
  chmod +x "$1"
}

stub "$STUBS/git" <<'EOF'
#!/bin/sh
case "$*" in *"rev-parse --show-toplevel") echo "$T"; exit 0 ;; esac
echo "git stub: unscripted: $*" >&2; exit 99
EOF

# ssh to the QEMU guest: down ($S/qemu_down: ssh's own failure, 255), or the command line run in it.
stub "$STUBS/ssh" <<'EOF'
#!/bin/sh
echo "ssh $*" >> "$S/calls"
while [ $# -gt 0 ]; do
  case "$1" in
    -i|-p|-o) shift 2 ;;
    -t|-T) shift ;;
    ops@127.0.0.1) shift; break ;;
    *) echo "ssh stub: unexpected $1" >&2; exit 99 ;;
  esac
done
[ ! -f "$S/qemu_down" ] || { echo "ssh: connect to host 127.0.0.1 port 2222: Connection refused" >&2; exit 255; }
exec "$STUBS/guest-run" "$*"
EOF

# One guest command line. The fake guest is $G: its paths are moved under it, and systemctl,
# journalctl, pkill, sudo, install and tar are fakes. Real: run here as it is (sudo faked).
stub "$STUBS/guest-run" <<'EOF'
#!/bin/sh
if [ "$OOS_STUB_GUEST" = real ]; then PATH="$STUBS/real:$PATH" exec sh -c "$1"; fi
cmd="$(printf '%s' "$1" | sed -e "s#/etc/oos#$G/etc/oos#g" -e "s#/etc/systemd#$G/etc/systemd#g" \
  -e "s#/opt/oos#$G/opt/oos#g" -e "s#/var/log/#$G/var/log/#g")"
PATH="$STUBS/guest:$PATH" exec sh -c "$cmd"
EOF

stub "$STUBS/real/sudo" <<'EOF'
#!/bin/sh
exec "$@"
EOF
cp "$STUBS/real/sudo" "$STUBS/guest/sudo"

stub "$STUBS/guest/install" <<'EOF'
#!/bin/sh
while [ $# -gt 2 ]; do shift; done          # install -m MODE SRC DEST
mkdir -p "$(dirname "$2")" && cat "$1" > "$2"
EOF

stub "$STUBS/guest/tar" <<'EOF'
#!/bin/sh
cat >/dev/null
EOF

stub "$STUBS/guest/python3" <<'EOF'
#!/bin/sh
cat >/dev/null; echo "  ok    (stub) desktop.py in the QEMU guest"; echo 'RESULT {}'
EOF

# The QEMU guest's systemd: the oos-agent unit, its runs (inv-N) and its journal ("inv-N<TAB>line").
# What a restart's run logs comes from $G/state/mode: connect, never, crash or restartfail.
stub "$STUBS/guest/systemctl" <<'EOF'
#!/bin/sh
st="$G/state"
j() { printf 'inv-%s\t%s\n' "$(cat "$st/inv" 2>/dev/null || echo 0)" "$1" >> "$st/journal"; }
case "$*" in
  daemon-reload) ;;
  "enable oos-agent") touch "$st/enabled" ;;
  "restart oos-agent")
    mode="$(cat "$st/mode")"
    if [ "$mode" = restartfail ]; then
      j "oos-agent.service: Control process exited, code=exited, status=1/FAILURE"
      echo "Job for oos-agent.service failed because the control process exited with error code." >&2
      exit 1
    fi
    [ ! -f "$st/inv" ] || j "oos.agent shutting down: reverting every effect"
    echo $(( $(cat "$st/inv" 2>/dev/null || echo 0) + 1 )) > "$st/inv"
    j "oos.agent starting ($mode)"
    case "$mode" in
      connect) j "oos.agent connected to ws://10.0.2.2:8080/agent" ;;
      never) j "oos.agent control connection: Cannot connect to host 10.0.2.2:8080 ssl:default" ;;
      crash) j "ModuleNotFoundError: No module named 'evdev'" ;;
    esac ;;
  "disable --now oos-agent") rm -f "$st/enabled"; j "oos.agent shutting down: reverting every effect" ;;
  "is-enabled --quiet oos-agent") [ -f "$st/enabled" ] ;;
  "show -p InvocationID --value oos-agent") if [ -f "$st/inv" ]; then echo "inv-$(cat "$st/inv")"; else echo; fi ;;
  *) echo "systemctl stub: unscripted: $*" >&2; exit 99 ;;
esac
EOF

stub "$STUBS/guest/journalctl" <<'EOF'
#!/bin/sh
jf="$G/state/journal"; touch "$jf"
case "$*" in
  *_SYSTEMD_INVOCATION_ID=*)
    id=""; for a in "$@"; do case "$a" in _SYSTEMD_INVOCATION_ID=*) id="${a#*=}" ;; esac; done
    awk -F'\t' -v id="$id" '$1 == id { print $2 }' "$jf" ;;
  "-u oos-agent -n "*) cut -f2- "$jf" | tail -n "$4" ;;
  *) echo "journalctl stub: unscripted: $*" >&2; exit 99 ;;
esac
EOF

# The Docker VM's supervisor, seen through pkill: the agent stops, and while agent.enabled exists
# it runs again and logs per $G/state/mode.
stub "$STUBS/guest/pkill" <<'EOF'
#!/bin/sh
log="$G/var/log/oos-agent.log"; mode="$(cat "$G/state/mode")"
echo "oos.agent shutting down: reverting every effect" >> "$log"
if [ -f "$G/etc/oos/agent.enabled" ]; then
  printf '%s\n' "oos-vm: agent exited (0)" "oos.agent starting ($mode)" >> "$log"
  case "$mode" in
    connect) echo "oos.agent connected to ws://host.docker.internal:8080/agent" >> "$log" ;;
    never) echo "oos.agent control connection: Cannot connect to host host.docker.internal:8080" >> "$log" ;;
    crash) printf '%s\n' "ModuleNotFoundError: No module named 'evdev'" "oos-vm: agent exited (1)" >> "$log" ;;
  esac
fi
exit 0
EOF

# docker: the compose stack (control, desktop: running while $S/<service>_running exists), the
# Docker VM ($S/vm_docker_state) and the payloads tools/demo pipes in.
stub "$STUBS/docker" <<'EOF'
#!/bin/sh
echo "docker $*" >> "$S/calls"
on() { [ -f "$S/$1" ]; }
case "${1:-}" in
  info) exit 0 ;;
  inspect)
    fmt="$3" name="$4"
    case "$name" in
      oos-vm-docker)
        on vm_docker_state || { echo "Error: No such object: $name" >&2; exit 1; }
        st="$(cat "$S/vm_docker_state")"
        case "$fmt" in
          *State.Status*) echo "$st" ;;
          *State.Running*) if [ "$st" = running ]; then echo true; else echo false; fi ;;
          *.Name*) echo "/$name" ;;
        esac ;;
      ctr-control|ctr-desktop)
        svc="${name#ctr-}"
        case "$fmt" in
          *State.Running*) if on "${svc}_running"; then echo true; else echo false; fi ;;
          *.Name*) echo "/oos-mvp-$svc-1" ;;
          *Config.Env*) echo "OOS_PUBLIC_URL=http://192.0.2.10:8080" ;;
        esac ;;
      *) echo "Error: No such object: $name" >&2; exit 1 ;;
    esac
    exit 0 ;;
  ps)
    svc="$(printf '%s\n' "$@" | sed -n 's/^label=com.docker.compose.service=//p')"
    if on "${svc}_running"; then echo "ctr-$svc"; fi
    exit 0 ;;
  exec)
    shift
    while [ $# -gt 0 ]; do
      case "$1" in -i|-t|-it|-T) shift ;; -e|-u|-w) shift 2 ;; *) break ;; esac
    done
    ctr="$1"; shift
    case "$ctr" in
      oos-vm-docker)
        [ "$(cat "$S/vm_docker_state" 2>/dev/null)" = running ] || { echo "Error: container $ctr is not running" >&2; exit 1; }
        case "$1" in
          sh) [ "$2" = -c ] && exec "$STUBS/guest-run" "$3" ;;
          test) exec "$STUBS/guest-run" "$*" ;;
          python3) cat >/dev/null; echo "  ok    (stub) desktop.py in $ctr"; echo 'RESULT {}'; exit 0 ;;
        esac ;;
      ctr-control|ctr-desktop)
        on "${ctr#ctr-}_running" || { echo "Error: container $ctr is not running" >&2; exit 1; }
        cat >/dev/null; echo "  ok    (stub) payload in $ctr"; echo 'RESULT {}'; exit 0 ;;
    esac
    echo "docker stub: unscripted exec $ctr $*" >&2; exit 99 ;;
  compose)
    shift
    while [ $# -gt 0 ]; do case "$1" in --env-file|-f|-p) shift 2 ;; *) break ;; esac; done
    sub="$1"; shift
    echo "compose $sub $*" >> "$S/compose"
    case "$sub" in
      stop) case " $* " in *" desktop "*) rm -f "$S/desktop_running" ;; esac; exit 0 ;;
      up)
        case " $* " in
          *" control "*) touch "$S/control_running" ;;
          *" desktop "*) touch "$S/desktop_running" ;;
          *) touch "$S/control_running" "$S/desktop_running" ;;
        esac
        exit 0 ;;
      ps) if on desktop_running; then echo ctr-desktop; fi; exit 0 ;;
      exec) on desktop_running || { echo 'service "desktop" is not running' >&2; exit 1; }; exit 0 ;;
      pause|unpause|logs|down) exit 0 ;;
    esac
    echo "docker stub: unscripted compose $sub $*" >&2; exit 99 ;;
esac
echo "docker stub: unscripted: $*" >&2; exit 99
EOF

# Never the real docker or ssh.
for tool in docker ssh git; do
  [ "$(PATH="$STUBS:/usr/bin:/bin" command -v "$tool")" = "$STUBS/$tool" ] || { echo "a real $tool would run: stopping" >&2; exit 2; }
done

if real; then
  [ -f /.dockerenv ] && [ "$(id -u)" = 0 ] && command -v systemctl >/dev/null ||
    { echo "OOS_STUB_GUEST=real: only as root in a throwaway container with systemd" >&2; exit 2; }
  if [ -e /usr/bin/python3 ] && ! grep -q oos-stub-agent /usr/bin/python3; then
    echo "OOS_STUB_GUEST=real: this machine has a real python3; refusing to replace it" >&2; exit 2
  fi
  cat > /usr/bin/python3 <<'EOF'
#!/bin/sh
# oos-stub-agent: logs like the agent, per /etc/oos-stub-mode
mode="$(cat /etc/oos-stub-mode 2>/dev/null || echo connect)"
echo "oos.agent starting ($mode)" >&2
sleep 0.5
case "$mode" in
  connect) echo "oos.agent connected to ws://10.0.2.2:8080/agent" >&2 ;;
  never) echo "oos.agent control connection: Cannot connect to host 10.0.2.2:8080 ssl:default" >&2 ;;
  crash) echo "ModuleNotFoundError: No module named 'evdev'" >&2; exit 1 ;;
esac
exec sleep 100000
EOF
  chmod +x /usr/bin/python3
  mkdir -p /home/demo && echo cookie > /home/demo/.Xauthority
fi

# ---- cases ----------------------------------------------------------------------------------
pass=0 failed=0 CASE="" shown="" OUT="" ERR=""
new_case() {   # a fresh copy of the scripts, stack and guest; the stack running, no VM
  CASE="$1"; echo "--- $CASE"
  T="$WORK/$CASE/root" S="$WORK/$CASE/state" G="$WORK/$CASE/guest"
  mkdir -p "$T/vm" "$T/tools" "$T/agent/oos_agent" "$S" "$G/etc/oos" "$G/etc/systemd/system" \
    "$G/opt/oos" "$G/var/log" "$G/state"
  cp "$SRC/vm/agent" "$T/vm/agent"
  cp "$SRC/tools/mvp" "$SRC/tools/demo" "$T/tools/"
  cp -R "$SRC/tools/demo.d" "$T/tools/"
  echo 'VERSION = "stub"' > "$T/agent/oos_agent/__init__.py"
  printf 'OOS_AGENT_TOKEN=a1\nOOS_OPERATOR_TOKEN=o1\nOOS_DESKTOP_TOKEN=d1\nOOS_COOKIE_SECRET=c1\n' > "$T/.mvp.env"
  touch "$S/control_running" "$S/desktop_running" "$S/calls" "$S/compose"
  mode connect
  if real; then systemctl disable --now oos-agent >/dev/null 2>&1; rm -f /etc/oos/agent.env; fi
}
qemu_vm() { mkdir -p "$T/vm/images" && echo key > "$T/vm/images/id_ed25519"; }
docker_vm() { echo running > "$S/vm_docker_state"; }
mode() { if real; then echo "$1" > /etc/oos-stub-mode; else echo "$1" > "$G/state/mode"; fi; }
record_vm() { echo "OOS_GAME=vm" >> "$T/.mvp.env"; }
run() {        # run [K=V...] SCRIPT [ARGS...]: $RC, $OUT and $ERR (files)
  local envs=()
  while [ $# -gt 0 ]; do case "$1" in *=*) envs+=("$1"); shift ;; *) break ;; esac; done
  OUT="$WORK/$CASE/out" ERR="$WORK/$CASE/err"
  env -i PATH="$STUBS:/usr/bin:/bin" HOME="$WORK" OOS_STUB_T="$T" OOS_STUB_S="$S" OOS_STUB_G="$G" OOS_STUBS="$STUBS" \
    OOS_STUB_GUEST="$GUEST" DOCKER_HOST=unix:///nonexistent.sock ${envs[@]+"${envs[@]}"} \
    "$T/$1" "${@:2}" >"$OUT" 2>"$ERR" </dev/null
  RC=$?
}
check() {      # check LABEL COMMAND... (the first failure in a case shows what the script said)
  local label="$1"; shift
  if "$@"; then pass=$((pass + 1)); echo "  ok    $label"; return; fi
  failed=$((failed + 1)); echo "  FAIL  $label"
  if [ "$shown" != "$CASE" ]; then shown="$CASE"; show; fi
}
show() { [ -z "${OUT:-}" ] || sed 's/^/        | /' "$OUT" "$ERR"; }
says() { grep -q -- "$2" "$1"; }
silent() { ! grep -q -- "$2" "$1"; }
ok() { [ "$RC" = 0 ]; }
fails() { [ "$RC" != 0 ]; }
recorded() { grep -q '^OOS_GAME=vm$' "$T/.mvp.env"; }
unrecorded() { ! recorded; }
desktop_up() { [ -f "$S/desktop_running" ]; }
desktop_down() { ! desktop_up; }
qemu_agent_on() { if real; then systemctl is-enabled --quiet oos-agent; else [ -f "$G/state/enabled" ]; fi; }
qemu_agent_off() { ! qemu_agent_on; }
docker_agent_on() { [ -f "$G/etc/oos/agent.enabled" ]; }
docker_agent_off() { ! docker_agent_on; }
agent_env() { if real; then echo /etc/oos/agent.env; else echo "$G/etc/oos/agent.env"; fi; }
one_line() { [ "$(grep -c . "$ERR")" = 1 ]; }
no_exec() { ! grep -q '^compose exec' "$S/compose"; }
rolled_back() {   # the browser desktop has the game again, with nothing saying the VM has it
  check "fails (non-zero)" fails
  check "says FAILED" says "$ERR" "FAILED"
  check "OOS_GAME=vm is cleared" unrecorded
  check "the browser desktop is started again" desktop_up
}

# 1. vm/agent: the handover counts only once the VM's agent has connected.
new_case qemu-connects; qemu_vm
run OOS_VM_CONNECT_S=10 vm/agent
check "exits 0" ok
check "says the VM has the game" says "$OUT" "the VM has the game"
check "OOS_GAME=vm is recorded" recorded
check "the browser desktop stays stopped" desktop_down
check "the VM's agent is on" qemu_agent_on

new_case qemu-never-connects; qemu_vm; mode never
run OOS_VM_CONNECT_S=3 vm/agent
rolled_back
check "the VM's agent is switched off" qemu_agent_off
check "shows the agent's log" says "$ERR" "Cannot connect to host"

new_case qemu-agent-crashes; qemu_vm; mode crash
run OOS_VM_CONNECT_S=3 vm/agent
rolled_back
check "the VM's agent is switched off" qemu_agent_off
check "shows the agent's log" says "$ERR" "No module named 'evdev'"

new_case qemu-only-an-earlier-run-connected; qemu_vm
run OOS_VM_CONNECT_S=10 vm/agent
check "the first handover works" ok
mode never
run OOS_VM_CONNECT_S=3 vm/agent
rolled_back
check "the VM's agent is switched off" qemu_agent_off

if ! real; then
  new_case qemu-service-fails; qemu_vm; mode restartfail
  run OOS_VM_CONNECT_S=3 vm/agent
  rolled_back
  check "the VM's agent is switched off" qemu_agent_off
  check "shows the agent's log" says "$ERR" "status=1/FAILURE"

  new_case docker-connects; docker_vm
  run OOS_VM_CONNECT_S=10 vm/agent
  check "exits 0" ok
  check "OOS_GAME=vm is recorded" recorded
  check "the browser desktop stays stopped" desktop_down
  check "the VM's agent is on" docker_agent_on

  new_case docker-never-connects; docker_vm; mode never
  run OOS_VM_CONNECT_S=3 vm/agent
  rolled_back
  check "the VM's agent is switched off" docker_agent_off
  check "shows the agent's log" says "$ERR" "Cannot connect to host"

  new_case docker-only-an-earlier-run-connected; docker_vm; mode never
  printf '%s\n' "oos.agent starting" "oos.agent connected to ws://host.docker.internal:8080/agent" > "$G/var/log/oos-agent.log"
  run OOS_VM_CONNECT_S=3 vm/agent
  rolled_back
  check "the VM's agent is switched off" docker_agent_off

  # 2. vm/agent: the beat tick's settings reach the guest when set here.
  new_case beat-settings-set; docker_vm
  run OOS_VM_CONNECT_S=10 OOS_BEAT_SOUND=0 OOS_BEAT_AUDIO_LEAD_MS=60 vm/agent
  check "exits 0" ok
  check "agent.env has OOS_BEAT_SOUND=0" says "$(agent_env)" '^OOS_BEAT_SOUND=0$'
  check "agent.env has OOS_BEAT_AUDIO_LEAD_MS=60" says "$(agent_env)" '^OOS_BEAT_AUDIO_LEAD_MS=60$'

  new_case beat-settings-unset; docker_vm
  run OOS_VM_CONNECT_S=10 vm/agent
  check "exits 0" ok
  check "agent.env has the server" says "$(agent_env)" '^OOS_SERVER=ws://host.docker.internal:8080/agent$'
  check "agent.env has no OOS_BEAT_ line" silent "$(agent_env)" 'OOS_BEAT_'

  for bad in "OOS_BEAT_AUDIO_LEAD_MS=100ms" "OOS_BEAT_AUDIO_LEAD_MS=301" "OOS_BEAT_SOUND=off"; do
    new_case "beat-setting-refused-${bad%%=*}"; docker_vm
    run OOS_VM_CONNECT_S=10 "$bad" vm/agent
    check "$bad: fails" fails
    check "$bad: names the setting" says "$ERR" "${bad%%=*}"
    check "$bad: the browser desktop was never stopped" silent "$S/compose" "^compose stop"
    check "$bad: no agent.env written" test ! -e "$(agent_env)"
  done

  # 3. tools/mvp: the browser desktop's commands while the VM holds the game.
  for cmd in "test" "test e2e_beat.py" "fire input.mouse_mirror 1000" "shot" "uinput-check"; do
    new_case "mvp-$(echo "$cmd" | tr ' .' '--')-while-the-vm-holds-the-game"; docker_vm; record_vm
    rm -f "$S/desktop_running"; touch "$G/etc/oos/agent.enabled"
    # shellcheck disable=SC2086
    run tools/mvp $cmd
    check "fails (non-zero)" fails
    check "one line" one_line
    check "says the VM holds the game" says "$ERR" "the VM holds the game"
    check "points to vm/up --check (Docker VM)" says "$ERR" "vm/up --check"
    check "never runs compose exec" no_exec
    [ "$cmd" != shot ] || check "writes no picture" test ! -e "$T/mvp-desktop.png"
  done

  new_case mvp-qemu-vm-holds-the-game; qemu_vm; record_vm; rm -f "$S/desktop_running"
  run tools/mvp fire input.mouse_mirror 1000
  check "fails (non-zero)" fails
  check "says the VM holds the game" says "$ERR" "the VM holds the game"
  check "points to tools/demo check, not vm/up --check (QEMU has none)" silent "$ERR" "vm/up --check"

  new_case mvp-no-desktop-and-no-vm; rm -f "$S/desktop_running"
  run tools/mvp fire input.mouse_mirror 1000
  check "fails (non-zero)" fails
  check "one line" one_line
  check "says the browser desktop isn't running" says "$ERR" "browser desktop isn't running"

  new_case mvp-desktop-running
  run tools/mvp fire input.mouse_mirror 1000
  check "exits 0" ok
  check "runs it in the desktop" says "$S/compose" "^compose exec"

  # 4. tools/demo: which desktop holds the game. The VM's answer wins; the record only speaks
  #    when no VM answers.
  new_case demo-record-says-vm-and-no-vm-answers; qemu_vm; record_vm; touch "$S/qemu_down"
  rm -f "$S/desktop_running"
  run tools/demo check
  check "fails (non-zero)" fails
  check "says no VM answers" says "$ERR" "no VM answers"
  check "doesn't send the operator to tools/mvp up" silent "$ERR" "tools/mvp up"

  new_case demo-record-says-vm-no-vm-answers-browser-desktop-up; qemu_vm; record_vm; touch "$S/qemu_down"
  run tools/demo reset
  check "fails (non-zero)" fails
  check "says no VM answers" says "$ERR" "no VM answers"
  check "doesn't reset the browser desktop" silent "$S/calls" "exec -i ctr-desktop"
  check "doesn't touch the game" silent "$S/calls" "exec -i ctr-control"

  new_case demo-record-says-vm-docker-vm-answers; docker_vm; record_vm; touch "$G/etc/oos/agent.enabled"
  rm -f "$S/desktop_running"
  run tools/demo check
  check "exits 0" ok
  check "checks the Docker VM" says "$OUT" "the Docker VM"

  new_case demo-record-says-vm-but-its-agent-is-off; qemu_vm; record_vm
  run tools/demo check
  check "exits 0" ok
  check "the VM's answer wins: the browser desktop" says "$OUT" "the browser desktop"

  new_case demo-record-says-vm-agent-off-no-browser-desktop; qemu_vm; record_vm; rm -f "$S/desktop_running"
  run tools/demo check
  check "fails (non-zero)" fails
  check "says the VM's agent is off" says "$ERR" "agent is off"

  new_case demo-no-record-qemu-agent-on; qemu_vm; touch "$G/state/enabled"
  run tools/demo check
  check "exits 0" ok
  check "a VM handed the game before the record existed is still found" says "$OUT" "the QEMU VM"

  new_case demo-no-record-no-vm
  run tools/demo check
  check "exits 0" ok
  check "the browser desktop" says "$OUT" "the browser desktop"
fi

echo
echo "$pass passed, $failed failed ($GUEST guest, scripts from $SRC)"
[ "$failed" = 0 ]
