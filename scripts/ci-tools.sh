#!/usr/bin/env bash
# ci-tools.sh PACKAGE... : install packages on GitHub's test machine and let it use KVM.
#
# Its package mirror is sometimes so slow that a whole test run was lost. So: download
# with a time limit, take another mirror after a failure, and install without the network.
set -uo pipefail
options=(-qq -o Acquire::Retries=2 -o Acquire::http::Timeout=20)
for try in 1 2 3 4; do
    if sudo timeout -k 5 120 apt-get "${options[@]}" update &&
            sudo timeout -k 5 240 apt-get "${options[@]}" -y --download-only install "$@"; then
        break
    fi
    echo "::warning::The package mirror is slow or broken (try $try)"
    sudo sed -i 's|azure\.archive\.ubuntu\.com|archive.ubuntu.com|g' \
        /etc/apt/apt-mirrors.txt /etc/apt/sources.list /etc/apt/sources.list.d/* 2> /dev/null
done
sudo apt-get "${options[@]}" -y install "$@" || exit 1

echo 'KERNEL=="kvm", GROUP="kvm", MODE="0666"' | sudo tee /etc/udev/rules.d/99-kvm.rules
sudo udevadm control --reload-rules
sudo udevadm trigger --name-match=kvm || true
