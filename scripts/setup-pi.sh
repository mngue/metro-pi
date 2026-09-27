#!/usr/bin/env bash
#
# Bootstrap a fresh Raspberry Pi OS image to run metro-display.
#
# Raspberry Pi OS Lite ships without make, without a build toolchain, and
# without the rgbmatrix bindings. This installs all three, then verifies the
# imports against the *system* python3 as root -- which is what the systemd
# unit actually runs (see ExecStart in the Makefile's SERVICE_UNIT).
#
# The venv built by `make install-pi` is used only by the test suite. The
# service never touches it, so installing the runtime deps there instead would
# leave the display failing on ImportError while everything looked fine.
#
# Idempotent: safe to re-run.
#
#   bash scripts/setup-pi.sh              # full setup
#   bash scripts/setup-pi.sh --dry-run    # print the steps, change nothing
#   bash scripts/setup-pi.sh --skip-service
#   bash scripts/setup-pi.sh --verify-only

set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
RGB_SRC="${HOME}/rpi-rgb-led-matrix"
RGB_REPO="https://github.com/hzeller/rpi-rgb-led-matrix.git"

DRY_RUN=0
SKIP_SERVICE=0
VERIFY_ONLY=0

for arg in "$@"; do
	case "$arg" in
		--dry-run)      DRY_RUN=1 ;;
		--skip-service) SKIP_SERVICE=1 ;;
		--verify-only)  VERIFY_ONLY=1 ;;
		-h|--help)      sed -n '2,20p' "${BASH_SOURCE[0]}" | sed 's/^# \?//'; exit 0 ;;
		*)              echo "unknown option: $arg" >&2; exit 2 ;;
	esac
done

if [ "$(id -u)" -eq 0 ]; then SUDO=""; else SUDO="sudo"; fi

say()  { printf '\n\033[1m==> %s\033[0m\n' "$*"; }
warn() { printf '\033[33mwarning: %s\033[0m\n' "$*" >&2; }
die()  { printf '\033[31merror: %s\033[0m\n' "$*" >&2; exit 1; }

run() {
	if [ "$DRY_RUN" -eq 1 ]; then
		printf '  [dry-run] %s\n' "$*"
	else
		printf '  + %s\n' "$*"
		"$@"
	fi
}


check_host() {
	say "Checking host"
	local model="unknown"
	[ -r /proc/device-tree/model ] && model="$(tr -d '\0' < /proc/device-tree/model)"
	printf '  model:  %s\n' "$model"
	printf '  os:     %s\n' "$( . /etc/os-release 2>/dev/null && echo "$PRETTY_NAME" )"
	printf '  python: %s\n' "$(python3 --version 2>&1)"

	case "$model" in
		*"Raspberry Pi"*) ;;
		*) die "this does not look like a Raspberry Pi -- run it on the Pi, not the dev machine" ;;
	esac

	# hzeller's library drives the GPIO directly and has no Pi 5 support.
	case "$model" in
		*"Raspberry Pi 5"*) die "rpi-rgb-led-matrix does not support the Pi 5's GPIO" ;;
	esac

	# Upstream's pyproject declares requires-python >= 3.11, so bullseye (3.9)
	# cannot build current bindings at all -- Bookworm or newer is required.
	python3 -c 'import sys; sys.exit(sys.version_info < (3, 11))' \
		|| die "python3 >= 3.11 required by rgbmatrix -- flash Raspberry Pi OS Bookworm or newer"
}


install_packages() {
	say "Installing system packages"
	# python3-{requests,pil,dotenv} go to the system dist-packages the service
	# reads. build-essential also supplies `make`, which Lite images lack and
	# `make service-install` needs later in this script. cmake and ninja come
	# from apt so the rgbmatrix build doesn't need PyPI wheels for them, which
	# may not exist for 32-bit ARM.
	run $SUDO apt-get update
	run $SUDO apt-get install -y \
		git \
		build-essential \
		python3-dev \
		python3-pip \
		python3-venv \
		cython3 \
		cmake \
		ninja-build \
		python3-requests \
		python3-pil \
		python3-dotenv

	# python3-dotenv is packaged in current Debian, but fall back rather than
	# fail the whole run if this release drops it. PEP 668 marks the system
	# environment externally-managed, hence the explicit override.
	if ! $SUDO python3 -c 'import dotenv' >/dev/null 2>&1 && [ "$DRY_RUN" -eq 0 ]; then
		warn "python3-dotenv unavailable via apt; falling back to pip"
		run $SUDO pip3 install --break-system-packages python-dotenv
	fi
}


build_rgbmatrix() {
	say "Building rgbmatrix bindings for system python3"
	if [ -d "$RGB_SRC/.git" ]; then
		run git -C "$RGB_SRC" pull --ff-only \
			|| warn "could not update $RGB_SRC; building the existing checkout"
	else
		run git clone --depth 1 "$RGB_REPO" "$RGB_SRC"
	fi

	# Upstream builds via pyproject (scikit-build-core + Cython) from the repo
	# root. Install as root into system python, since that's what the service
	# runs; PEP 668 marks it externally-managed, hence the override. The source
	# tree is kept so a rebuild after a Python upgrade is one command.
	if ! run $SUDO python3 -m pip install --break-system-packages "$RGB_SRC"; then
		die "rgbmatrix build failed.
    If it failed fetching build tools (scikit-build-core, cython), check the
    network and re-run. If it failed compiling, reflash with the Bookworm
    'Legacy' Lite image -- still supported, better-trodden for this library --
    and re-run this script."
	fi
}


configure_boot() {
	say "Configuring boot options"
	# Bookworm moved config.txt from /boot to /boot/firmware.
	local cfg=/boot/firmware/config.txt
	[ -f "$cfg" ] || cfg=/boot/config.txt
	[ -f "$cfg" ] || { warn "no config.txt found; skipping"; return 0; }
	printf '  using %s\n' "$cfg"

	# The onboard sound driver contends with the PWM hardware the panel uses,
	# which shows up as flicker.
	if grep -qE '^\s*dtparam=audio=off' "$cfg"; then
		printf '  audio already disabled\n'
	else
		run $SUDO sed -i 's/^\s*dtparam=audio=on/#&/' "$cfg"
		if [ "$DRY_RUN" -eq 1 ]; then
			printf '  [dry-run] append dtparam=audio=off to %s\n' "$cfg"
		else
			printf 'dtparam=audio=off\n' | $SUDO tee -a "$cfg" >/dev/null
			printf '  + appended dtparam=audio=off (takes effect after reboot)\n'
		fi
	fi
}


install_service() {
	say "Installing systemd service"
	if [ ! -f "$REPO_ROOT/.env" ]; then
		warn "no .env at $REPO_ROOT -- copy it from the old card, then run:
    cd $REPO_ROOT && make service-install"
		return 0
	fi
	run make -C "$REPO_ROOT" service-install
}


verify() {
	say "Verifying (as root, against system python3 -- what the service uses)"
	local failed=0 path
	for mod in requests PIL dotenv rgbmatrix; do
		if [ "$DRY_RUN" -eq 1 ]; then
			printf '  [dry-run] import %s\n' "$mod"
			continue
		fi
		if path="$($SUDO python3 -c "import $mod; print($mod.__file__)" 2>/dev/null)"; then
			printf '  \033[32mok\033[0m   %-10s %s\n' "$mod" "$path"
		else
			printf '  \033[31mFAIL\033[0m %-10s could not import\n' "$mod"
			failed=1
		fi
	done
	[ "$failed" -eq 0 ] || die "the service will not start until the above import(s) resolve"

	if [ "$DRY_RUN" -eq 0 ] && [ -f /etc/systemd/system/metro-display.service ]; then
		printf '  service: %s\n' "$(systemctl is-active metro-display 2>&1 || true)"
	fi
}


if [ "$VERIFY_ONLY" -eq 1 ]; then
	verify
	exit 0
fi

check_host
install_packages
build_rgbmatrix
configure_boot
[ "$SKIP_SERVICE" -eq 1 ] || install_service
verify

say "Done"
cat <<'EOF'
  Reboot to pick up the boot config change:  sudo reboot
  Logs:                                      journalctl -u metro-display -f

  Optional, for panel steadiness: add `isolcpus=3` to the end of the single
  line in cmdline.txt to reserve a core for the matrix refresh. Left off by
  default -- it trades general responsiveness for fewer visual glitches.
EOF
