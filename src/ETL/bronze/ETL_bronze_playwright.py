import asyncio
import json
import os
import random
from datetime import datetime
import boto3
from botocore.exceptions import NoCredentialsError
from playwright.async_api import async_playwright, TimeoutError as PlaywrightTimeoutError

BUCKET_LANDING = os.getenv("S3_BUCKET_NAME", "alumno-aherrera-datos")
BASE_PREFIX = os.getenv("S3_BASE_PREFIX", "landing")

# -----------------------------------------------------------------------------
# 1. DICCIONARIO UNIVERSAL DE SELECTORES CSS (Por Retailer)
# -----------------------------------------------------------------------------
SELECTORES = {
    # Familia VTEX IO
    "oncity": {
        "tarjeta": "section.vtex-product-summary-2-x-container",
        "titulo": "span.vtex-product-summary-2-x-productBrand, span.vtex-product-summary-2-x-productNameContainer",
        "precio": "span[class*='sellingPrice']",
        "link": "a.vtex-product-summary-2-x-clearLink"
    },
    "carrefour": {
        "tarjeta": "section.vtex-product-summary-2-x-container",
        "titulo": "span.vtex-product-summary-2-x-productBrand",
        "precio": "span[class*='sellingPrice']",
        "link": "a.vtex-product-summary-2-x-clearLink"
    },
    "masonline": {
        "tarjeta": "section.vtex-product-summary-2-x-container",
        "titulo": ".vtex-product-summary-2-x-productBrand",
        "precio": ".valtech-gdn-dynamic-product-1-x-dynamicProductPrice",
        "link": "a.vtex-product-summary-2-x-clearLink"
    },
    "naldo": {
        "tarjeta": "section.vtex-product-summary-2-x-container",
        "titulo": "span.vtex-product-summary-2-x-productBrand",
        "precio": "span.vtex-productPrice-1-x-sellingPriceValue, span.vtex-store-components-3-x-sellingPrice",
        "link": "a.vtex-product-summary-2-x-clearLink"
    },
    # Familia Magento 2 / Custom
    "cetrogar": {
        "tarjeta": ".product-item-info", # Selector más profundo que 'li'
        "titulo": ".product-item-name a",
        "precio": "span.price",
        "link": ".product-item-name a"
    },
    # Ajuste para React Dinámico (Búsqueda parcial de clases)
    "fravega": {
        "tarjeta": "article",
        "titulo": "span[class*='PieceTitle']", 
        "precio": "span[class*='SalePrice']", 
        "link": "a"
    }
}

async def extraer_dom(page, url, retailer, categoria):
    print(f"\n[+] Navegando y renderizando DOM: {retailer.upper()} | {categoria}")
    productos_capturados = []
    
    selectores = SELECTORES.get(retailer)
    if not selectores:
        print(f" [!] Selectores no definidos para {retailer}")
        return []

    try:
        # Navegamos y esperamos a que el DOM inicial cargue
        await page.goto(url, wait_until="domcontentloaded", timeout=60000)
        
        # Esperamos un poco para que los frameworks React/Vue se estabilicen
        # Esto evita el error "Execution context was destroyed"
        try:
            await page.wait_for_load_state("networkidle", timeout=5000)
        except Exception:
            pass # Ignoramos si la red nunca queda 100% idle
            
        await page.wait_for_timeout(3000)
        
        # Scroll suave para forzar el lazy loading de imágenes y precios
        for _ in range(4):
            await page.mouse.wheel(0, 800)
            await page.wait_for_timeout(random.uniform(1000, 2000))

        # ¡CLAVE! Esperamos específicamente a que aparezca al menos una tarjeta antes de usar .all()
        try:
            await page.wait_for_selector(selectores["tarjeta"], state="visible", timeout=15000)
        except PlaywrightTimeoutError:
            print(f" [!] Timeout: No se encontró el selector de tarjetas en la URL (posible redirección o sin stock).")
            return []

        # Pausa de estabilización final antes de interactuar
        await page.wait_for_timeout(2000)

        # Localizamos todas las tarjetas de producto
        tarjetas = await page.locator(selectores["tarjeta"]).all()
        print(f" -> Se encontraron {len(tarjetas)} artículos renderizados.")
        
        for tarjeta in tarjetas:
            try:
                # Extracción segura de elementos
                titulo = await tarjeta.locator(selectores["titulo"]).first.inner_text(timeout=2000)
                
                precio = "N/A"
                if await tarjeta.locator(selectores["precio"]).count() > 0:
                    precio = await tarjeta.locator(selectores["precio"]).first.inner_text()
                    
                link = ""
                if await tarjeta.locator(selectores["link"]).count() > 0:
                    link = await tarjeta.locator(selectores["link"]).first.get_attribute("href")
                    if link and link.startswith("/"):
                        link = f"https://www.{retailer}.com.ar{link}"

                if titulo:
                    productos_capturados.append({
                        "retailer": retailer.lower(),
                        "categoria": categoria,
                        "id_origen": "N/A", # Se generará hash en Databricks
                        "titulo": titulo.strip(),
                        "marca": "N/A",
                        "link": link,
                        "precio_venta": precio.strip(),
                        "fecha_extraccion": datetime.now().isoformat()
                    })
            except Exception as e:
                # Si una tarjeta falla, continuamos con la siguiente
                continue 
                
    except Exception as e:
        print(f" [X] Error crítico al procesar la página: {e}")
        
    return productos_capturados

def subir_a_s3(datos, retailer, categoria):
    if not datos:
        print(f" [-] Sin datos nuevos para {retailer}.")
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
        print(f" [X] Error S3: {e}")

async def main():
# -----------------------------------------------------------------------------
# 2. RUTAS DE EXTRACCIÓN
# -----------------------------------------------------------------------------
    rutas = [
    # ---- NALDO ----
    {"retailer": "naldo", "categoria": "televisores", "url": "https://www.naldo.com.ar/tv-audio-y-video/televisores"},
    {"retailer": "naldo", "categoria": "celulares", "url": "https://www.naldo.com.ar/celulares-y-accesorios/celulares-y-smartphones"},
    {"retailer": "naldo", "categoria": "notebooks", "url": "https://www.naldo.com.ar/informatica/notebooks"},
    {"retailer": "naldo", "categoria": "cocinas", "url": "https://www.naldo.com.ar/electrodomesticos/coccion/cocinas"},
    {"retailer": "naldo", "categoria": "heladeras", "url": "https://www.naldo.com.ar/electrodomesticos/heladeras-y-freezers/heladeras"},
    {"retailer": "naldo", "categoria": "lavarropas", "url": "https://www.naldo.com.ar/electrodomesticos/lavado/lavarropas"},
    {"retailer": "naldo", "categoria": "aires_acondicionados", "url": "https://www.naldo.com.ar/climatizacion/aires-acondicionados"},

    # ---- FRAVEGA ----
    {"retailer": "fravega", "categoria": "televisores", "url": "https://www.fravega.com/l/tv-y-video/tv/"},
    {"retailer": "fravega", "categoria": "celulares", "url": "https://www.fravega.com/l/celulares/celulares-liberados/"},
    {"retailer": "fravega", "categoria": "notebooks", "url": "https://www.fravega.com/l/informatica/notebooks/"},
    {"retailer": "fravega", "categoria": "cocinas", "url": "https://www.fravega.com/l/cocina/cocinas/"},
    {"retailer": "fravega", "categoria": "heladeras", "url": "https://www.fravega.com/l/heladeras-freezers-y-cavas/heladeras/?tipo-de-heladera=heladeras-con-freezer"},
    {"retailer": "fravega", "categoria": "lavarropas", "url": "https://www.fravega.com/l/lavado/lavarropas/"},
    {"retailer": "fravega", "categoria": "aires_acondicionados", "url": "https://www.fravega.com/l/climatizacion/aire-acondicionado/"},

    # ---- CETROGAR ----
    {"retailer": "cetrogar", "categoria": "televisores", "url": "https://www.cetrogar.com.ar/tecnologia/tv-y-video/smart-tv"},
    {"retailer": "cetrogar", "categoria": "celulares", "url": "https://www.cetrogar.com.ar/tecnologia/celulares-accesorios/celulares-liberados"},
    {"retailer": "cetrogar", "categoria": "notebooks", "url": "https://www.cetrogar.com.ar/tecnologia/informatica/notebooks"},
    {"retailer": "cetrogar", "categoria": "cocinas", "url": "https://www.cetrogar.com.ar/electrodomesticos/cocina/cocinas"},
    {"retailer": "cetrogar", "categoria": "heladeras", "url": "https://www.cetrogar.com.ar/electrodomesticos/heladeras-y-freezers/heladeras"},
    {"retailer": "cetrogar", "categoria": "lavarropas", "url": "https://www.cetrogar.com.ar/electrodomesticos/lavado/lavarropas"},
    {"retailer": "cetrogar", "categoria": "aires_acondicionados", "url": "https://www.cetrogar.com.ar/electrodomesticos/climatizacion/aires-acondicionados"},

    # ---- ONCITY ----
    {"retailer": "oncity", "categoria": "televisores", "url": "https://www.oncity.com/audio-tv-y-video/televisores"},
    {"retailer": "oncity", "categoria": "celulares", "url": "https://www.oncity.com/tecnologia/celulares"},
    {"retailer": "oncity", "categoria": "notebooks", "url": "https://www.oncity.com/tecnologia/informatica/notebooks"},
    {"retailer": "oncity", "categoria": "cocinas", "url": "https://www.oncity.com/electrodomesticos/de-cocina/cocinas"},
    {"retailer": "oncity", "categoria": "heladeras", "url": "https://www.oncity.com/electrodomesticos/heladeras-y-freezers/heladeras"},
    {"retailer": "oncity", "categoria": "lavarropas", "url": "https://www.oncity.com/electrodomesticos/lavado-y-secado/lavarropas"},
    {"retailer": "oncity", "categoria": "aires_acondicionados", "url": "https://www.oncity.com/electrodomesticos/Climatizacion/aires-acondicionados"},

    # ---- CARREFOUR ----
    {"retailer": "carrefour", "categoria": "televisores", "url": "https://www.carrefour.com.ar/electro-y-tecnologia/tv-y-soportes/smart-tv"},
    {"retailer": "carrefour", "categoria": "celulares", "url": "https://www.carrefour.com.ar/electro-y-tecnologia/celulares"},
    {"retailer": "carrefour", "categoria": "notebooks", "url": "https://www.carrefour.com.ar/electro-y-tecnologia/informatica-y-gaming/notebooks-y-pc"},
    {"retailer": "carrefour", "categoria": "cocinas", "url": "https://www.carrefour.com.ar/electro-y-tecnologia/cocinas-y-hornos/cocinas"},
    {"retailer": "carrefour", "categoria": "heladeras", "url": "https://www.carrefour.com.ar/electro-y-tecnologia/heladeras-y-freezers/heladeras"},
    {"retailer": "carrefour", "categoria": "lavarropas", "url": "https://www.carrefour.com.ar/electro-y-tecnologia/lavado/lavarropas"},
    {"retailer": "carrefour", "categoria": "aires_acondicionados", "url": "https://www.carrefour.com.ar/electro-y-tecnologia/climatizacion/aires-acondicionados"},

    # ---- MASONLINE ----
    {"retailer": "masonline", "categoria": "televisores", "url": "https://www.masonline.com.ar/electro-y-tecno/tv-y-video/tv-y-accesorios"},
    {"retailer": "masonline", "categoria": "celulares", "url": "https://www.masonline.com.ar/electro-y-tecno/celulares-y-telefonia/celulares"},
    {"retailer": "masonline", "categoria": "cocinas", "url": "https://www.masonline.com.ar/electro-y-tecno/cocinas-hornos-y-extractores/cocinas"},
    {"retailer": "masonline", "categoria": "heladeras", "url": "https://www.masonline.com.ar/electro-y-tecno/heladeras-y-freezers/heladeras"},
    {"retailer": "masonline", "categoria": "lavarropas", "url": "https://www.masonline.com.ar/electro-y-tecno/lavado-de-la-ropa/lavarropas"},
    {"retailer": "masonline", "categoria": "aires_acondicionados", "url": "https://www.masonline.com.ar/electro-y-tecno/climatizacion/aire-acondicionado"}
    ]
    
    print("Levantando motor Playwright (DOM Extraction)...")
    async with async_playwright() as p:
        # Añadidos argumentos para ser aún más indetectables (muy útil para Cetrogar)
        browser = await p.chromium.launch(
            headless=True, 
            args=[
                "--disable-blink-features=AutomationControlled",
                "--no-sandbox",
                "--disable-setuid-sandbox"
            ]
        )
        context = await browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            viewport={"width": 1366, "height": 768}
        )
        page = await context.new_page()
        
        for ruta in rutas:
            datos = await extraer_dom(page, ruta["url"], ruta["retailer"], ruta["categoria"])
            subir_a_s3(datos, ruta["retailer"], ruta["categoria"])
            await asyncio.sleep(random.uniform(2.0, 4.0))
            
        await browser.close()

if __name__ == "__main__":
    asyncio.run(main())