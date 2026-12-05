import json
import requests
import random
from bs4 import BeautifulSoup
from datetime import datetime
import asyncio

class FravegaScrapper:
    def __init__(self):
        self.headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/114.0.0.0 Safari/537.36"}

    async def extraer_datos(self, *args):
        url = args[1] if len(args) == 3 else args[0]
        categoria = args[2] if len(args) == 3 else args[1]
        
        retailer = "fravega"
        print(f"\n[+] Extrayendo __NEXT_DATA__ (Frávega): FRAVEGA | {categoria}")
        productos_capturados = []
        skus_vistos = set()
        separador = "&" if "?" in url else "?"
        
        for pagina in range(1, 71):
            url_paginada = f"{url}{separador}page={pagina}"
            try:
                res = await asyncio.to_thread(requests.get, url_paginada, headers=self.headers, timeout=15)
                if res.status_code != 200: break
                    
                soup = BeautifulSoup(res.text, "html.parser")
                script = soup.find("script", id="__NEXT_DATA__")
                if not script: break
                    
                data = json.loads(script.string)
                root_query = data.get("props", {}).get("pageProps", {}).get("__APOLLO_STATE__", {}).get("ROOT_QUERY", {})
                
                encontrado = False
                for key, value in root_query.items():
                    if key.startswith("items(") and isinstance(value, dict) and "results" in value:
                        productos = value["results"]
                        if not productos: break
                            
                        encontrado = True
                        nuevos_en_pagina = 0
                        
                        for prod in productos:
                            try:
                                item = prod.get("item") or {}
                                gtin_data = item.get("gtin") or {}
                                sku = str(gtin_data.get("number", "N/A"))
                                
                                if sku in skus_vistos and sku != "N/A":
                                    continue
                                    
                                titulo = item.get("title", "N/A")
                                if titulo != "N/A":
                                    skus_vistos.add(sku)
                                    nuevos_en_pagina += 1
                                    pricing = prod.get("pricing") or {}
                                    brand_data = item.get("brand") or {}
                                    link_parcial = item.get("href", "")
                                    
                                    productos_capturados.append({
                                        "retailer": retailer,
                                        "categoria": categoria,
                                        "id_origen": sku,
                                        "titulo": titulo.strip(),
                                        "marca": brand_data.get("name", "N/A"),
                                        "link": f"https://www.fravega.com{link_parcial}" if link_parcial else url,
                                        "precio_venta": str(pricing.get("salePrice", "N/A")),
                                        "fecha_extraccion": datetime.now().isoformat()
                                    })
                            except Exception:
                                continue
                                
                        if nuevos_en_pagina == 0:
                            print(f" -> Fin real del catálogo. La página {pagina} repite datos anteriores.")
                            encontrado = False # Forzamos la salida del bucle general
                        else:
                            print(f" -> Pág {pagina}: {nuevos_en_pagina} artículos nuevos capturados.")
                        break # Salimos del iterador de ROOT_QUERY
                
                if not encontrado: break
                await asyncio.sleep(random.uniform(1.0, 2.5))

            except Exception as e:
                print(f" [X] Error en Frávega pág {pagina}: {e}")
                break
                
        return productos_capturados

    async def start_browser(self): return None
    async def close_browser(self): pass