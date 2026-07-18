#!/usr/bin/env bash
# Installs Habit Tracker as a desktop app on Ubuntu / GNOME.
set -e

APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DESKTOP_FILE="$HOME/.local/share/applications/habit-tracker.desktop"

# Make sure Tkinter is available
if ! python3 -c "import tkinter" 2>/dev/null; then
    echo "Tkinter is missing. Installing python3-tk (needs sudo)..."
    sudo apt update && sudo apt install -y python3-tk
fi

chmod +x "$APP_DIR/habit_tracker.py"

mkdir -p "$(dirname "$DESKTOP_FILE")"
cat > "$DESKTOP_FILE" << EOF
[Desktop Entry]
Type=Application
Name=Habit Tracker
Comment=Track habits, your daily schedule, and discipline
Exec=python3 $APP_DIR/habit_tracker.py
Icon=checkbox-checked-symbolic
Terminal=false
Categories=Utility;
EOF

update-desktop-database "$HOME/.local/share/applications" 2>/dev/null || true

echo "Done! Search for \"Habit Tracker\" in your app launcher,"
echo "or run:  python3 $APP_DIR/habit_tracker.py"
