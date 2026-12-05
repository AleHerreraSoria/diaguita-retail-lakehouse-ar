import json
import os
from datetime import datetime
import boto3

BUCKET_LANDING = os.getenv("S3_BUCKET_NAME", "alumno-aherrera-datos")
BASE_PREFIX = os.getenv("S3_BASE_PREFIX", "landing")

def subir_a_s3(datos, retailer, categoria):
    if not datos:
        print(f" [-] Sin datos nuevos para {retailer} | {categoria}.")
        return

    hoy = datetime.now()
    year, month, day = hoy.strftime("%Y"), hoy.strftime("%m"), hoy.strftime("%d")
    s3_prefix = f"{BASE_PREFIX}/retail/retailer_name={retailer}/category={categoria}/year={year}/month={month}/day={day}"
    nombre_archivo = f"{retailer}_{categoria}_bronze.jsonl"
    
    with open(nombre_archivo, "w", encoding="utf-8") as f:
        for row in datos:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
            
    try:
        s3_client = boto3.client('s3')
        s3_key = f"{s3_prefix}/{nombre_archivo}"
        s3_client.upload_file(nombre_archivo, BUCKET_LANDING, s3_key, ExtraArgs={'ContentType': 'application/jsonl'})
        print(f" [^] Éxito S3: s3://{BUCKET_LANDING}/{s3_key} | {len(datos)} productos.")
        os.remove(nombre_archivo)
    except Exception as e:
        print(f" [X] Error S3 al subir {retailer} {categoria}: {e}")