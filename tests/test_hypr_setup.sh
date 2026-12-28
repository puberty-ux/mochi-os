#!/usr/bin/env bash
# The way into the desktop, with the real Hyprland and Mochi's real setup: mochi-hyprland asks whether the two get along. A mistake here, and everybody
# lands in the safe session; no question at all, and a later Hyprland can leave everybody at a black screen.
# Hyprland refuses to run as root: a user "mochicheck" is made. Nothing is drawn, the start itself is only noted down.
set -u
cd "$(dirname "$0")/.." || exit 1
id mochicheck > /dev/null 2>&1 || useradd -m mochicheck
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
mkdir -p "$work/bin" "$work/run" "$work/home/.config/hypr" /usr/share/mochi/hypr
install -m 0644 rootfs/usr/share/mochi/hypr/*.lua /usr/share/mochi/hypr/
install -m 0755 rootfs/usr/libexec/mochi/mochi-hyprland "$work/mochi-hyprland"
install -m 0644 rootfs/etc/skel/.config/hypr/hyprland.lua "$work/skeleton.lua"
real=$(command -v Hyprland)
cat > "$work/bin/Hyprland" << EOF2
#!/bin/sh
case " \$* " in *" --verify-config "*) exec "$real" "\$@" ;; esac
echo "started \$*"
EOF2
chmod 755 "$work/bin/Hyprland"

pass=0 fail=0
setup_case() {  # name, what sed makes of mochi.lua, expected
    local got
    sed -E "$2" rootfs/usr/share/mochi/hypr/mochi.lua > "$work/mochi.lua"
    cp "$work/skeleton.lua" "$work/home/.config/hypr/hyprland.lua"
    rm -rf "$work/run/mochi"
    chmod -R a+rwX "$work"
    got=$(runuser -u mochicheck -- env HOME="$work/home" XDG_CONFIG_HOME="$work/home/.config" XDG_RUNTIME_DIR="$work/run" PATH="$work/bin:$PATH" \
        MOCHI_SETUP="$work/mochi.lua" MOCHI_SKELETON="$work/skeleton.lua" sh "$work/mochi-hyprland" --watchdog-fd 4 2>&1 | sed "s#$work/##" | cut -c1-150)
    [ ! -e "$work/run/mochi/hyprland-gave-up" ] || got="$got | gave up: $(cat "$work/run/mochi/hyprland-gave-up")"
    # shellcheck disable=SC2053                                # a pattern
    if [[ $got == $3 ]]; then
        pass=$((pass + 1)); echo "ok   $1"
    else
        fail=$((fail + 1)); echo "FAIL $1"; echo "     expected: $3"; echo "     got:      $got"
    fi
}
gone="*gave up: This version of Hyprland doesn't get along with Mochi"
setup_case "Mochi's setup and this Hyprland get along" "" "started --watchdog-fd 4"
setup_case "an option that Hyprland doesn't know any more is a trifle" 's/allow_session_lock_restore = true/option_of_the_past = true/' "started --watchdog-fd 4"
setup_case "a function is gone: nothing below that line would be read" 's/^hl\.gesture\(/hl.gesture_of_the_past(/' "*gesture_of_the_past*$gone"
setup_case "the event that starts the desktop is gone: it is read to its end, and nobody would start anything" 's/"hyprland\.start"/"start.of.the.past"/' "*start.of.the.past*$gone"
setup_case "a bracket is missing" 's/^local locked, held = \{/local locked, held = {{/' "*$gone"

# AI Boost is on: the effects stay off, however often the setup is read again.
cat > "$work/ask.lua" << EOF2
dofile("/usr/share/mochi/hypr/mochi.lua")
local f = io.open("$work/said", "w")
for _, k in ipairs({ "animations.enabled", "decoration.blur.enabled", "decoration.shadow.enabled" }) do f:write(tostring(hl.get_config(k)), " ") end
f:close()
EOF2
for state in off on; do
    echo "$state" > "$work/state"; rm -f "$work/said"; chmod -R a+rwX "$work"
    runuser -u mochicheck -- env HOME="$work/home" XDG_RUNTIME_DIR=/tmp MOCHI_LOWRAM_STATE="$work/state" "$real" --verify-config --config "$work/ask.lua" > /dev/null 2>&1
    want=$([ "$state" = on ] && echo "false false false " || echo "true true true ")
    if [ "$(cat "$work/said" 2> /dev/null)" = "$want" ]; then
        pass=$((pass + 1)); echo "ok   AI Boost $state: animations, blur and shadows are $want"
    else
        fail=$((fail + 1)); echo "FAIL AI Boost $state: animations, blur and shadows are $(cat "$work/said" 2> /dev/null), expected $want"
    fi
done
echo "$pass passed, $fail failed"
[ "$fail" -eq 0 ]
