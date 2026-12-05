import json
import os
from datetime import datetime, timezone
import boto3
import requests

DOLAR_API_URL = "https://dolarapi.com/v1/dolares"
BUCKET_NAME = os.getenv("S3_BUCKET_NAME", "alumno-aherrera-datos")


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

    # Convertimos la lista JSON a formato JSONL (1 línea = 1 cotización) + timestamp de ingesta
    lineas_jsonl = []
    for item in cotizaciones:
        item["fecha_extraccion"] = fecha_extraccion_iso
        lineas_jsonl.append(json.dumps(item, ensure_ascii=False))

    contenido_jsonl = "\n".join(lineas_jsonl)

    # Ruta particionada igual que retail: landing/macro/year=YYYY/month=MM/day=DD/
    s3_key = (
        f"landing/macro/"
        f"year={ahora_utc.year}/"
        f"month={ahora_utc.month:02d}/"
        f"day={ahora_utc.day:02d}/"
        f"dolares_{ahora_utc.strftime('%H%M%S')}.jsonl"
    )

    try:
        s3 = boto3.client("s3")
        s3.put_object(
            Bucket=BUCKET_NAME,
            Key=s3_key,
            Body=contenido_jsonl.encode("utf-8"),
            ContentType="application/x-ndjson",
        )
        print(f" [+] Macro subido a S3: s3://{BUCKET_NAME}/{s3_key} ({len(cotizaciones)} cotizaciones)")
        return True
    except Exception as e:
        print(f" [X] Error al subir macro a S3: {e}")
        return False


if __name__ == "__main__":
    extraer_y_subir_macro()