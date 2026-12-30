#!/usr/bin/env bash
# Boot a Mochi OS ISO in QEMU (no GPU) and save screenshots of what a user sees.
#
#   scripts/boot-test.sh out/mochi-os-0.1-x86_64.iso [bios|uefi|secure|bios-safe|uefi-safe] [out-dir]
#
#   secure     UEFI with Secure Boot on, and Microsoft's keys
#   ...-safe   the second line of the menu, "safe graphics": no driver for the graphics card at all. The picture has to have the size that the line promises.
#
# QEMU's virtual screens have no 3D driver, so all of them lead to the safe-graphics desktop (the labwc session). Exits non-zero unless the last
# screenshot shows a desktop: a blank screen, a text login or a garbled picture is none.
# Needs: qemu-system-x86_64, socat, python3 (and OVMF for uefi).
set -euo pipefail

ISO="$1"
FIRMWARE="${2:-bios}"
OUT="${3:-boot-test-$FIRMWARE}"
SAFE=""
SCREEN=std
if [ "${FIRMWARE%-safe}" != "$FIRMWARE" ]; then
    FIRMWARE="${FIRMWARE%-safe}"
    # What the line of the menu promises. For UEFI the screen has to be one that the boot loader has no driver of its own for, as in every real PC.
    if [ "$FIRMWARE" = bios ]; then SAFE=1024x768; else SAFE=1280x720 SCREEN=virtio; fi
fi
WAIT="${BOOT_TEST_WAIT:-600}"     # seconds to wait for the desktop
SHOTS="${BOOT_TEST_SHOTS:-30 90 180 300 450 600}"
mkdir -p "$OUT"
MON="$OUT/monitor.sock"
rm -f "$MON"

accel=(-accel tcg)
if [ -w /dev/kvm ]; then
    accel=(-accel kvm -cpu host)
fi

firmware=()
if [ "$FIRMWARE" = secure ]; then
    # As in a PC from the shop: the boot loader and the kernel have to be signed by somebody whom Microsoft knows, or the firmware refuses them. Only the
    # firmware itself may write to its memory (SMM).
    code=/usr/share/OVMF/OVMF_CODE_4M.secboot.fd
    [ -f "$code" ] || { echo "OVMF firmware with Secure Boot not found" >&2; exit 1; }
    cp /usr/share/OVMF/OVMF_VARS_4M.ms.fd "$OUT/OVMF_VARS.fd"
    firmware=(-machine "q35,smm=on" -global "driver=cfi.pflash01,property=secure,value=on" -global ICH9-LPC.disable_s3=1
        -drive "if=pflash,format=raw,readonly=on,file=$code" -drive "if=pflash,format=raw,file=$OUT/OVMF_VARS.fd")
elif [ "$FIRMWARE" = uefi ]; then
    code=""
    for f in /usr/share/OVMF/OVMF_CODE_4M.fd /usr/share/OVMF/OVMF_CODE.fd /usr/share/edk2/ovmf/OVMF_CODE.fd; do
        [ -f "$f" ] && code="$f" && break
    done
    [ -n "$code" ] || { echo "OVMF firmware not found" >&2; exit 1; }
    vars_src="${code/CODE/VARS}"
    cp "$vars_src" "$OUT/OVMF_VARS.fd"
    firmware=(-drive "if=pflash,format=raw,readonly=on,file=$code" -drive "if=pflash,format=raw,file=$OUT/OVMF_VARS.fd")
fi

qemu-system-x86_64 "${accel[@]}" -m 4096 -smp 2 "${firmware[@]}" \
    -cdrom "$ISO" -boot d -vga "$SCREEN" -display none \
    -nic user,model=virtio-net-pci \
    -monitor "unix:$MON,server,nowait" \
    -serial "file:$OUT/serial.log" &
QEMU_PID=$!
trap 'kill $QEMU_PID 2>/dev/null || true' EXIT

shot() {
    echo "screendump $OUT/$1.ppm" | socat - "UNIX-CONNECT:$MON" > /dev/null
    sleep 1
    python3 "$(dirname "$0")/ppm2png.py" "$OUT/$1.ppm" "$OUT/$1.png" && rm -f "$OUT/$1.ppm"
}

look() { python3 "$(dirname "$0")/ppm2png.py" --describe "$OUT/$1.png"; }
press() { echo "sendkey $1" | socat - "UNIX-CONNECT:$MON" > /dev/null; sleep 1; }

start=$(date +%s)
for _ in $(seq 100); do [ -S "$MON" ] && break; sleep .1; done
if [ -n "$SAFE" ]; then
    # The menu is there as soon as the screen has its size and shows something. It waits ten seconds for a key.
    for _ in $(seq 120); do
        kill -0 $QEMU_PID 2>/dev/null || { echo "QEMU exited early" >&2; exit 1; }
        shot menu
        case "$(look menu)" in "1280x720"*blank) ;; "1280x720"*) break ;; esac
    done
    press down
    shot menu
    press ret
    echo "chose the second line of the menu, after $(( $(date +%s) - start )) s ($(look menu))"
fi
last=""
for t in $SHOTS; do
    [ "$t" -le "$WAIT" ] || break
    now=$(( $(date +%s) - start ))
    [ "$t" -gt "$now" ] && sleep $(( t - now ))
    kill -0 $QEMU_PID 2>/dev/null || { echo "QEMU exited early" >&2; exit 1; }
    shot "screen-${t}s"
    last=$(look "screen-${t}s")
    echo "saved $OUT/screen-${t}s.png ($last)"
done

# By the last screenshot the desktop has to be up (the screenshots are kept for a look).
case "$last" in
    *": a desktop") ;;
    *) echo "FAIL: at the end there is no desktop on the screen, but this: $last" >&2; exit 1 ;;
esac
if [ -n "$SAFE" ] && [ "${last%%,*}" != "$SAFE" ]; then
    echo "FAIL: the menu promises safe graphics at $SAFE, and the screen has ${last%%,*}" >&2
    exit 1
fi
echo "PASS: the desktop is there at the end of the boot test${SAFE:+, with safe graphics at $SAFE}"
