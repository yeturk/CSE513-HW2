#!/bin/sh
# Records the Ubuntu environment for Section 5 in logs/environment.txt.
# Read-only: no kernel setting is changed. Run from the repository root.
set -u
mkdir -p logs
out=logs/environment.txt

show() {
    echo "\$ $*"
    "$@" 2>&1
    echo
}

{
    echo "# Recorded $(date -u '+%Y-%m-%d %H:%M:%S UTC')"
    echo
    # The four commands required by the assignment.
    show cat /etc/os-release
    show uname -r
    show getconf PAGESIZE
    show cc --version

    # Extra context that helps interpret the fault counts.
    show uname -m
    show cat /proc/version
    show cat /sys/kernel/mm/transparent_hugepage/enabled
    show cat /sys/kernel/mm/transparent_hugepage/defrag
    show cat /sys/kernel/mm/transparent_hugepage/use_zero_page
    show cat /sys/kernel/mm/transparent_hugepage/hpage_pmd_size
    show sh -c 'grep -E "^(MemTotal|MemFree|MemAvailable|SwapTotal|SwapFree|AnonHugePages|Hugepagesize)" /proc/meminfo'
    show cat /proc/swaps
    show sh -c 'systemd-detect-virt 2>/dev/null || echo "systemd-detect-virt unavailable"'
    show sh -c 'echo "WSL_DISTRO_NAME=${WSL_DISTRO_NAME:-unset}"'
    show sh -c 'df -T . | tail -n 1'
} > "$out"

echo "Wrote $out"
