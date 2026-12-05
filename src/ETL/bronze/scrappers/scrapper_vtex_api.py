import urllib.parse
import requests
import random
from datetime import datetime
import asyncio

class VtexApiScrapper:
    def __init__(self):
        self.headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Accept": "application/json"
        }

    async def extraer_datos(self, *args):
        url = args[1] if len(args) == 3 else args[0]
        categoria = args[2] if len(args) == 3 else args[1]
        
        parsed_url = urllib.parse.urlparse(url)
        dominio = parsed_url.netloc
        ruta_categoria = parsed_url.path
        retailer = dominio.replace("www.", "").split(".")[0]
        
        print(f"\n[+] Extrayendo VTEX API ({retailer.capitalize()}): {retailer.upper()} | {categoria}")
        productos_capturados = []
        paso = 50
        
        for pagina in range(1, 1001): # Límite de 1000 páginas por seguridad
            _from = (pagina - 1) * paso
            _to = _from + (paso - 1)
            
            api_url = f"https://{dominio}/api/catalog_system/pub/products/search{ruta_categoria}?_from={_from}&_to={_to}"
            
            try:
                res = await asyncio.to_thread(requests.get, api_url, headers=self.headers, timeout=15)
                
                if res.status_code not in (200, 206):
                    print(f" [X] Error HTTP {res.status_code} en la API de {retailer}. Deteniendo categoría.")
                    break
                    
                data = res.json()
                
                # Condición de corte: si la API devuelve una lista vacía, terminamos la categoría
                if not data:
                    print(f" -> Fin del catálogo alcanzado en la página {pagina - 1}.")
                    break
                    
                print(f" -> Pág {pagina}: {len(data)} artículos capturados.")
                
                for item in data:
                    titulo = item.get("productName", "N/A")
                    ofertas = item.get("items", [{}])[0].get("sellers", [{}])
                    precio_venta = ofertas[0].get("commertialOffer", {}).get("Price", "N/A") if ofertas else "N/A"
                        
                    if titulo != "N/A":
                        productos_capturados.append({
                            "retailer": retailer,
                            "categoria": categoria,
                            "id_origen": str(item.get("productReference", "N/A")),
                            "titulo": titulo.strip(),
                            "marca": item.get("brand", "N/A"),
                            "link": item.get("link", ""),
                            "precio_venta": str(precio_venta),
                            "fecha_extraccion": datetime.now().isoformat()
                        })
                        
                await asyncio.sleep(random.uniform(1.0, 2.5)) # Retardo anti-bloqueo entre páginas
                
            except Exception as e:
                print(f" [X] Error crítico en VTEX API para {retailer} pág {pagina}: {e}")
                break
                
        return productos_capturados

    async def start_browser(self): return None
    async def close_browser(self): pass