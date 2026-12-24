import os
import sys
import time
import threading
from pathlib import Path
from urllib.parse import quote
from concurrent.futures import ThreadPoolExecutor, as_completed
import requests

# === CONFIGURACIÓN ===
LOCAL_LANDING_ROOT = Path(r"D:\diaguita_retail_backup\landing")
VOLUME_BASE_PATH = "/Volumes/bootcamp/bronze/landing"
MAX_WORKERS = 6
MAX_RETRIES = 3

_thread_local = threading.local()


def cargar_env_automatico():
    """Busca y carga el .env del proyecto igual que rescate_s3_historico.py."""
    script_dir = Path(__file__).resolve().parent
    candidatos = [Path.cwd() / ".env", script_dir / ".env"] + [p / ".env" for p in script_dir.parents[:4]]

    for env_path in candidatos:
        if env_path.is_file():
            print(f"[*] Cargando variables de entorno desde: {env_path}")
            with open(env_path, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line or line.startswith("#") or "=" not in line:
                        continue
                    key, value = line.split("=", 1)
                    os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))
            return


def obtener_credenciales_databricks():
    host = (
        os.getenv("DATABRICKS_HOST")
        or os.getenv("DATABRICKS_INSTANCE")
        or os.getenv("DATABRICKS_URL")
    )
    token = os.getenv("DATABRICKS_TOKEN") or os.getenv("DATABRICKS_PAT")

    if not host or not token:
        claves_dbx = [k for k in os.environ if "DATABRICKS" in k.upper()]
        print("[X] Faltan credenciales de Databricks (DATABRICKS_HOST / DATABRICKS_TOKEN) en el .env.")
        print(f"    Claves detectadas con 'DATABRICKS': {claves_dbx}")
        sys.exit(1)

    host = host.strip().rstrip("/")
    if not host.startswith("http"):
        host = f"https://{host}"
    return host, token.strip()


def get_session(token: str) -> requests.Session:
    if not hasattr(_thread_local, "session"):
        s = requests.Session()
        s.headers.update({
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/octet-stream",
        })
        _thread_local.session = s
    return _thread_local.session


def subir_archivo(host: str, token: str, archivo_local: Path):
    rel_posix = archivo_local.relative_to(LOCAL_LANDING_ROOT).as_posix()
    remote_path = f"{VOLUME_BASE_PATH}/{rel_posix}"
    encoded_path = quote(remote_path, safe="/=")
    url = f"{host}/api/2.0/fs/files{encoded_path}"

    data = archivo_local.read_bytes()
    session = get_session(token)

    for intento in range(1, MAX_RETRIES + 1):
        try:
            resp = session.put(url, params={"overwrite": "true"}, data=data, timeout=60)
            if 200 <= resp.status_code < 300:
                return (rel_posix, len(data), None)
            if resp.status_code in (429, 500, 502, 503, 504) and intento < MAX_RETRIES:
                time.sleep(2 ** intento)
                continue
            return (rel_posix, 0, f"HTTP {resp.status_code}: {resp.text[:200]}")
        except requests.RequestException as e:
            if intento < MAX_RETRIES:
                time.sleep(2 ** intento)
                continue
            return (rel_posix, 0, str(e))


def main():
    cargar_env_automatico()
    host, token = obtener_credenciales_databricks()

    if not LOCAL_LANDING_ROOT.is_dir():
        print(f"[X] No existe la carpeta local: {LOCAL_LANDING_ROOT}")
        sys.exit(1)

    archivos = sorted(p for p in LOCAL_LANDING_ROOT.rglob("*") if p.is_file())
    total = len(archivos)
    total_bytes = sum(p.stat().st_size for p in archivos)

    print(f"[*] Destino Databricks: {host} -> {VOLUME_BASE_PATH}")
    print(f"[+] Archivos locales a subir: {total:,} ({total_bytes / (1024 * 1024):.2f} MB)\n")

    subidos = 0
    bytes_subidos = 0
    errores = []

    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
        futuros = [executor.submit(subir_archivo, host, token, p) for p in archivos]
        for idx, futuro in enumerate(as_completed(futuros), start=1):
            rel_posix, size, err = futuro.result()
            if err:
                errores.append((rel_posix, err))
            else:
                subidos += 1
                bytes_subidos += size

            if idx % 100 == 0 or idx == total:
                print(f" -> Progreso: {idx:,}/{total:,} | Subidos: {subidos:,} | Errores: {len(errores)}")

    print("\n================ VERIFICACIÓN DE SUBIDA ================")
    print(f"Local  -> {total:,} archivos | {total_bytes:,} bytes ({total_bytes / (1024 * 1024):.2f} MB)")
    print(f"Volume -> {subidos:,} archivos | {bytes_subidos:,} bytes ({bytes_subidos / (1024 * 1024):.2f} MB)")
    print(f"Errores: {len(errores)}")

    if errores:
        print("\n[X] Primeros errores detectados:")
        for ruta, err in errores[:10]:
            print(f"   - {ruta}: {err}")
        sys.exit(1)

    print("\n[OK] SUBIDA COMPLETA AL UNITY CATALOG VOLUME.")


if __name__ == "__main__":
    main()