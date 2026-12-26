import asyncio
import json
import os
import requests

from macro_extractor import extraer_y_subir_macro
from scrappers.scrapper_fravega import FravegaScrapper
from scrappers.scrapper_naldo import NaldoScrapper
from scrappers.scrapper_vtex_api import VtexApiScrapper
from utils.s3_uploader import subir_a_s3

DRY_RUN = os.getenv("DRY_RUN", "false").strip().lower() in ("1", "true", "yes")

RUTAS_CETROGAR = [
    {"retailer": "cetrogar", "categoria": "televisores", "url": "https://www.cetrogar.com.ar/tecnologia/tv-y-video/smart-tv"},
    {"retailer": "cetrogar", "categoria": "celulares", "url": "https://www.cetrogar.com.ar/tecnologia/celulares-y-accesorios"},
    {"retailer": "cetrogar", "categoria": "notebooks", "url": "https://www.cetrogar.com.ar/tecnologia/computacion/notebooks"},
    {"retailer": "cetrogar", "categoria": "cocinas", "url": "https://www.cetrogar.com.ar/electrodomesticos/cocinas-y-hornos/cocinas"},
    {"retailer": "cetrogar", "categoria": "heladeras", "url": "https://www.cetrogar.com.ar/electrodomesticos/heladeras-y-freezers"},
    {"retailer": "cetrogar", "categoria": "lavarropas", "url": "https://www.cetrogar.com.ar/electrodomesticos/lavado-y-secado/lavarropas"},
    {"retailer": "cetrogar", "categoria": "aires_acondicionados", "url": "https://www.cetrogar.com.ar/electrodomesticos/climatizacion/aires-acondicionados"},
]

RUTAS_NALDO = [
    {"retailer": "naldo", "categoria": "televisores", "url": "https://www.naldo.com.ar/tv-audio-y-video/televisores"},
    {"retailer": "naldo", "categoria": "celulares", "url": "https://www.naldo.com.ar/celulares/celulares?order=OrderByPriceDESC"},
    {"retailer": "naldo", "categoria": "notebooks", "url": "https://www.naldo.com.ar/tecnologia/informatica/notebook"},
    {"retailer": "naldo", "categoria": "cocinas", "url": "https://www.naldo.com.ar/electrodomesticos/coccion/cocinas"},
    {"retailer": "naldo", "categoria": "heladeras", "url": "https://www.naldo.com.ar/electrodomesticos/refrigeracion/heladeras"},
    {"retailer": "naldo", "categoria": "lavarropas", "url": "https://www.naldo.com.ar/electrodomesticos/lavado/lavarropas"},
    {"retailer": "naldo", "categoria": "aires_acondicionados", "url": "https://www.naldo.com.ar/climatizacion/aires-acondicionados"},
]

RUTAS_FRAVEGA = [
    {"retailer": "fravega", "categoria": "televisores", "url": "https://www.fravega.com/l/tv-y-video/tv/"},
    {"retailer": "fravega", "categoria": "celulares", "url": "https://www.fravega.com/l/celulares/celulares-liberados/"},
    {"retailer": "fravega", "categoria": "notebooks", "url": "https://www.fravega.com/l/informatica/notebooks/"},
    {"retailer": "fravega", "categoria": "cocinas", "url": "https://www.fravega.com/l/cocina/cocinas/"},
    {"retailer": "fravega", "categoria": "heladeras", "url": "https://www.fravega.com/l/heladeras-freezers-y-cavas/heladeras/?tipo-de-heladera=heladeras-con-freezer"},
    {"retailer": "fravega", "categoria": "lavarropas", "url": "https://www.fravega.com/l/lavado/lavarropas/"},
    {"retailer": "fravega", "categoria": "aires_acondicionados", "url": "https://www.fravega.com/l/climatizacion/aire-acondicionado/"},
]

RUTAS_ONCITY = [
    {"retailer": "oncity", "categoria": "televisores", "url": "https://www.oncity.com/audio-tv-y-video/televisores"},
    {"retailer": "oncity", "categoria": "celulares", "url": "https://www.oncity.com/tecnologia/celulares"},
    {"retailer": "oncity", "categoria": "notebooks", "url": "https://www.oncity.com/tecnologia/informatica/notebooks"},
    {"retailer": "oncity", "categoria": "cocinas", "url": "https://www.oncity.com/electrodomesticos/de-cocina/cocinas"},
    {"retailer": "oncity", "categoria": "heladeras", "url": "https://www.oncity.com/electrodomesticos/heladeras-y-freezers/heladeras"},
    {"retailer": "oncity", "categoria": "lavarropas", "url": "https://www.oncity.com/electrodomesticos/lavado-y-secado/lavarropas"},
    {"retailer": "oncity", "categoria": "aires_acondicionados", "url": "https://www.oncity.com/electrodomesticos/Climatizacion/aires-acondicionados"},
]

RUTAS_CARREFOUR = [
    {"retailer": "carrefour", "categoria": "televisores", "url": "https://www.carrefour.com.ar/electro-y-tecnologia/tv-y-soportes/smart-tv"},
    {"retailer": "carrefour", "categoria": "celulares", "url": "https://www.carrefour.com.ar/electro-y-tecnologia/celulares"},
    {"retailer": "carrefour", "categoria": "notebooks", "url": "https://www.carrefour.com.ar/electro-y-tecnologia/informatica-y-gaming/notebooks-y-pc"},
    {"retailer": "carrefour", "categoria": "cocinas", "url": "https://www.carrefour.com.ar/electro-y-tecnologia/cocinas-y-hornos/cocinas"},
    {"retailer": "carrefour", "categoria": "heladeras", "url": "https://www.carrefour.com.ar/electro-y-tecnologia/heladeras-y-freezers/heladeras"},
    {"retailer": "carrefour", "categoria": "lavarropas", "url": "https://www.carrefour.com.ar/electro-y-tecnologia/lavado/lavarropas"},
    {"retailer": "carrefour", "categoria": "aires_acondicionados", "url": "https://www.carrefour.com.ar/electro-y-tecnologia/climatizacion/aires-acondicionados"},
]

RUTAS_MASONLINE = [
    {"retailer": "masonline", "categoria": "televisores", "url": "https://www.masonline.com.ar/electro-y-tecno/tv-y-video/tv-y-accesorios"},
    {"retailer": "masonline", "categoria": "celulares", "url": "https://www.masonline.com.ar/electro-y-tecno/celulares-y-telefonia/celulares"},
    {"retailer": "masonline", "categoria": "notebooks", "url": "https://www.masonline.com.ar/electro-y-tecno/informatica/notebooks"},
    {"retailer": "masonline", "categoria": "cocinas", "url": "https://www.masonline.com.ar/electro-y-tecno/cocinas-hornos-y-extractores/cocinas"},
    {"retailer": "masonline", "categoria": "heladeras", "url": "https://www.masonline.com.ar/electro-y-tecno/heladeras-y-freezers/heladeras"},
    {"retailer": "masonline", "categoria": "lavarropas", "url": "https://www.masonline.com.ar/electro-y-tecno/lavado-de-la-ropa/lavarropas"},
    {"retailer": "masonline", "categoria": "aires_acondicionados", "url": "https://www.masonline.com.ar/electro-y-tecno/climatizacion/aire-acondicionado"},
]


async def ejecutar_modulo(scrapper_class, rutas, nombre_modulo, dry_run=False):
    print(f"\n--- Ejecutando Módulo {nombre_modulo} ---")
    scrapper = scrapper_class()
    totales = {"total": 0, "en_stock": 0, "sin_stock": 0, "errores": 0}
    muestra_impresa = False

    # En DRY_RUN probamos solo la primera categoría de cada módulo para validar rápido
    rutas_a_correr = rutas[:1] if dry_run else rutas

    for ruta in rutas_a_correr:
        try:
            datos = await scrapper.extraer_datos(ruta["url"], ruta["categoria"])
            cant_total = len(datos)
            cant_stock = sum(1 for d in datos if d.get("en_stock") is True)
            cant_sin_stock = cant_total - cant_stock

            totales["total"] += cant_total
            totales["en_stock"] += cant_stock
            totales["sin_stock"] += cant_sin_stock

            if dry_run:
                print(
                    f" [DRY_RUN] {ruta['retailer']} | {ruta['categoria']}: "
                    f"{cant_total} totales ({cant_stock} en stock | {cant_sin_stock} sin stock). Omitiendo S3."
                )
                if datos and not muestra_impresa:
                    print(" [DRY_RUN] Muestra de registro:", json.dumps(datos[0], ensure_ascii=False))
                    muestra_impresa = True
            else:
                subir_a_s3(datos, ruta["retailer"], ruta["categoria"])

        except Exception as e:
            totales["errores"] += 1
            print(f" [X] Error en {ruta['retailer']} | {ruta['categoria']}: {e}. Continuando...")

        await asyncio.sleep(2)

    return totales


def disparar_databricks_job():
    host = os.getenv("DATABRICKS_HOST")
    token = os.getenv("DATABRICKS_TOKEN")
    job_id = os.getenv("DATABRICKS_JOB_ID")

    if not all([host, token, job_id]):
        print(" [!] Faltan variables de Databricks en .env. Saltando disparo de Job.")
        return

    url = f"{host.rstrip('/')}/api/2.1/jobs/run-now"
    headers = {"Authorization": f"Bearer {token}"}

    try:
        res = requests.post(url, headers=headers, json={"job_id": int(job_id)}, timeout=15)
        res.raise_for_status()
        run_id = res.json().get("run_id")
        print(f" [^] Databricks Job {job_id} disparado con éxito! Run ID: {run_id}")
    except Exception as e:
        print(f" [X] Error al disparar Databricks Job: {e}")


async def main():
    modo = "DRY_RUN (solo 1 categoría por cadena, sin S3 ni Databricks)" if DRY_RUN else "PRODUCCIÓN"
    print(f"=== INICIANDO ORQUESTADOR DE EXTRACCIÓN RETAIL [{modo}] ===")

    resumen = {}
    modulos = [
        ("Frávega (Next.js)", FravegaScrapper, RUTAS_FRAVEGA),
        ("Naldo (VTEX API)", VtexApiScrapper, RUTAS_NALDO),
        ("Cetrogar (VTEX API)", VtexApiScrapper, RUTAS_CETROGAR),
        ("OnCity (VTEX API)", VtexApiScrapper, RUTAS_ONCITY),
        ("Carrefour (VTEX API)", VtexApiScrapper, RUTAS_CARREFOUR),
        ("MasOnline (VTEX API)", VtexApiScrapper, RUTAS_MASONLINE),
    ]

    for nombre, clase, rutas in modulos:
        resumen[nombre] = await ejecutar_modulo(clase, rutas, nombre, dry_run=DRY_RUN)

    print("\n=== RESUMEN DE EXTRACCIÓN ===")
    for nombre, stats in resumen.items():
        print(
            f" - {nombre}: {stats['total']} totales | "
            f"{stats['en_stock']} en stock | {stats['sin_stock']} sin stock | "
            f"{stats['errores']} errores"
        )

    if DRY_RUN:
        print("\n[DRY_RUN] Saltando extracción macro y disparo de Databricks Job.")
        return

    try:
        extraer_y_subir_macro()
    except Exception as e:
        print(f" [X] Error en extracción macro: {e}. Continuando con Databricks Job...")

    disparar_databricks_job()


if __name__ == "__main__":
    asyncio.run(main())