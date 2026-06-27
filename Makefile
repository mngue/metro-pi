.PHONY: install install-pi test run run-local run-local-reload service-install service-uninstall service-reinstall service-status service-logs help

SCRIPT_DIR    := $(CURDIR)
SERVICE_NAME  := metro-display
SERVICE_FILE  := /etc/systemd/system/$(SERVICE_NAME).service
LED_FLAGS     := --led-gpio-mapping adafruit-hat --led-rows=32 --led-cols=64 --led-slowdown-gpio=2 --led-chain=3 --led-pixel-mapper="V-mapper:Z" -b 90
APP_PYTHONPATH := $(SCRIPT_DIR)/src


define SERVICE_UNIT
[Unit]
Description=Metro LED Panel Display
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
WorkingDirectory=$(SCRIPT_DIR)
EnvironmentFile=$(SCRIPT_DIR)/.env
Environment=PYTHONPATH=$(APP_PYTHONPATH)
ExecStart=/usr/bin/python3 -m metro_display $(LED_FLAGS)
Restart=on-failure
RestartSec=10

[Install]
WantedBy=multi-user.target
endef
export SERVICE_UNIT

help: ## Show available targets
	@grep -E '^[a-zA-Z_-]+:.*##' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*##"}; {printf "  %-20s %s\n", $$1, $$2}'

install: ## Install Python deps for Mac/dev
	python3 -m venv venv
	venv/bin/pip install --upgrade pip -q
	venv/bin/pip install -e ".[dev]"

install-pi: ## Install Python deps for Pi (installs system packages first)
	sudo apt-get install python-dev-is-python3 python3-pil cython3
	python3 -m venv venv
	venv/bin/pip install --upgrade pip -q
	venv/bin/pip install -e ".[pi]"

test: ## Run all tests
	venv/bin/pytest

run: ## Run the metro display
	@if [ -f "$(SCRIPT_DIR)/.env" ]; then set -a; . "$(SCRIPT_DIR)/.env"; set +a; fi; \
	exec sudo -E env PYTHONPATH="$(APP_PYTHONPATH)" python3 -m metro_display $(LED_FLAGS)

run-local: ## Run the metro display locally with RGBMatrixEmulator
	@if [ -f "$(SCRIPT_DIR)/.env" ]; then set -a; . "$(SCRIPT_DIR)/.env"; set +a; fi; \
	METRO_DISPLAY_EMULATOR=1 PYTHONPATH="$(APP_PYTHONPATH)" venv/bin/python -m metro_display --led-rows=96 --led-cols=64 -b 90

run-local-reload: ## Run locally with RGBMatrixEmulator and restart on file changes
	@if [ -f "$(SCRIPT_DIR)/.env" ]; then set -a; . "$(SCRIPT_DIR)/.env"; set +a; fi; \
	METRO_DISPLAY_EMULATOR=1 PYTHONPATH="$(APP_PYTHONPATH)" venv/bin/python scripts/dev_reload.py -- venv/bin/python -m metro_display --led-rows=96 --led-cols=64 -b 90

service-install: ## Install and enable the systemd service
	@echo "Installing $(SERVICE_NAME) service..."
	@echo "$$SERVICE_UNIT" | sudo tee "$(SERVICE_FILE)" > /dev/null
	@sudo systemctl daemon-reload
	@sudo systemctl enable "$(SERVICE_NAME)"
	@sudo systemctl start "$(SERVICE_NAME)"
	@echo ""
	@echo "Done. Service installed and started."
	@echo "  Status:  make service-status"
	@echo "  Logs:    make service-logs"
	@echo "  Stop:    sudo systemctl stop $(SERVICE_NAME)"

service-uninstall: ## Stop, disable, and remove the systemd service
	@echo "Removing $(SERVICE_NAME) service..."
	@sudo systemctl stop "$(SERVICE_NAME)" 2>/dev/null || true
	@sudo systemctl disable "$(SERVICE_NAME)" 2>/dev/null || true
	@sudo rm -f "$(SERVICE_FILE)"
	@sudo systemctl daemon-reload
	@echo "Done. Service removed."

service-reinstall: ## Reinstall the systemd service
	$(MAKE) service-uninstall
	$(MAKE) service-install

service-status: ## Show systemd service status
	systemctl status "$(SERVICE_NAME)"

service-logs: ## Tail live service logs
	journalctl -u "$(SERVICE_NAME)" -f
