#!/bin/bash
# Manage the metro-display systemd service
# Usage:
#   sudo ./service.sh install    — install and enable on boot
#   sudo ./service.sh uninstall  — stop, disable, and remove
#   sudo ./service.sh status     — show service status
#   sudo ./service.sh logs       — tail live logs

SERVICE_NAME="metro-display"
SERVICE_FILE="/etc/systemd/system/${SERVICE_NAME}.service"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

if [ "$EUID" -ne 0 ]; then
    echo "Please run as root: sudo ./service.sh $1"
    exit 1
fi

case "$1" in

    install)
        echo "Installing ${SERVICE_NAME} service..."

        cat > "$SERVICE_FILE" <<EOF
[Unit]
Description=Metro LED Panel Display
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
WorkingDirectory=${SCRIPT_DIR}
EnvironmentFile=${SCRIPT_DIR}/.env
ExecStart=/usr/bin/python3 ${SCRIPT_DIR}/metro-display.py --led-gpio-mapping adafruit-hat
Restart=on-failure
RestartSec=10

[Install]
WantedBy=multi-user.target
EOF

        systemctl daemon-reload
        systemctl enable "$SERVICE_NAME"
        systemctl start "$SERVICE_NAME"

        echo ""
        echo "Done. Service installed and started."
        echo "  Status:  sudo systemctl status ${SERVICE_NAME}"
        echo "  Logs:    sudo journalctl -u ${SERVICE_NAME} -f"
        echo "  Stop:    sudo systemctl stop ${SERVICE_NAME}"
        ;;

    uninstall)
        echo "Removing ${SERVICE_NAME} service..."

        systemctl stop "$SERVICE_NAME" 2>/dev/null
        systemctl disable "$SERVICE_NAME" 2>/dev/null
        rm -f "$SERVICE_FILE"
        systemctl daemon-reload

        echo "Done. Service removed."
        ;;

    status)
        systemctl status "$SERVICE_NAME"
        ;;

    logs)
        journalctl -u "$SERVICE_NAME" -f
        ;;

    *)
        echo "Usage: sudo ./service.sh [install|uninstall|status|logs]"
        exit 1
        ;;

esac
