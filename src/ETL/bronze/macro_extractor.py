from datetime import datetime, timezone
import requests
from utils.s3_uploader import guardar_jsonl_dual

DOLAR_API_URL = "https://dolarapi.com/v1/dolares"


def extraer_y_subir_macro():
    print(" [*] Consultando DolarAPI (cotizaciones USD)...")
    try:
        res = requests.get(DOLAR_API_URL, timeout=15)
        res.raise_for_status()
        cotizaciones = res.json()
    except Exception as e:
        print(f" [X] Error al consultar DolarAPI: {e}")
        return False

    ahora_utc = datetime.now(timezone.utc)
    fecha_extraccion_iso = ahora_utc.isoformat()

    for item in cotizaciones:
        item["fecha_extraccion"] = fecha_extraccion_iso

    rel_subpath = (
        f"macro/"
        f"year={ahora_utc.year}/"
        f"month={ahora_utc.month:02d}/"
        f"day={ahora_utc.day:02d}"
    )
    nombre_archivo = f"dolares_{ahora_utc.strftime('%H%M%S')}.jsonl"

    try:
        destino_local, remote_path = guardar_jsonl_dual(
            cotizaciones, rel_subpath, nombre_archivo
        )
        print(
            f" [+] Macro guardado (Drive + Volume): {remote_path} "
            f"({len(cotizaciones)} cotizaciones) | Backup: {destino_local}"
        )
        return True
    except Exception as e:
        print(f" [X] Error al guardar macro (Drive + Volume): {e}")
        return False


if __name__ == "__main__":
    extraer_y_subir_macro()