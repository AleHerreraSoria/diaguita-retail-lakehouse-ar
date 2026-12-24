import os
import sys
from pathlib import Path
import boto3
from botocore.exceptions import ClientError, NoCredentialsError

# === CONFIGURACIÓN ===
LOCAL_BACKUP_ROOT = Path(r"D:\diaguita_retail_backup")
BUCKET_DEFAULT = "alumno-aherrera-datos"
PREFIX_DEFAULT = "landing/"


def cargar_env_automatico():
    """Busca y carga un archivo .env en la carpeta actual o carpetas padre sin requerir python-dotenv."""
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
                    key = key.strip()
                    value = value.strip().strip('"').strip("'")
                    os.environ.setdefault(key, value)
            return
    print("[!] No se encontró archivo .env; se usarán las variables de entorno del sistema o ~/.aws/credentials.")


def rescatar_landing_s3():
    cargar_env_automatico()

    bucket = os.getenv("S3_BUCKET_NAME", BUCKET_DEFAULT)
    base_prefix = os.getenv("S3_BASE_PREFIX", PREFIX_DEFAULT).strip("/") + "/"

    print(f"[*] Conectando a s3://{bucket}/{base_prefix}")
    print(f"[*] Destino local (sincronizado con Drive): {LOCAL_BACKUP_ROOT}")

    s3 = boto3.client("s3")
    paginator = s3.get_paginator("list_objects_v2")

    objetos_s3 = []
    try:
        for page in paginator.paginate(Bucket=bucket, Prefix=base_prefix):
            for obj in page.get("Contents", []):
                key = obj["Key"]
                # Ignoramos marcadores vacíos de carpeta
                if key.endswith("/"):
                    continue
                objetos_s3.append((key, obj["Size"]))
    except NoCredentialsError:
        print("[X] No se encontraron credenciales de AWS. Verificá tu archivo .env.")
        sys.exit(1)
    except ClientError as e:
        print(f"[X] Error al listar S3: {e}")
        sys.exit(1)

    total_s3_files = len(objetos_s3)
    total_s3_bytes = sum(size for _, size in objetos_s3)
    print(f"[+] Objetos detectados en S3: {total_s3_files:,} archivos ({total_s3_bytes / (1024 * 1024):.2f} MB)\n")

    if total_s3_files == 0:
        print("[!] No se encontraron archivos para descargar.")
        return

    descargados = 0
    omitidos = 0
    errores = []

    for idx, (s3_key, s3_size) in enumerate(objetos_s3, start=1):
        # Construye la ruta respetando exactamente las particiones Hive (retailer_name=..., year=..., etc.)
        partes_relativas = s3_key.lstrip("/").split("/")
        destino_local = LOCAL_BACKUP_ROOT.joinpath(*partes_relativas)
        destino_local.parent.mkdir(parents=True, exist_ok=True)

        # Idempotente: si ya existe con el mismo tamaño exacto, no lo vuelve a bajar
        if destino_local.is_file() and destino_local.stat().st_size == s3_size:
            omitidos += 1
        else:
            try:
                s3.download_file(bucket, s3_key, str(destino_local))
                descargados += 1
            except Exception as e:
                errores.append((s3_key, str(e)))

        if idx % 100 == 0 or idx == total_s3_files:
            print(f" -> Progreso: {idx:,}/{total_s3_files:,} | Descargados: {descargados:,} | Ya existentes: {omitidos:,}")

    # === VERIFICACIÓN FINAL DE INTEGRIDAD (S3 vs DISCO LOCAL) ===
    carpeta_landing_local = LOCAL_BACKUP_ROOT / base_prefix.strip("/")
    archivos_locales = [p for p in carpeta_landing_local.rglob("*") if p.is_file()]
    total_local_files = len(archivos_locales)
    total_local_bytes = sum(p.stat().st_size for p in archivos_locales)

    print("\n================ VERIFICACIÓN DE RESCATE ================")
    print(f"S3    -> {total_s3_files:,} archivos | {total_s3_bytes:,} bytes ({total_s3_bytes / (1024 * 1024):.2f} MB)")
    print(f"Local -> {total_local_files:,} archivos | {total_local_bytes:,} bytes ({total_local_bytes / (1024 * 1024):.2f} MB)")
    print(f"Errores de descarga: {len(errores)}")

    if errores:
        print("\n[X] Archivos con error:")
        for key, err in errores[:10]:
            print(f"   - {key}: {err}")
        sys.exit(1)

    if total_local_files >= total_s3_files and total_local_bytes >= total_s3_bytes:
        print("\n[OK] RESCATE COMPLETADO E ÍNTEGRO. Todas las particiones Hive fueron replicadas en disco.")
    else:
        print("\n[!] ATENCIÓN: Hay diferencia entre S3 y disco local. Volvé a ejecutar el script para completar los faltantes.")


if __name__ == "__main__":
    rescatar_landing_s3()