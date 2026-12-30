#!/usr/bin/env bash
# Tests for mochi-aiboost-watch: fake memory pressure, fake meminfo and a fake
# mochi-lowram that records what the watcher asked for.
set -u
cd "$(dirname "$0")/.." || exit 1
watch="$PWD/rootfs/usr/libexec/mochi/mochi-aiboost-watch"
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

pressure() { echo "some avg10=$1 avg60=0.00 avg300=0.00 total=1" > "$work/pressure"; }
free_pct() { printf 'MemTotal: 1000000 kB\nMemFree: 1 kB\nMemAvailable: %d kB\n' "$(( $1 * 10000 ))" > "$work/meminfo"; }

# Fake mochi-lowram: records the call and flips the state file. "on" can
# also make memory calm again (as freeing memory would).
cat > "$work/mochi-lowram" << 'FAKE'
#!/bin/sh
echo "$*" >> "$WORK/calls"
echo "$1" > "$WORK/state"
if [ "$1" = on ] && [ -n "$CALM_AFTER_ON" ]; then
    echo "some avg10=0.00 avg60=0.00 avg300=0.00 total=1" > "$WORK/pressure"
    printf 'MemTotal: 1000000 kB\nMemAvailable: 600000 kB\n' > "$WORK/meminfo"
fi
FAKE
chmod +x "$work/mochi-lowram"

pass=0 fail=0
run() {  # name, expected calls (joined by |), conf lines, checks, [extra env...]
    local name=$1 expect=$2 conf=$3 checks=$4 got
    shift 4
    printf '%b\n' "$conf" > "$work/conf"
    rm -f "$work/calls"; echo off > "$work/state"
    env WORK="$work" MOCHI_LOWRAM_CONF="$work/conf" MOCHI_PRESSURE="$work/pressure" \
        MOCHI_MEMINFO="$work/meminfo" MOCHI_LOWRAM_STATE="$work/state" MOCHI_LOWRAM_CMD="$work/mochi-lowram" \
        MOCHI_WATCH_INTERVAL=0.2 MOCHI_WATCH_CHECKS="$checks" MOCHI_WATCH_ANY_USER=1 XDG_RUNTIME_DIR="$work" "$@" \
        bash "$watch" > "$work/log" 2>&1
    got=$(paste -sd'|' "$work/calls" 2>/dev/null)
    if [ "$got" = "$expect" ]; then
        pass=$((pass + 1)); echo "ok   $name"
    else
        fail=$((fail + 1)); echo "FAIL $name"; echo "     expected: $expect"; echo "     got:      $got"
        sed 's/^/     log: /' "$work/log"
    fi
}

pressure 0.00; free_pct 50
run "calm PC -> nothing happens" "" 'AUTO="yes"' 4

pressure 25.40; free_pct 50
run "memory pressure -> AI Boost on, once" "on --auto" 'AUTO="yes"' 5

pressure 0.00; free_pct 5
run "under 8% RAM free -> AI Boost on" "on --auto" 'AUTO="yes"' 3

pressure 25.40; free_pct 50
run "one spike is not enough (needs two checks)" "" 'AUTO="yes"' 1

pressure 12.00; free_pct 50
run "custom threshold 20% -> 12% pressure is fine" "" 'AUTO="yes"\nAUTO_PRESSURE="20"' 4

pressure 25.40; free_pct 50
run "calm again -> AI Boost off after AUTO_OFF_AFTER" "on --auto|off --auto" \
    'AUTO="yes"\nAUTO_OFF_AFTER="1"' 12 CALM_AFTER_ON=1

pressure 25.40; free_pct 50
run "AUTO_OFF_AFTER=0 -> stays on" "on --auto" 'AUTO="yes"\nAUTO_OFF_AFTER="0"' 10 CALM_AFTER_ON=1

pressure 25.40; free_pct 50
(sleep 0.9; echo off > "$work/state") &   # the user switches it off by hand mid-run
run "switched off by hand -> leaves it alone" "on --auto" 'AUTO="yes"' 12
wait

# Switched on by hand and off again, in less time than between two checks. What was squeezed comes back, which looks tight.
pressure 0.00; free_pct 50
(sleep 0.7; echo on > "$work/state"; echo off > "$work/state"; pressure 25.40) &
run "switched on and off by hand -> leaves it alone, too" "" 'AUTO="yes"' 14
wait

pressure 0.00; free_pct 50
(sleep 0.7; echo on > "$work/state"; echo off > "$work/state"; pressure 25.40) &
run "... until AUTO_BACKOFF is over" "on --auto" 'AUTO="yes"\nAUTO_BACKOFF="1"' 20
wait

pressure 25.40; free_pct 81
run "apps wait, but most of the memory is free -> nothing to make room for" "" 'AUTO="yes"' 5

pressure 25.40; free_pct 50
run "AUTO=no -> watcher does nothing" "" 'AUTO="no"' 5

# AI Boost was never used since the start: there is no state yet. That is nothing to complain about, every five seconds.
pressure 0.00; free_pct 50
run "never used yet -> not a word" "" 'AUTO="yes"' 4 MOCHI_LOWRAM_STATE="$work/no-such-file"
if [ -s "$work/log" ]; then
    fail=$((fail + 1)); echo "FAIL it writes into the log: $(head -1 "$work/log")"
fi

# Non-admin accounts would get a password prompt: the watcher must not run.
pressure 25.40; free_pct 50
if id -nG | grep -qw wheel; then
    echo "skip non-admin test (this account is an admin)"
else
    printf 'AUTO="yes"\n' > "$work/conf"; rm -f "$work/calls"
    env WORK="$work" MOCHI_LOWRAM_CONF="$work/conf" MOCHI_PRESSURE="$work/pressure" \
        MOCHI_MEMINFO="$work/meminfo" MOCHI_LOWRAM_STATE="$work/state" MOCHI_LOWRAM_CMD="$work/mochi-lowram" \
        MOCHI_WATCH_INTERVAL=0.1 MOCHI_WATCH_CHECKS=5 bash "$watch" > "$work/log" 2>&1
    if [ ! -e "$work/calls" ] && grep -q "not an admin" "$work/log"; then
        pass=$((pass + 1)); echo "ok   non-admin account -> no automatic switching"
    else
        fail=$((fail + 1)); echo "FAIL non-admin account"
    fi
fi

# It is meant to live all day: check it really is small.
printf 'AUTO="yes"\n' > "$work/conf"; pressure 0.00; free_pct 50
env MOCHI_LOWRAM_CONF="$work/conf" MOCHI_PRESSURE="$work/pressure" MOCHI_MEMINFO="$work/meminfo" \
    MOCHI_LOWRAM_STATE="$work/state" MOCHI_WATCH_INTERVAL=0.2 MOCHI_WATCH_ANY_USER=1 bash "$watch" > /dev/null 2>&1 &
pid=$!
sleep 1.5
rss=$(awk '/^VmRSS/ {print $2}' "/proc/$pid/status")
kill "$pid"
if [ "${rss:-99999}" -lt 6000 ]; then
    pass=$((pass + 1)); echo "ok   watcher uses ${rss} kB of RAM (under 6 MB)"
else
    fail=$((fail + 1)); echo "FAIL watcher uses ${rss} kB of RAM"
fi

echo "$pass passed, $fail failed"
[ "$fail" -eq 0 ]
