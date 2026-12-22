#!/bin/sh
# Abre el tablero del Centro sin instalar el plugin (macOS y Linux).
D="$(cd "$(dirname "$0")" && pwd)"
DATOS="$HOME/.centro-claude"
mkdir -p "$DATOS"
nohup python3 "$D/plugins/centro/app/servidor.py" --datos "$DATOS" > "$DATOS/servidor.log" 2>&1 &
echo "Abriendo el tablero. La primera vez tarda un minuto en medir; después se abre el navegador."
