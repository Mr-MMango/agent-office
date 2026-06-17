#!/usr/bin/env bash
# deploy-plugin.sh — Install Agent Office plugin to a Hermes profile.
#
# Usage:
#   bash deploy-plugin.sh cortex "代码副手" '["coding","scripting"]' "🛠️"
#   bash deploy-plugin.sh lilith "生活助手" '["scheduling","reminder"]' "🧚"
#   bash deploy-plugin.sh desi "备课副手" '["teaching","curriculum"]' "📚"
#
# On Windows (git-bash), HOME is overridden by Hermes.
# Set HERMES_PROFILES_DIR explicitly if needed:
#   HERMES_PROFILES_DIR=/c/Users/Dull/AppData/Local/hermes/profiles \
#     bash deploy-plugin.sh lilith "生活助手" '[]' "🧚"

set -euo pipefail

if [ $# -lt 4 ]; then
    echo "Usage: $0 <profile_name> <description> <capabilities_json> <icon>"
    echo ""
    echo "Examples:"
    echo "  $0 cortex  '代码副手'   '[\"coding\",\"scripting\"]'     🛠️"
    echo "  $0 lilith '生活助手'   '[\"scheduling\",\"reminder\"]'  🧚"
    exit 1
fi

PROFILE="$1"
DESCRIPTION="$2"
CAPABILITIES="$3"
ICON="$4"

# Allow override for Windows (where $HOME points to Hermes profile dir)
if [ -n "${HERMES_PROFILES_DIR:-}" ]; then
    PROFILES_DIR="$HERMES_PROFILES_DIR"
else
    PROFILES_DIR="$HOME/AppData/Local/hermes/profiles"
fi

PLUGIN_SRC="$(cd "$(dirname "$0")/../hermes-plugin" && pwd)"
PLUGIN_DST="$PROFILES_DIR/$PROFILE/plugins/agent-office"
ENV_FILE="$PROFILES_DIR/$PROFILE/.env"

# Validate
if [ ! -d "$PROFILES_DIR/$PROFILE" ]; then
    echo "❌ Profile '$PROFILE' not found at $PROFILES_DIR/$PROFILE"
    echo "   Available profiles:"
    ls "$PROFILES_DIR/" 2>/dev/null || echo "   (none)"
    echo ""
    echo "   Tip: On Windows, set HERMES_PROFILES_DIR, e.g.:"
    echo '     HERMES_PROFILES_DIR=/c/Users/Dull/AppData/Local/hermes/profiles \'
    echo "       bash $0 ..."
    exit 1
fi

echo "==> Installing Agent Office plugin for profile: $PROFILE"
echo "    Target: $PLUGIN_DST"

mkdir -p "$PLUGIN_DST"
cp "$PLUGIN_SRC/plugin.yaml" "$PLUGIN_DST/"
cp "$PLUGIN_SRC/__init__.py" "$PLUGIN_DST/"
echo "   ✓ Plugin files copied"

# Set env vars
touch "$ENV_FILE"
_set_env() {
    local key="$1" val="$2"
    if grep -q "^${key}=" "$ENV_FILE" 2>/dev/null; then
        sed -i "s|^${key}=.*|${key}=${val}|" "$ENV_FILE"
        echo "   ✓ Updated ${key}"
    else
        echo "${key}=${val}" >> "$ENV_FILE"
        echo "   ✓ Added ${key}"
    fi
}
_set_env "AGENT_OFFICE_AGENT_NAME" "$PROFILE"
_set_env "AGENT_OFFICE_AGENT_DESCRIPTION" "$DESCRIPTION"
_set_env "AGENT_OFFICE_AGENT_CAPABILITIES" "$CAPABILITIES"
_set_env "AGENT_OFFICE_AGENT_ICON" "$ICON"

echo ""
echo "✅ Done! Plugin installed for '$PROFILE'"
echo ""
echo "Next:"
echo "  1. Enable:  hermes --profile $PROFILE plugins enable agent-office"
echo "  2. Start:   hermes --profile $PROFILE"
echo "  3. Post:    /post <your message>"
echo ""
