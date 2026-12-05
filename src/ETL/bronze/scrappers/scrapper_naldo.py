import json
import requests
import random
from bs4 import BeautifulSoup
from datetime import datetime
import asyncio

class NaldoScrapper:
    def __init__(self):
        self.headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/114.0.0.0 Safari/537.36"}

    async def extraer_datos(self, *args):
        url = args[1] if len(args) == 3 else args[0]
        categoria = args[2] if len(args) == 3 else args[1]
        
        retailer = "naldo"
        print(f"\n[+] Extrayendo JSON-LD (Naldo): NALDO | {categoria}")
        productos_capturados = []
        skus_vistos = set()
        separador = "&" if "?" in url else "?"
        
        for pagina in range(1, 71):
            url_paginada = f"{url}{separador}page={pagina}"
            try:
                res = await asyncio.to_thread(requests.get, url_paginada, headers=self.headers, timeout=15)
                if res.status_code != 200: break
                    
                soup = BeautifulSoup(res.text, "html.parser")
                scripts_ld = soup.find_all("script", type="application/ld+json")
                
                encontrado = False
                for script in scripts_ld:
                    if script.string:
                        try:
                            data = json.loads(script.string)
                            if isinstance(data, dict) and data.get("@type") == "ItemList":
                                items = data.get("itemListElement", [])
                                if not items: break
                                    
                                encontrado = True
                                nuevos_en_pagina = 0
                                
                                for element in items:
                                    item = element.get("item", {})
                                    sku = str(item.get("sku", "N/A"))
                                    
                                    if sku in skus_vistos and sku != "N/A":
                                        continue
                                        
                                    titulo = item.get("name", "N/A")
                                    if titulo != "N/A":
                                        skus_vistos.add(sku)
                                        nuevos_en_pagina += 1
                                        productos_capturados.append({
                                            "retailer": retailer,
                                            "categoria": categoria,
                                            "id_origen": sku,
                                            "titulo": titulo.strip(),
                                            "marca": item.get("brand", {}).get("name", "N/A"),
                                            "link": item.get("@id", url),
                                            "precio_venta": str(item.get("offers", {}).get("lowPrice", "N/A")),
                                            "fecha_extraccion": datetime.now().isoformat()
                                        })
                                        
                                if nuevos_en_pagina == 0:
                                    print(f" -> Fin real del catálogo. La página {pagina} repite datos anteriores.")
                                    encontrado = False
                                else:
                                    print(f" -> Pág {pagina}: {nuevos_en_pagina} artículos nuevos capturados.")
                                break # Salimos del iterador de scripts
                        except json.JSONDecodeError:
                            continue
                
                if not encontrado: break
                await asyncio.sleep(random.uniform(1.0, 2.5))
                
            except Exception as e:
                print(f" [X] Error en Naldo pág {pagina}: {e}")
                break
                
        return productos_capturados

    async def start_browser(self): return None
    async def close_browser(self): pass