#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ascii_sanitizador.py - Herramienta de clonacion Stardust.
Limpia caracteres Unicode (flechas, em-dashes) que rompen la sintaxis de Python
al copiar/pegar bloques de codigo desde Markdown.
"""

import re
import sys
import os

ARCHIVOS_POR_DEFECTO = [
    "router_cognitivo.py",
    "ritual_3i_mqtt.py",
    "stardust_config.py",
    "reloj_cosmico.py"
]

REEMPLAZOS = {
    "\u2192": "->",   # Flecha derecha
    "\u2014": "-",    # Em-dash
    "\u2013": "-",    # En-dash
    "\u201c": '"',    # Comilla izquierda
    "\u201d": '"',    # Comilla derecha
    "\u2018": "'",    # Comilla simple izquierda
    "\u2019": "'",    # Comilla simple derecha
    "\u2026": "...",  # Puntos suspensivos
    "\u2022": "*"     # Bullet point
}

def limpiar_archivo(ruta):
    if not os.path.exists(ruta):
        print(f"[-] No existe: {ruta}")
        return

    try:
        with open(ruta, "r", encoding="utf-8") as f:
            contenido = f.read()

        original = contenido
        for viejo, nuevo in REEMPLAZOS.items():
            contenido = contenido.replace(viejo, nuevo)

        # Eliminar cualquier otro caracter no-ASCII (preservando tildes basicas)
        contenido = re.sub(r"[^\x00-\x7F\u00E1\u00E9\u00ED\u00F3\u00FA\u00C1\u00C9\u00CD\u00D3\u00DA\u00F1\u00D1\u00FC\u00DC\u00BF\u00A1]", "", contenido)

        if contenido != original:
            with open(ruta, "w", encoding="utf-8") as f:
                f.write(contenido)
            print(f"[+] Limpiado: {ruta}")
        else:
            print(f"[=] Sin cambios: {ruta}")
    except Exception as e:
        print(f"[!] Error en {ruta}: {e}")

if __name__ == "__main__":
    archivos = sys.argv[1:] if len(sys.argv) > 1 else ARCHIVOS_POR_DEFECTO
    print("--- Sanitizador ASCII Stardust ---")
    for a in archivos:
        limpiar_archivo(a)
