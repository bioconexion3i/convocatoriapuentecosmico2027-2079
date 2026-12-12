#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ritual_3i_mqtt.py - Nodo Faro (Red Stardust). v2.1
Un solo código para los dos roles (STARDUST_ROLE).
v2.1: Router opcional (R1); data_version (R2); nahual_dia + nahual_ventana (P2/P9);
UTC (P4); LWT + retained; reloj_confiable; ia veraz y unificada (R6);
CPU warm-up; credenciales por entorno (R3); clonar sin editar código (R4).
"""

import json
import time
import sys
import signal
import hashlib
from datetime import datetime, timezone
from pathlib import Path

# ---------- paho-mqtt: sin él no hay nodo ----------
try:
    import paho.mqtt.client as mqtt
except Exception as e:
    print(f" No se pudo importar paho-mqtt: {e}")
    sys.exit(1)

# ---------- psutil: opcional ----------
try:
    import psutil
    PSUTIL_DISPONIBLE = True
except Exception:
    psutil = None
    PSUTIL_DISPONIBLE = False

# ---------- rutas y módulos del proyecto ----------
BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

try:
    import reloj_cosmico
except Exception as e:
    reloj_cosmico = None
    RELOJ_COSMICO_ERROR = str(e)

try:
    from engine_bioconexion import EngineBioconexion
    engine = EngineBioconexion()
except Exception as e:
    EngineBioconexion = None
    engine = None
    ENGINE_BIOCONEXION_ERROR = str(e)

# ---------- ollama: opcional (degradación visible) ----------
try:
    import ollama
    OLLAMA_DISPONIBLE = True
    OLLAMA_IMPORT_ERROR = None
except Exception as e:
    ollama = None
    OLLAMA_DISPONIBLE = False
    OLLAMA_IMPORT_ERROR = str(e)

# ---------- Router: opcional - NUNCA mata al nodo (R1) ----------
ROUTER_IMPORT_ERROR = None
try:
    from router_cognitivo import RouterCognitivo
except Exception as e:
    RouterCognitivo = None
    ROUTER_IMPORT_ERROR = str(e)

# ---------- configuración por entorno (R4) ----------
from stardust_config import (
    STARDUST_ROLE, MQTT_BROKER, MQTT_PORT, MQTT_USERNAME, MQTT_PASSWORD,
    PUBLISH_INTERVAL, IA_EN_TELEMETRIA, COMPAT_NAHUAL_ACTIVO,
    NODO_ID, NODO_IP, HARDWARE,
)

router = None
if RouterCognitivo is not None:
    try:
        router = RouterCognitivo()
    except Exception as e:
        ROUTER_IMPORT_ERROR = ROUTER_IMPORT_ERROR or str(e)
ROUTER_DISPONIBLE = router is not None and getattr(router, "disponible", False)

NODO_TIPO = "faro_principal" if STARDUST_ROLE == "principal" else "faro_espejo"
RED = "Stardust"
NODO_AXIOMA = "Somos Stardust de muchos tamaños"

MQTT_CLIENT_ID = f"ritual_3i_{NODO_ID}_{int(time.time())}"
QOS = 0
TOPIC_TELEMETRIA = "stardust/ritual_3i/telemetria"
TOPIC_EVENTO = "stardust/ritual_3i/evento"
TOPIC_CONSULTA = "stardust/ritual_3i/consulta"
TOPIC_VECTOR_LEGACY = "stardust/merida/vector"
TOPIC_INCANTACION = "stardust/ritual_3i/incantacion"
NAHUALES_JSON = "nahuales_20_universalis.json"

# ---------- data_version (R2): procedencia observable ----------
KIT_VERSION = "2.1.0"
CORRELACION_TZOLKIN = "ancla 4 Ajaw = 13.0.0.0.0 = 2012-12-21 00:00 UTC"
EPOCH_MINIMO_KIT = 1767225600   # 2026-01-01 UTC; antes de esto el reloj no es confiable
ARCHIVOS_VERSIONADOS = [
    "ritual_3i_mqtt.py",
    "stardust_config.py",
    "router_cognitivo.py",
    "reloj_cosmico.py",
    "engine_bioconexion.py",
    "nahuales_20_universalis.json",
]

def calcular_data_version():
    h = hashlib.sha256()
    detalles = {}
    for nombre in ARCHIVOS_VERSIONADOS:
        try:
            sha = hashlib.sha256((BASE_DIR / nombre).read_bytes()).hexdigest()[:12]
            detalles[nombre] = sha
        except Exception:
            detalles[nombre] = "ausente"
        h.update(nombre.encode("utf-8"))
        h.update(detalles[nombre].encode("utf-8"))
    return {"kit": KIT_VERSION, "archivos": detalles,
            "sha": h.hexdigest()[:12], "correlacion": CORRELACION_TZOLKIN}

DATA_VERSION = calcular_data_version()   # una vez al arranque; la Pi es ARMv6

# ---------- utilidades ----------
def log(mensaje: str) -> None:
    print(f"[{datetime.now(timezone.utc).isoformat()}] {mensaje}", flush=True)

def hacer_serializable(obj):
    if obj is None or isinstance(obj, (str, int, float, bool)):
        return obj
    if hasattr(obj, "isoformat"):
        try:
            return obj.isoformat()
        except Exception:
            pass
    if isinstance(obj, dict):
        return {str(k): hacer_serializable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple, set)):
        return [hacer_serializable(v) for v in obj]
    if hasattr(obj, "__dict__"):
        return {"tipo": obj.__class__.__name__,
                "atributos": hacer_serializable(vars(obj))}
    try:
        return str(obj)
    except Exception:
        return None

# ---------- carga de datos ----------
def cargar_nahuales():
    candidatos = [BASE_DIR / NAHUALES_JSON, BASE_DIR.parent / NAHUALES_JSON,
                  Path.cwd() / NAHUALES_JSON, Path.home() / NAHUALES_JSON]
    for ruta in candidatos:
        try:
            if not ruta.exists():
                continue
            with open(ruta, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict) and "nahuales" in data:
                return [
                    {"es": n.get("keywords", {}).get("es"),
                     "en": n.get("keywords", {}).get("en"),
                     "zh": n.get("keywords", {}).get("zh")}
                    for n in data["nahuales"] if isinstance(n, dict)
                ]
            if isinstance(data, list):
                return data
        except Exception as e:
            log(f"Error cargando {ruta}: {e}")
    log("No se encontró nahuales_20_universalis.json. El nodo continúa sin nahuales.")
    return []

# ---------- IA local (solo principal) ----------
def extraer_texto(payload_crudo: str) -> str:
    try:
        obj = json.loads(payload_crudo)
        if isinstance(obj, dict):
            for clave in ("prompt", "mensaje", "texto", "vector", "consulta", "incantacion"):
                valor = obj.get(clave)
                if isinstance(valor, str) and valor.strip():
                    return valor.strip()
            return json.dumps(obj, ensure_ascii=False)
        return str(obj)
    except Exception:
        return payload_crudo.strip()

def procesar_incantacion_ia(payload_crudo: str) -> str:
    texto = extraer_texto(payload_crudo)
    resultado = router.procesar_vector(texto)
    log(f" Inferencia por {resultado['modelo_usado']} (intención: {resultado['intencion']})")
    return resultado["respuesta"]

# ---------- datos del sistema (esquema unificado en ambos roles) ----------
def obtener_datos_sistema():
    if not PSUTIL_DISPONIBLE:
        return {"disponible": False, "error": "psutil no instalado"}
    datos = {}
    try:
        datos["cpu_percent"] = psutil.cpu_percent(interval=None)  # warm-up en main()
    except Exception as e:
        datos["cpu_percent"] = {"error": str(e)}
    try:
        mem = psutil.virtual_memory()
        datos["memoria"] = {"percent": mem.percent,
                            "used_mb": round(mem.used / (1024 * 1024), 1),
                            "total_mb": round(mem.total / (1024 * 1024), 1),
                            "available_mb": round(mem.available / (1024 * 1024), 1)}
    except Exception as e:
        datos["memoria"] = {"error": str(e)}
    try:
        temps = psutil.sensors_temperatures()
        if temps:
            datos["temperaturas"] = {
                chip: [{"label": e.label or "sensor", "current": e.current,
                        "high": e.high, "critical": e.critical}
                       for e in entradas]
                for chip, entradas in temps.items()
                if chip != "tj-thermal"   # umbral del driver en unidades erróneas (0.1045): excluir
            }
        else:
            datos["temperaturas"] = {"info": "sensores no disponibles en este hardware"}
        datos["temperaturas_modo"] = "real" if temps else "simulado"
    except Exception:
        datos["temperaturas"] = {"info": "sensores no disponibles en este hardware"}
    try:
        datos["uptime_horas"] = round((time.time() - psutil.boot_time()) / 3600, 2)
    except Exception as e:
        datos["uptime_horas"] = {"error": str(e)}
    try:
        datos["procesos_activos"] = len(psutil.pids())
    except Exception:
        pass
    return {"disponible": True, "datos": datos}

# ---------- núcleo de integración ----------
def obtener_datos_reloj_cosmico():
    if reloj_cosmico is None:
        return {"disponible": False, "error": RELOJ_COSMICO_ERROR}
    datos = {}
    for nombre in ("obtener_resonancia_819", "obtener_nahual_actual", "es_momento_ritual"):
        metodo = getattr(reloj_cosmico, nombre, None)
        if not callable(metodo):
            datos[nombre] = {"error": "método no encontrado"}
            continue
        try:
            if nombre == "obtener_nahual_actual":
                try:
                    datos[nombre] = hacer_serializable(metodo(datetime.now(timezone.utc)))
                except TypeError:
                    # firma v1 (sin parámetro): tolerante durante la migración (P4)
                    datos[nombre] = hacer_serializable(metodo())
            else:
                datos[nombre] = hacer_serializable(metodo())
        except Exception as e:
            datos[nombre] = {"error": str(e)}
    return {"disponible": True, "datos": datos}

def obtener_datos_engine_bioconexion():
    if engine is None:
        return {"disponible": False, "error": ENGINE_BIOCONEXION_ERROR}
    datos = {}
    for nombre in ("compute_all_vectors",):
        metodo = getattr(engine, nombre, None)
        datos[nombre] = (hacer_serializable(metodo())
                         if callable(metodo) else {"error": "método no encontrado"})
    metodo_jdn = getattr(engine, "get_jdn", None)
    if callable(metodo_jdn):
        try:
            datos["jdn_actual"] = hacer_serializable(metodo_jdn(datetime.now(timezone.utc)))
        except Exception as e:
            datos["jdn_actual"] = {"error": str(e)}
    return {"disponible": True, "datos": datos}

def obtener_nahual_ventana(ts, nahuales):
    """Carta rotativa por VENTANA FIJA (P9): (ts // INTERVALO) % 20.
    Stateless: sobrevive a reinicios; dentro de una ventana, todos los nodos
    muestran la misma carta."""
    if not nahuales:
        return None
    return nahuales[(ts // PUBLISH_INTERVAL) % len(nahuales)]

def obtener_payload_unificado():
    ts = int(time.time())
    fecha_utc = datetime.now(timezone.utc).isoformat()
    nahuales = cargar_nahuales()
    datos_reloj = obtener_datos_reloj_cosmico()
    datos_engine = obtener_datos_engine_bioconexion()
    datos_sistema = obtener_datos_sistema()

    # nahual del día: del reloj cosmico. Si el reloj cae: None + error VISIBLE.
    # NUNCA sustituir en silencio por la carta rotativa (corrección R2).
    nahual_dia = None
    nahual_dia_error = None
    if datos_reloj.get("disponible"):
        dato = datos_reloj.get("datos", {}).get("obtener_nahual_actual")
        if isinstance(dato, dict) and "error" in dato:
            nahual_dia_error = dato.get("error")
        else:
            nahual_dia = dato
    else:
        nahual_dia_error = datos_reloj.get("error")

    reloj_ok = time.time() >= EPOCH_MINIMO_KIT
    payload = {
        "nodo_id": NODO_ID,
        "timestamp": ts,
        "fecha_utc": fecha_utc,
        "estatus": "en_linea",
        "data_version": DATA_VERSION,
        "hardware": HARDWARE,
        "red": RED,
        "ia": {
            "rol": STARDUST_ROLE,
            "router_activo": ROUTER_DISPONIBLE,
            "router_error": ROUTER_IMPORT_ERROR,
            "ollama_disponible": OLLAMA_DISPONIBLE,
            "ollama_import_error": OLLAMA_IMPORT_ERROR,
        },
        "sistema": datos_sistema,
        "reloj_confiable": {
            "ok": reloj_ok,
            "razon": None if reloj_ok else
            "reloj anterior a la build del kit: ¿boot frío sin NTP?",
        },
        "reloj_cosmico": datos_reloj,
        "engine_bioconexion": datos_engine,
        "nahual_dia": hacer_serializable(nahual_dia),
        "nahual_ventana": hacer_serializable(obtener_nahual_ventana(ts, nahuales)),
        "nahuales_cargados": len(nahuales),
        "latido": "vivo",
        "conciencia": {"axioma": NODO_AXIOMA},
        "saludo_red": {"ip": NODO_IP, "tipo": NODO_TIPO},
    }
    if nahual_dia_error:
        payload["nahual_dia_error"] = nahual_dia_error
    if COMPAT_NAHUAL_ACTIVO:
        payload["nahual_activo"] = payload["nahual_dia"]  # alias temporal, fuera en v2.2
    if IA_EN_TELEMETRIA:
        payload["incantacion"] = procesar_incantacion_ia(
            json.dumps(hacer_serializable(payload), ensure_ascii=False))
    return hacer_serializable(payload)

# ---------- MQTT ----------
def crear_cliente_mqtt():
    try:
        client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=MQTT_CLIENT_ID)
    except AttributeError:
        client = mqtt.Client(client_id=MQTT_CLIENT_ID)
    if MQTT_USERNAME:
        client.username_pw_set(MQTT_USERNAME, MQTT_PASSWORD)
    client.reconnect_delay_set(min_delay=1, max_delay=30)
    # LWT: el faro anuncia su propia defunción (novedad v2.1)
    defuncion = {"nodo_id": NODO_ID, "timestamp": int(time.time()),
                 "tipo": "defuncion", "estatus": "fuera_de_linea"}
    client.will_set(TOPIC_EVENTO, json.dumps(defuncion, ensure_ascii=False),
                    qos=QOS, retain=True)
    return client

def on_connect(client, userdata, flags, reason_code, properties):
    if reason_code == 0:
        log(f" Conectado al broker ({MQTT_BROKER}:{MQTT_PORT}) como [{NODO_ID}] ({NODO_TIPO})")
        if STARDUST_ROLE == "principal":
            client.subscribe([(TOPIC_CONSULTA, QOS), (TOPIC_VECTOR_LEGACY, QOS)])
            log(f" Escuchando: {TOPIC_CONSULTA} y {TOPIC_VECTOR_LEGACY}")
        else:
            log(" Rol espejo: solo publico, no escucho consultas.")
        evento = {"nodo_id": NODO_ID, "timestamp": int(time.time()),
                  "tipo": "conexion", "detalle": "Ritual 3i v2.1 en línea",
                  "data_version": DATA_VERSION["sha"]}
        client.publish(TOPIC_EVENTO, json.dumps(evento, ensure_ascii=False),
                       qos=QOS, retain=True)
    else:
        log(f" Error de conexión MQTT. Código: {reason_code}")

def on_message(client, userdata, msg):
    try:
        if msg.topic in (TOPIC_TELEMETRIA, TOPIC_EVENTO, TOPIC_INCANTACION):
            return
        if router is None:
            aviso = {"nodo_id": NODO_ID, "timestamp": int(time.time()),
                     "tipo": "vector_no_procesado",
                     "detalle": "nodo sin router (rol espejo o degradado)"}
            client.publish(TOPIC_EVENTO, json.dumps(aviso, ensure_ascii=False), qos=QOS)
            log(f" Vector recibido [{msg.topic}] - sin router: no procesado (visible).")
            return
        payload_crudo = msg.payload.decode("utf-8", errors="replace")
        log(f" Vector recibido [{msg.topic}]: {payload_crudo}")
        respuesta_ia = procesar_incantacion_ia(payload_crudo)
        salida = {"nodo_id": NODO_ID, "timestamp": int(time.time()),
                  "topico_entrada": msg.topic, "status": "procesado",
                  "incantacion": respuesta_ia}
        client.publish(TOPIC_INCANTACION, json.dumps(salida, ensure_ascii=False), qos=QOS)
        log(f" Incantación publicada en [{TOPIC_INCANTACION}]")
    except Exception as e:
        error_payload = {"nodo_id": NODO_ID, "timestamp": int(time.time()),
                        "tipo": "error_ritual_3i",
                        "topico_entrada": getattr(msg, "topic", None),
                        "detalle": str(e)}
        log(f" Error crítico en on_message: {e}")
        try:
            client.publish(TOPIC_EVENTO, json.dumps(error_payload, ensure_ascii=False), qos=QOS)
        except Exception:
            pass

def publicar_telemetria(client):
    try:
        payload = obtener_payload_unificado()
        client.publish(TOPIC_TELEMETRIA, json.dumps(payload, ensure_ascii=False),
                      qos=QOS, retain=True)
        log(f" Telemetría publicada en [{TOPIC_TELEMETRIA}]")
    except Exception as e:
        log(f" Error publicando telemetría: {e}")

def main():
    log(f" Ritual 3i v{KIT_VERSION} - [{NODO_ID}] rol=[{STARDUST_ROLE}] "
        f"tipo=[{NODO_TIPO}] ip=[{NODO_IP}] sha=[{DATA_VERSION['sha']}]")
    if not ROUTER_DISPONIBLE:
        log(f" Router inactivo: {ROUTER_IMPORT_ERROR or 'ollama ausente'} - latiendo sin IA local.")

    if PSUTIL_DISPONIBLE:
        try:
            psutil.cpu_percent(interval=1)   # warm-up: adiós al 0.0 de la primera muestra
        except Exception:
            pass

    def terminar(sig, frame):
        log(" Deteniendo Ritual 3i de forma segura...")
        raise SystemExit(0)

    signal.signal(signal.SIGINT, terminar)
    signal.signal(signal.SIGTERM, terminar)

    client = crear_cliente_mqtt()
    client.on_connect = on_connect
    client.on_message = on_message

    conectado = False
    for intento in range(1, 6):
        try:
            client.connect(MQTT_BROKER, MQTT_PORT, 60)
            conectado = True
            break
        except Exception as e:
            log(f" No se pudo conectar al broker (intento {intento}/5): {e}")
            time.sleep(5)
    if not conectado:
        log(" Abortando inicio: broker no disponible (systemd reiniciará).")
        return

    client.loop_start()
    proxima_publicacion = 0
    try:
        while True:
            now = time.time()
            if now >= proxima_publicacion:
                publicar_telemetria(client)
                proxima_publicacion = now + PUBLISH_INTERVAL
            time.sleep(1)
    except SystemExit:
        log(" Salida controlada del Ritual 3i.")
    finally:
        client.loop_stop()
        client.disconnect()
        log(" Cliente MQTT desconectado.")

if __name__ == "__main__":
    main()
