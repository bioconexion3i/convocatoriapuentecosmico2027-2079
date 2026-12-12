#!/usr/bin/env python3
# reloj_cosmico.py - Ciclos mayas, resonancia 819 días y nahual actual
# v2.1 (2026-12-12) - Integración del parche UTC + Kin completo (auditoría GLM)

from datetime import datetime, timedelta, timezone, date
import json
import os

# ========================= CONSTANTES =========================

# Fecha base de referencia para el ciclo de 819 días
# Ajustada al 21 de diciembre de 2012 (13.0.0.0.0) según el proyecto
FECHA_BASE_MAYA = datetime(2012, 12, 21)

# Ancla del Tzolkin (correlación declarada)
ANCLA_TZOLKIN = date(2012, 12, 21)     # 13.0.0.0.0 = 4 Ajaw
CORRELACION_TZOLKIN = "ancla 4 Ajaw = 13.0.0.0.0 = 2012-12-21 (UTC)"

# Ruta al archivo de nahuales (asumiendo que está en el mismo directorio)
NAHUALES_JSON = os.path.join(os.path.dirname(__file__), "nahuales_20_universalis.json")

# Cargar nahuales una sola vez al inicio
try:
    with open(NAHUALES_JSON, "r", encoding="utf-8") as f:
        data = json.load(f)
    if isinstance(data, dict) and "nahuales" in data:
        NAHUALES = data["nahuales"]
    else:
        NAHUALES = []
        print("Advertencia: No se pudo cargar la lista de nahuales.")
except Exception as e:
    NAHUALES = []
    print(f"Error cargando nahuales: {e}")

# ========================= CICLO 819 =========================

def obtener_resonancia_819():
    """
    Calcula la resonancia del ciclo de 819 días.
    Retorna un valor flotante entre 0 y 1 que representa la fase actual del ciclo.
    0 = inicio del ciclo, 1 = final (justo antes del siguiente inicio).
    """
    ahora = datetime.now()
    delta = ahora - FECHA_BASE_MAYA
    dias_desde_base = delta.days + delta.seconds / 86400.0  # incluir fracción de día
    ciclo = 819.0
    fase = (dias_desde_base % ciclo) / ciclo
    return fase  # valor entre 0 y 1

def es_momento_ritual(margen_horas=12):
    """
    Determina si hoy es un punto de armonía máxima:
    - Inicio exacto de un ciclo de 819 días (fase 0)
    - Cuadrantes (cada 204.75 días) con margen.
    Retorna True si está dentro del margen.
    """
    fase = obtener_resonancia_819()
    # Inicio de ciclo
    if fase < 1e-6 or abs(fase - 1.0) < 1e-6:
        return True
    # Cuadrantes: 0.25, 0.5, 0.75
    cuadrantes = [0.25, 0.5, 0.75]
    margen = margen_horas / 24.0 / 819.0  # convertir horas a fracción del ciclo
    for q in cuadrantes:
        if abs(fase - q) <= margen:
            return True
    return False

# ========================= TZOLKIN (KIN COMPLETO) =========================

def obtener_kin_actual(dt_utc=None):
    """
    Kin completo (tono + nahual) en UTC.
    Tono verificado contra dos anclas: 4 Ajaw (2012-12-21) y Kin 3 Ik' (2026-11-20).
    Rechaza datetimes naive: son ambiguos.
    """
    if dt_utc is None:
        dt_utc = datetime.now(timezone.utc)
    if dt_utc.tzinfo is None:
        raise ValueError("obtener_kin_actual exige datetime consciente (UTC)")
    
    dias = (dt_utc.date() - ANCLA_TZOLKIN).days
    indice_nahual = (dias + 19) % 20          # +19 alinea el índice 0 con Ajaw (19)
    tono = ((dias + 3) % 13) + 1              # tono derivado del ancla 4 Ajaw
    
    if NAHUALES and 0 <= indice_nahual < len(NAHUALES):
        nahual = NAHUALES[indice_nahual]
    else:
        nahual = {
            "id": indice_nahual,
            "nombre_maya": "Desconocido",
            "nahual_azteca": "",
            "significado": "",
            "keywords": {"es": [], "en": [], "zh": []}
        }
    
    return {"tono": tono, "nahual": nahual}

def obtener_nahual_actual(dt_utc=None):
    """
    Nahual del día en UTC (v2.1: firma con datetime opcional).
    """
    return obtener_kin_actual(dt_utc)["nahual"]

# ========================= PRUEBA =========================

if __name__ == "__main__":
    print(f"Resonancia 819: {obtener_resonancia_819():.4f}")
    print(f"Es momento ritual: {es_momento_ritual()}")
    
    kin = obtener_kin_actual()
    print(f"Kin actual: {kin['tono']} {kin['nahual']['nombre_maya']} ({kin['nahual']['significado']})")
    
    # Sonda calendárica del 12-dic-2026
    fecha_sonda = datetime(2026, 12, 12, 16, 0, 0, tzinfo=timezone.utc)
    kin_sonda = obtener_kin_actual(fecha_sonda)
    print(f"Sonda 12-dic-2026: Kin {kin_sonda['tono']} {kin_sonda['nahual']['nombre_maya']}")
    
    # Sonda 13-dic-2026
    fecha_sonda2 = datetime(2026, 12, 13, 16, 0, 0, tzinfo=timezone.utc)
    kin_sonda2 = obtener_kin_actual(fecha_sonda2)
    print(f"Sonda 13-dic-2026: Kin {kin_sonda2['tono']} {kin_sonda2['nahual']['nombre_maya']}")
