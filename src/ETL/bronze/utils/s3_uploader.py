import json
import os
import time
from datetime import datetime
from pathlib import Path
from urllib.parse import quote
import requests

# En Windows usa D:\diaguita_retail_backup; dentro de Docker usa /backup (via docker-compose.yml)
LOCAL_BACKUP_ROOT = Path(os.getenv("LOCAL_BACKUP_ROOT", r"D:\diaguita_retail_backup"))
VOLUME_BASE_PATH = os.getenv("DATABRICKS_VOLUME_BASE", "/Volumes/bootcamp/bronze/landing").rstrip("/")
MAX_RETRIES = 3


def _obtener_credenciales_databricks():
    host = (
        os.getenv("DATABRICKS_HOST")
        or os.getenv("DATABRICKS_INSTANCE")
        or os.getenv("DATABRICKS_URL")
    )
    token = os.getenv("DATABRICKS_TOKEN") or os.getenv("DATABRICKS_PAT")
    if not host or not token:
        raise RuntimeError("Faltan DATABRICKS_HOST o DATABRICKS_TOKEN en las variables de entorno.")

    host = host.strip().rstrip("/")
    if not host.startswith("http"):
        host = f"https://{host}"
    return host, token.strip()


def guardar_jsonl_dual(datos, rel_subpath: str, nombre_archivo: str):
    """Guarda un listado de dicts en JSONL tanto en el backup local (Drive) como en el Volume de Databricks."""
    payload_bytes = "".join(
        json.dumps(row, ensure_ascii=False) + "\n" for row in datos
    ).encode("utf-8")

    # 1. Respaldo local (sincronizado con Google Drive)
    rel_clean = rel_subpath.strip("/")
    destino_local = LOCAL_BACKUP_ROOT / "landing" / Path(*rel_clean.split("/")) / nombre_archivo
    destino_local.parent.mkdir(parents=True, exist_ok=True)
    destino_local.write_bytes(payload_bytes)

    # 2. Subida al Unity Catalog Volume por Databricks Files API
    host, token = _obtener_credenciales_databricks()
    remote_path = f"{VOLUME_BASE_PATH}/{rel_clean}/{nombre_archivo}"
    encoded_path = quote(remote_path, safe="/=")
    url = f"{host}/api/2.0/fs/files{encoded_path}"
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/octet-stream",
    }

    ultimo_error = None
    for intento in range(1, MAX_RETRIES + 1):
        try:
            resp = requests.put(url, headers=headers, params={"overwrite": "true"}, data=payload_bytes, timeout=60)
            if 200 <= resp.status_code < 300:
                return destino_local, remote_path
            ultimo_error = f"HTTP {resp.status_code}: {resp.text[:200]}"
            if resp.status_code in (429, 500, 502, 503, 504) and intento < MAX_RETRIES:
                time.sleep(2 ** intento)
                continue
            break
        except requests.RequestException as e:
            ultimo_error = str(e)
            if intento < MAX_RETRIES:
                time.sleep(2 ** intento)
                continue
            break

    raise RuntimeError(f"Respaldo local OK ({destino_local}), pero falló subida al Volume: {ultimo_error}")


def subir_a_s3(datos, retailer, categoria):
    """Mantiene el nombre original para compatibilidad con los scrapers; escribe en Drive + Volume."""
    if not datos:
        print(f" [-] Sin datos nuevos para {retailer} | {categoria}.")
        return

    hoy = datetime.now()
    year, month, day = hoy.strftime("%Y"), hoy.strftime("%m"), hoy.strftime("%d")
    rel_subpath = f"retail/retailer_name={retailer}/category={categoria}/year={year}/month={month}/day={day}"
    nombre_archivo = f"{retailer}_{categoria}_bronze.jsonl"

    try:
        destino_local, remote_path = guardar_jsonl_dual(datos, rel_subpath, nombre_archivo)
        print(f" [^] Éxito Dual (Drive + Volume): {remote_path} | {len(datos)} productos.")
    except Exception as e:
        print(f" [X] Error al guardar {retailer} {categoria}: {e}")


def subir_macro_a_landing(datos, nombre_archivo=None):
    """Guarda las cotizaciones de DolarAPI en Drive + Volume respetando particiones Hive."""
    if not datos:
        print(" [-] Sin cotizaciones macro para guardar.")
        return

    ahora = datetime.now()
    year, month, day = ahora.strftime("%Y"), ahora.strftime("%m"), ahora.strftime("%d")
    rel_subpath = f"macro/year={year}/month={month}/day={day}"
    if not nombre_archivo:
        nombre_archivo = f"dolares_{ahora.strftime('%H%M%S')}.jsonl"

    destino_local, remote_path = guardar_jsonl_dual(datos, rel_subpath, nombre_archivo)
    print(f" [+] Macro guardado (Drive + Volume): {remote_path} ({len(datos)} cotizaciones)")