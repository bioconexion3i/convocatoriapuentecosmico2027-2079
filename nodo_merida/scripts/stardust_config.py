#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""stardust_config.py - configuración por entorno. v2.1
Clonar un faro no debe exigir editar código (R4). Todo por entorno."""
import os
import socket

def _env(nombre, defecto=None):
    valor = os.environ.get(nombre)
    return valor if valor else defecto

def _entero(nombre, defecto):
    try:
        return int(_env(nombre, str(defecto)))
    except (TypeError, ValueError):
        return defecto

STARDUST_ROLE = (_env("STARDUST_ROLE", "principal") or "principal").strip().lower()
MQTT_BROKER = _env("STARDUST_MQTT_BROKER", "127.0.0.1")
MQTT_PORT = _entero("STARDUST_MQTT_PORT", 1883)
MQTT_USERNAME = _env("STARDUST_MQTT_USER")
MQTT_PASSWORD = _env("STARDUST_MQTT_PASS")
PUBLISH_INTERVAL = _entero("STARDUST_INTERVAL", 30) or 30
IA_EN_TELEMETRIA = (_env("STARDUST_IA_EN_TELEMETRIA", "0") == "1")
COMPAT_NAHUAL_ACTIVO = (_env("STARDUST_COMPAT_NAHUAL_ACTIVO", "0") == "1")

def _ip_hacia(destino, puerto):
    """IP local que alcanza al broker (truco UDP sin tráfico)."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect((destino, puerto))
            return s.getsockname()[0]
    except Exception:
        try:
            return socket.gethostbyname(socket.gethostname() or "localhost")
        except Exception:
            return "0.0.0.0"

def detectar_hardware():
    override = _env("STARDUST_HARDWARE")
    if override:
        return override
    for ruta in ("/proc/device-tree/model",
                 "/sys/devices/virtual/dmi/id/product_name"):
        try:
            with open(ruta, "r", errors="replace") as f:
                contenido = f.read().strip().strip("\x00").strip()
                if contenido:
                    return contenido
        except Exception:
            continue
    return "hardware-desconocido"

NODO_ID = _env("STARDUST_NODO_ID") or (socket.gethostname() or "faro-anonimo")
NODO_IP = _env("STARDUST_IP") or _ip_hacia(MQTT_BROKER, MQTT_PORT)
HARDWARE = detectar_hardware()
