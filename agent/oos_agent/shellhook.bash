# Out of Sync: the shell trolls' hook. Owner: Effects 1 (Kkabir). Effects: effects/shell.py.
#
# Sourced by every interactive bash on the desktop (one line in /etc/bash.bashrc), and inert
# until the agent switches a troll on. A troll is on while its flag file exists AND names a
# process that is still alive (the agent): a dead agent's trolls stop at the next prompt, and
# stop() removing the flag is an exact undo. Nothing here runs a command the user did not type.
#
#   cd drift   cd lands where asked, or in that place's parent, or in one of its children.
#   duck       half of all command lines print a duck instead of running.
#
# Plain bash only: no subshells or external commands on the prompt path, so it costs nothing.

case $- in *i*) ;; *) return 0 2>/dev/null ;; esac          # interactive shells only
[[ -n ${__oos_hooked-} ]] && return 0
__oos_hooked=1
__oos_flags=${OOS_SHELL_FLAGS:-/tmp/oos-shell}             # tests point it elsewhere

# True while the troll's flag exists and the process it names is alive.
__oos_on() {
    local pid
    [[ -r $__oos_flags/$1 ]] || return 1
    read -r pid < "$__oos_flags/$1" 2>/dev/null || return 1
    [[ $pid =~ ^[0-9]+$ && -d /proc/$pid ]]
}

# -- cd drift -------------------------------------------------------------------------------
cd() {
    __oos_on cd || { builtin cd "$@"; return; }
    local from=$PWD
    builtin cd "$@" || return                               # a cd that fails, fails as usual
    case $((RANDOM % 3)) in
        0) ;;                                               # where you asked
        1) builtin cd .. 2>/dev/null ;;                     # its parent
        2) local kids=() d                                  # one of its children
           for d in ./*/; do [[ -d $d && -x $d ]] && kids+=("$d"); done
           if ((${#kids[@]})); then builtin cd "${kids[RANDOM % ${#kids[@]}]}" 2>/dev/null
           else builtin cd .. 2>/dev/null; fi ;;
    esac
    OLDPWD=$from                                            # cd - still goes back where you were
    return 0
}

# -- duck -----------------------------------------------------------------------------------
__oos_duck_art() {
    printf '%s\n' \
        '      __' \
        '  ___( o)>   quack.' \
        '  \ <_. )' \
        '   `---'"'"'   (your command was eaten by a duck)'
}

__oos_line=0        # 1 from the prompt until the first command of the typed line is seen
__oos_skip=0        # 1 while the rest of that line is being eaten
__oos_trapped=0     # 1 while our DEBUG trap and extdebug are set

# With extdebug, a DEBUG trap that returns non-zero skips the command about to run.
__oos_debug() {
    case $BASH_COMMAND in __oos_*) return 0 ;; esac         # our own prompt hooks always run
    ((${#FUNCNAME[@]} > 1)) && return 0                     # inside a function (Tab completion too)
    [[ -n ${COMP_LINE-} ]] && return 0
    if ((__oos_line)); then                                 # the first command of a typed line
        __oos_line=0
        __oos_skip=$((RANDOM % 2))
        ((__oos_skip)) && __oos_duck_art
    fi
    ((__oos_skip)) && return 1
    return 0
}

__oos_prompt() {                                            # first in PROMPT_COMMAND
    __oos_skip=0
    __oos_line=0
    if __oos_on duck; then
        if ((!__oos_trapped)); then trap '__oos_debug' DEBUG; shopt -s extdebug; __oos_trapped=1; fi
    elif ((__oos_trapped)); then
        trap - DEBUG; shopt -u extdebug; __oos_trapped=0
    fi
}
__oos_ready() { __oos_line=1; }                             # last in PROMPT_COMMAND

if [[ $(declare -p PROMPT_COMMAND 2>/dev/null) == "declare -a"* ]]; then
    PROMPT_COMMAND=(__oos_prompt "${PROMPT_COMMAND[@]}" __oos_ready)
else
    PROMPT_COMMAND="__oos_prompt${PROMPT_COMMAND:+; $PROMPT_COMMAND}; __oos_ready"
fi
