import urllib.parse
import json
import requests
import random
from datetime import datetime
import asyncio

class CetrogarScrapper:
    def __init__(self):
        # Base headers. Inyectaremos el Referer dinámicamente.
        self.base_headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Accept": "*/*",
            "Origin": "https://www.cetrogar.com.ar"
        }

    async def extraer_datos(self, *args):
        url = args[1] if len(args) == 3 else args[0]
        categoria = args[2] if len(args) == 3 else args[1]
        
        retailer = "cetrogar"
        print(f"\n[+] Consultando API Dinámica (Cetrogar): CETROGAR | {categoria}")
        productos_capturados = []
        
        headers = self.base_headers.copy()
        headers["Referer"] = url
        
        # 1. Parseamos tu URL mágica para robarle los filtros exactos
        parsed_url = urllib.parse.urlparse(url)
        qs = urllib.parse.parse_qs(parsed_url.query)
        
        selected_facets = []
        if 'facets' in qs:
            facet_keys = qs['facets'][0].split(',')
            for key in facet_keys:
                if key in qs:
                    selected_facets.append({"key": key, "value": qs[key][0]})
                    
        selected_facets.extend([
            {"key": "channel", "value": "{\"salesChannel\":\"1\",\"regionId\":\"\"}"},
            {"key": "locale", "value": "es-AR"}
        ])
        
        if 'productClusterIds' in qs:
            op_name = "ClientManyProductsQueryWithSearchId"
            op_hash = "36acf3be0f94c31250cafafe19125115775e0ce7"
            sort_val = qs.get('sort', ['orders_desc'])[0]
        else:
            op_name = "ClientProductGalleryQuery"
            op_hash = "bfc40da32b60f9404a4adb96b0856e3fbb04b076"
            sort_val = qs.get('sort', ['score_desc'])[0]
            
        graphql_url = "https://www.cetrogar.com.ar/api/graphql"
        skus_vistos = set()
        
        # 2. Paginamos la API (trae 20 productos EXACTOS como hace el front)
        for pagina in range(1, 71):
            variables = {
                "first": 20,
                "after": str((pagina - 1) * 20),
                "sort": sort_val,
                "term": qs.get('term', [''])[0],
                "selectedFacets": selected_facets,
                "sponsoredCount": 3
            }
            
            params = {
                "operationName": op_name,
                "operationHash": op_hash,
                # EL SECRETO: separators elimina los espacios en blanco para que el hash encaje perfecto
                "variables": json.dumps(variables, separators=(',', ':'))
            }
            
            try:
                res = await asyncio.to_thread(requests.get, graphql_url, headers=headers, params=params, timeout=15)
                if res.status_code != 200: break
                    
                data = res.json()
                edges = data.get("data", {}).get("search", {}).get("products", {}).get("edges", [])
                
                if not edges:
                    print(f" -> Fin real del catálogo. La página {pagina} no devolvió datos.")
                    break
                    
                nuevos_en_pagina = 0
                for edge in edges:
                    node = edge.get("node", {})
                    sku = str(node.get("sku", node.get("gtin", "N/A")))
                    
                    if sku in skus_vistos and sku != "N/A":
                        continue
                        
                    titulo = node.get("name", "N/A")
                    if titulo != "N/A":
                        skus_vistos.add(sku)
                        nuevos_en_pagina += 1
                        
                        precio_raw = "N/A"
                        offers = node.get("offers", {})
                        if offers.get("lowPrice") is not None:
                            precio_raw = str(offers.get("lowPrice"))
                        elif offers.get("offers"):
                            precio_raw = str(offers.get("offers")[0].get("price", "N/A"))
                            
                        slug = node.get('slug', '')
                        link = f"https://www.cetrogar.com.ar/{slug}/p" if slug else url
                        
                        productos_capturados.append({
                            "retailer": retailer,
                            "categoria": categoria,
                            "id_origen": sku,
                            "titulo": titulo.strip(),
                            "marca": node.get("brand", {}).get("name", "N/A"),
                            "link": link,
                            "precio_venta": precio_raw,
                            "fecha_extraccion": datetime.now().isoformat()
                        })
                        
                if nuevos_en_pagina == 0:
                    print(f" -> Fin real del catálogo. La página {pagina} repite datos anteriores.")
                    break
                else:
                    print(f" -> Pág {pagina}: {nuevos_en_pagina} artículos capturados.")
                    
                await asyncio.sleep(random.uniform(1.0, 2.0))
                
            except Exception as e:
                print(f" [X] Error en Cetrogar API pág {pagina}: {e}")
                break
                
        return productos_capturados

    async def start_browser(self): return None
    async def close_browser(self): pass