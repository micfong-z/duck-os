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
  -e "s#/opt/oos#$G/opt/oos#g" -e "s#/var/log/#$G/var/log/#g" -e "s#/etc/bash.bashrc#$G/etc/bash.bashrc#g")"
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
# $S/vanish_after_restart: the guest stops answering ssh once the restart is done.
stub "$STUBS/guest/systemctl" <<'EOF'
#!/bin/sh
st="$G/state"
j() { printf 'inv-%s\t%s\n' "$(cat "$st/inv" 2>/dev/null || echo 0)" "$1" >> "$st/journal"; }
case "$*" in
  daemon-reload) ;;
  "enable oos-agent") touch "$st/enabled" ;;
  "restart oos-agent")
    [ ! -f "$S/vanish_after_restart" ] || touch "$S/qemu_down"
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
# Docker VM ($S/vm_docker_state) and the payloads tools/demo pipes in. Faults, each while its file
# exists in $S: vm_exec_fails (every docker exec into the Docker VM fails, as while it restarts),
# vm_start_fails (vm/agent's command that starts the VM's agent fails), compose_stop_fails, and
# compose_ps_all (compose ps lists the desktop even when it is stopped, as some versions might).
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
        ! on vm_exec_fails || { echo "Error response from daemon: container $ctr is restarting" >&2; exit 1; }
        if on vm_start_fails; then
          case "$*" in *"touch /etc/oos/agent.enabled"*) echo "OCI runtime exec failed" >&2; exit 1 ;; esac
        fi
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
      stop)
        ! on compose_stop_fails || { echo "Error response from daemon: compose stop failed" >&2; exit 1; }
        case " $* " in *" desktop "*) rm -f "$S/desktop_running" ;; esac; exit 0 ;;
      up)
        case " $* " in
          *" control "*) touch "$S/control_running" ;;
          *" desktop "*) touch "$S/desktop_running" ;;
          *) touch "$S/control_running" "$S/desktop_running" ;;
        esac
        exit 0 ;;
      ps) if on desktop_running || on compose_ps_all; then echo ctr-desktop; fi; exit 0 ;;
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
  start "$@"
  wait "$PID"; RC=$?
}
start() {      # as run, but in the background: $PID; then interrupt_when TEXT SIGNAL
  local envs=()
  while [ $# -gt 0 ]; do case "$1" in *=*) envs+=("$1"); shift ;; *) break ;; esac; done
  OUT="$WORK/$CASE/out" ERR="$WORK/$CASE/err"
  env -i PATH="$STUBS:/usr/bin:/bin" HOME="$WORK" OOS_STUB_T="$T" OOS_STUB_S="$S" OOS_STUB_G="$G" OOS_STUBS="$STUBS" \
    OOS_STUB_GUEST="$GUEST" DOCKER_HOST=unix:///nonexistent.sock ${envs[@]+"${envs[@]}"} \
    "$T/$1" "${@:2}" >"$OUT" 2>"$ERR" </dev/null &
  PID=$!
}
# Once the script has said TEXT (up to 20 s), send it SIGNAL, as an operator's Ctrl-C or kill would;
# then $RC. (A job started with & from a script ignores SIGINT, so tests send TERM: the same trap.)
interrupt_when() {
  local i=0
  while [ "$i" -lt 200 ] && ! grep -q -- "$1" "$OUT" 2>/dev/null; do i=$((i + 1)); sleep 0.1; done
  kill -"$2" "$PID" 2>/dev/null
  wait "$PID"; RC=$?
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

# vm/agent puts the agent's shell hook in the guest's bash: one line in /etc/bash.bashrc that sources it
# when it is there, added once however often vm/agent runs. (The fake guest's /opt/oos is moved under it,
# in the line too, hence the [^ ]* before each path.)
bashrc() { if real; then echo /etc/bash.bashrc; else echo "$G/etc/bash.bashrc"; fi; }
hook_lines() { [ "$(grep -c 'oos_agent/shellhook\.bash' "$(bashrc)" 2>/dev/null)" = "$1" ]; }
hook_guarded() {
  grep -q '^\[ -r [^ ]*/opt/oos/agent/oos_agent/shellhook\.bash \] && \. [^ ]*/opt/oos/agent/oos_agent/shellhook\.bash$' "$(bashrc)"
}
new_case qemu-shell-hook; qemu_vm
real || echo "# the guest's own lines" > "$(bashrc)"
run OOS_VM_CONNECT_S=10 vm/agent
check "exits 0" ok
check "bash.bashrc sources the hook only if it is there" hook_guarded
run OOS_VM_CONNECT_S=10 vm/agent
check "run again: exits 0" ok
check "run again: the line is there once" hook_lines 1
real || check "the guest's own lines stay" says "$(bashrc)" "the guest's own lines"

if ! real; then
  new_case docker-shell-hook; docker_vm
  run OOS_VM_CONNECT_S=10 vm/agent
  check "exits 0" ok
  check "bash.bashrc sources the hook only if it is there" hook_guarded
  run OOS_VM_CONNECT_S=10 vm/agent
  check "run again: the line is there once" hook_lines 1

  new_case docker-shell-hook-fails; docker_vm; mkdir -p "$G/etc/bash.bashrc"   # a directory: nothing can write it
  run OOS_VM_CONNECT_S=10 vm/agent
  check "exits 0: the hook is best effort, the VM still gets the game" ok
  check "warns about the hook" says "$ERR" "shell hook"
  check "OOS_GAME=vm is recorded" recorded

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
  check "says how to wait longer" says "$ERR" "OOS_VM_CONNECT_S="

  new_case docker-only-an-earlier-run-connected; docker_vm; mode never
  printf '%s\n' "oos.agent starting" "oos.agent connected to ws://host.docker.internal:8080/agent" > "$G/var/log/oos-agent.log"
  run OOS_VM_CONNECT_S=3 vm/agent
  rolled_back
  check "the VM's agent is switched off" docker_agent_off

  new_case docker-agent-crashes; docker_vm; mode crash
  run OOS_VM_CONNECT_S=3 vm/agent
  rolled_back
  check "the VM's agent is switched off" docker_agent_off
  check "shows the agent's log" says "$ERR" "No module named 'evdev'"

  new_case docker-start-fails; docker_vm; touch "$S/vm_start_fails"
  run OOS_VM_CONNECT_S=3 vm/agent
  rolled_back
  check "says why" says "$ERR" "couldn't start the agent in the Docker VM"
  check "the VM's agent is switched off" docker_agent_off

  new_case qemu-guest-vanishes-after-restart; qemu_vm; touch "$S/vanish_after_restart"
  run OOS_VM_CONNECT_S=3 vm/agent
  rolled_back
  check "says it couldn't reach the VM to switch its agent off" says "$ERR" "couldn't reach the VM"

  new_case compose-stop-fails; docker_vm; touch "$S/compose_stop_fails"
  run OOS_VM_CONNECT_S=3 vm/agent
  rolled_back
  check "says why" says "$ERR" "couldn't stop the browser desktop"
  check "the VM's agent is off" docker_agent_off

  # Run again while the VM holds the game (say, for new agent code): if compose can't stop the
  # browser desktop, nothing about the VM's agent has changed yet, so it keeps the game.
  for vm in docker qemu; do
    new_case "compose-stop-fails-while-the-$vm-vm-holds-the-game"; record_vm; rm -f "$S/desktop_running"
    if [ "$vm" = docker ]; then docker_vm; touch "$G/etc/oos/agent.enabled"; else qemu_vm; touch "$G/state/enabled"; fi
    touch "$S/compose_stop_fails"
    run OOS_VM_CONNECT_S=3 vm/agent
    check "fails (non-zero)" fails
    check "says why" says "$ERR" "couldn't stop the browser desktop"
    check "says the VM keeps the game" says "$ERR" "the VM keeps the game"
    check "OOS_GAME=vm stays" recorded
    check "the VM's agent stays on" "${vm}_agent_on"
    check "the browser desktop isn't started (two agents would compete)" desktop_down
  done

  # OOS_VM_CONNECT_S: digits are decimal (08 isn't a bad octal number); skip doesn't wait.
  new_case connect-s-08-never-connects; docker_vm; mode never
  run OOS_VM_CONNECT_S=08 vm/agent
  rolled_back
  check "the VM's agent is switched off" docker_agent_off
  check "no arithmetic error" silent "$ERR" "value too great"
  check "waits 8 s" says "$OUT" "up to 8 s"

  new_case connect-s-09-connects; docker_vm
  run OOS_VM_CONNECT_S=09 vm/agent
  check "exits 0" ok
  check "no arithmetic error" silent "$ERR" "value too great"
  check "OOS_GAME=vm is recorded" recorded

  new_case connect-s-default; docker_vm
  run vm/agent
  check "exits 0" ok
  check "waits up to 25 s by default" says "$OUT" "up to 25 s"

  new_case connect-s-skip; docker_vm; mode never
  run OOS_VM_CONNECT_S=skip vm/agent
  check "exits 0" ok
  check "says the connection is not checked" says "$OUT" "NOT checking"
  check "OOS_GAME=vm is recorded" recorded
  check "the browser desktop stays stopped" desktop_down
  check "the VM's agent is on" docker_agent_on

  # Interrupted (Ctrl-C, kill) while waiting for the VM's agent: undone, as when it never connects.
  for vm in docker qemu; do
    new_case "interrupted-while-waiting-$vm"; "${vm}_vm"; mode never
    start OOS_VM_CONNECT_S=30 vm/agent
    interrupt_when "waiting for the VM's agent" TERM
    rolled_back
    check "says it was interrupted" says "$ERR" "interrupted"
    check "the VM's agent is switched off" "${vm}_agent_off"
  done

  # 2. vm/agent: the beat tick's settings reach the guest when set here.
  new_case beat-settings-set; docker_vm
  run OOS_VM_CONNECT_S=10 OOS_BEAT_SOUND=0 OOS_BEAT_AUDIO_LEAD_MS=60 vm/agent
  check "exits 0" ok
  check "agent.env has OOS_BEAT_SOUND=0" says "$(agent_env)" '^OOS_BEAT_SOUND=0$'
  check "agent.env has OOS_BEAT_AUDIO_LEAD_MS=60" says "$(agent_env)" '^OOS_BEAT_AUDIO_LEAD_MS=60$'
  check "says what it passed on" says "$OUT" "beat tick.*OOS_BEAT_SOUND=0 OOS_BEAT_AUDIO_LEAD_MS=60"

  new_case beat-settings-unset; docker_vm
  run OOS_VM_CONNECT_S=10 vm/agent
  check "exits 0" ok
  check "agent.env has the server" says "$(agent_env)" '^OOS_SERVER=ws://host.docker.internal:8080/agent$'
  check "agent.env has no OOS_BEAT_ line" silent "$(agent_env)" 'OOS_BEAT_'
  check "says the agent's defaults apply" says "$OUT" "beat tick: the agent's defaults"

  for bad in "OOS_BEAT_AUDIO_LEAD_MS=100ms" "OOS_BEAT_AUDIO_LEAD_MS=301" "OOS_BEAT_SOUND=off" "OOS_VM_CONNECT_S=15s"; do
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

  # A compose that lists a stopped desktop in ps: the desktop is still seen as stopped.
  new_case mvp-compose-ps-lists-a-stopped-desktop-while-the-vm-holds-the-game; docker_vm; record_vm
  rm -f "$S/desktop_running"; touch "$G/etc/oos/agent.enabled" "$S/compose_ps_all"
  run tools/mvp fire input.mouse_mirror 1000
  check "fails (non-zero)" fails
  check "says the VM holds the game" says "$ERR" "the VM holds the game"
  check "never runs compose exec" no_exec

  new_case mvp-compose-ps-lists-all-desktop-running; touch "$S/compose_ps_all"
  run tools/mvp fire input.mouse_mirror 1000
  check "exits 0" ok
  check "runs it in the desktop" says "$S/compose" "^compose exec"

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

  # The Docker VM is running but docker exec into it fails (it is restarting, say): no answer.
  new_case demo-record-says-vm-docker-vm-exec-fails-no-browser-desktop; docker_vm; record_vm
  touch "$S/vm_exec_fails"; rm -f "$S/desktop_running"
  run tools/demo check
  check "fails (non-zero)" fails
  check "says no VM answers" says "$ERR" "no VM answers"
  check "doesn't say the VM answered that its agent is off" silent "$ERR" "agent is off"

  new_case demo-record-says-vm-docker-vm-exec-fails-browser-desktop-up; docker_vm; record_vm
  touch "$S/vm_exec_fails"
  run tools/demo reset
  check "fails (non-zero)" fails
  check "says no VM answers" says "$ERR" "no VM answers"
  check "doesn't reset the browser desktop" silent "$S/calls" "exec -i ctr-desktop"
  check "doesn't touch the game" silent "$S/calls" "exec -i ctr-control"

  new_case demo-record-says-vm-docker-vm-agent-off-no-browser-desktop; docker_vm; record_vm
  rm -f "$S/desktop_running"
  run tools/demo check
  check "fails (non-zero)" fails
  check "says the VM's agent is off" says "$ERR" "agent is off"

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
