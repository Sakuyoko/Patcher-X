#!/bin/sh
# opencore-mbp91 (post, right after opencore-mbp92 and right before hao-opencore): the 15-inch MacBook Pro's GMUX
# overrides in the image's ESP. Three codeless kexts carrying this model's rows of AppleMuxControl,
# AppleGraphicsDevicePolicy and AppleGraphicsPowerManagement, and their Kernel.Add entries. The rows are OCLP's
# (BSD 4-Clause); src/gmux/*.json holds them, src/gmux_overrides.py rebuilds the plists from them.
set -eu
# The kit's Python for the Mac the assembly runs on (golden-image.py sets OCLP_PYTHON); the builder VM's share copy
# for the legacy runner. HAO_TARGET_DATA (docs/layout.md) names the target's platform_data, where its "gmux" model is.
PY=${OCLP_PYTHON:-/private/var/ssdshare/py/bin/python3.12}
# $SYS is the image's mounted System volume. The overrides attach to classes inside Apple's own kexts, and no list in
# this repository says which kexts a Darwin 27 image carries: with the volume in hand the installer looks, leaves out
# (and names) an override whose driver is missing, rather than install a codeless kext that would attach to nothing.
set -- install --esp "$ESP" --target-data "${HAO_TARGET_DATA:?}"
# An explicit if: a bare `[ -n ... ] && set ...` leaves a non-zero status behind under `set -e`.
if [ -n "${SYS:-}" ]; then
    set -- "$@" --system "$SYS"
fi
"$PY" -I "$P/src/gmux_overrides.py" "$@"
plutil -lint "$ESP/EFI/OC/config.plist"
