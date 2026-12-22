# Mochi: one command tip when a terminal opens (bash, interactive only).
# Turn off: Mochi Commands → "Show a tip when a terminal opens".
# More tips: run mochi-commands, or type a word like "update" in the launcher.
if [ -n "${BASH_VERSION:-}" ] && [ -n "${PS1:-}" ] && [ -t 1 ] && [ -z "${MOCHI_TIP_SHOWN:-}" ] \
        && [ -r /usr/share/mochi/tips.txt ]; then
    export MOCHI_TIP_SHOWN=1
    if ! grep -qs '"terminal_tips": *false' "${XDG_CONFIG_HOME:-$HOME/.config}/mochi/shell.json"; then
        mapfile -t __mochi_tips < /usr/share/mochi/tips.txt
        if [ "${#__mochi_tips[@]}" -gt 0 ]; then
            __mochi_tip=${__mochi_tips[RANDOM % ${#__mochi_tips[@]}]}
            printf '\033[38;5;141mTip:\033[0m %s → \033[1m%s\033[0m   \033[2m(more: mochi-commands)\033[0m\n' \
                "${__mochi_tip%%|*}" "${__mochi_tip#*|}"
        fi
        unset __mochi_tips __mochi_tip
    fi
fi
