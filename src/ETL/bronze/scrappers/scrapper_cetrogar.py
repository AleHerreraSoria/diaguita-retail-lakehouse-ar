import asyncio
import json
import random
import urllib.parse
from datetime import datetime

import requests


class CetrogarScrapper:
    def __init__(self):
        # Base headers. Inyectaremos el Referer dinámicamente.
        self.base_headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Accept": "*/*",
            "Origin": "https://www.cetrogar.com.ar",
        }

    @staticmethod
    def _parsear_disponibilidad(availability_raw):
        if not isinstance(availability_raw, str) or not availability_raw.strip():
            return None

        estado = availability_raw.strip().rsplit("/", 1)[-1].lower()
        sin_stock = {"outofstock", "soldout", "discontinued", "backorder", "out_of_stock", "unavailable"}
        con_stock = {"instock", "limitedavailability", "onlineonly", "instoreonly", "in_stock", "available"}

        if estado in sin_stock:
            return False
        if estado in con_stock:
            return True
        return None

    @staticmethod
    def _a_float(valor):
        try:
            return float(valor) if valor is not None else 0.0
        except (TypeError, ValueError):
            return 0.0

    @staticmethod
    def _extraer_vendedor(oferta, default="Cetrogar"):
        seller = (oferta or {}).get("seller")
        if isinstance(seller, dict):
            for campo in ("name", "sellerName"):
                val = seller.get(campo)
                if isinstance(val, str) and val.strip():
                    return val.strip()
            ident = seller.get("identifier")
            if isinstance(ident, str) and ident.strip():
                return default if ident.strip() == "1" else ident.strip()
        elif isinstance(seller, str) and seller.strip():
            return default if seller.strip() == "1" else seller.strip()
        return default

    def _extraer_mejor_oferta(self, node):
        offers_node = node.get("offers") or {}
        if not isinstance(offers_node, dict):
            return {"precio_venta": "N/A", "en_stock": False, "vendedor": "Cetrogar"}

        low_price = offers_node.get("lowPrice")
        offer_count = offers_node.get("offerCount")
        sin_ofertas_activas = isinstance(offer_count, (int, float)) and offer_count <= 0
        sub_ofertas = [o for o in (offers_node.get("offers") or []) if isinstance(o, dict)]

        ofertas_disponibles = []
        primera_fallback = None

        for oferta in sub_ofertas:
            precio_raw = oferta.get("price") if oferta.get("price") is not None else low_price
            precio_num = self._a_float(precio_raw)
            avail = self._parsear_disponibilidad(oferta.get("availability"))
            qty = oferta.get("quantity")
            tiene_qty = True if qty is None else (isinstance(qty, (int, float)) and qty > 0)
            vendedor = self._extraer_vendedor(oferta)

            en_stock = (
                (precio_num > 0)
                and (not sin_ofertas_activas)
                and tiene_qty
                and (avail is not False)
            )

            registro = {
                "precio_venta": precio_raw if precio_raw is not None else "N/A",
                "precio_num": precio_num,
                "en_stock": en_stock,
                "vendedor": vendedor,
            }

            if primera_fallback is None:
                primera_fallback = registro

            if en_stock:
                ofertas_disponibles.append(registro)

        if ofertas_disponibles:
            return min(ofertas_disponibles, key=lambda x: x["precio_num"])

        if primera_fallback is not None:
            primera_fallback["en_stock"] = False
            return primera_fallback

        precio_num = self._a_float(low_price)
        avail_parent = self._parsear_disponibilidad(offers_node.get("availability"))
        en_stock_parent = (precio_num > 0) and (not sin_ofertas_activas) and (avail_parent is not False)

        return {
            "precio_venta": low_price if low_price is not None else "N/A",
            "en_stock": en_stock_parent,
            "vendedor": "Cetrogar",
        }

    @staticmethod
    def _extraer_marca(node):
        brand = node.get("brand")
        if isinstance(brand, dict):
            return (brand.get("name") or "N/A").strip()
        if isinstance(brand, str) and brand.strip():
            return brand.strip()
        return "N/A"

    @staticmethod
    def _construir_link(node):
        slug = (node.get("slug") or "").strip().strip("/")
        if not slug:
            return ""
        if slug.endswith("/p"):
            return f"https://www.cetrogar.com.ar/{slug}"
        return f"https://www.cetrogar.com.ar/{slug}/p"

    async def extraer_datos(self, *args):
        url = args[1] if len(args) == 3 else args[0]
        categoria = args[2] if len(args) == 3 else args[1]

        retailer = "cetrogar"
        print(f"\n[+] Consultando API Dinámica (Cetrogar): CETROGAR | {categoria}")
        productos_capturados = []

        headers = self.base_headers.copy()
        headers["Referer"] = url

        # 1. Parseamos la URL para replicar los filtros exactos
        parsed_url = urllib.parse.urlparse(url)
        qs = urllib.parse.parse_qs(parsed_url.query)

        selected_facets = []
        if "facets" in qs:
            facet_keys = qs["facets"][0].split(",")
            for key in facet_keys:
                if key in qs:
                    selected_facets.append({"key": key, "value": qs[key][0]})

        selected_facets.extend([
            {"key": "channel", "value": '{"salesChannel":"1","regionId":""}'},
            {"key": "locale", "value": "es-AR"},
        ])

        if "productClusterIds" in qs:
            op_name = "ClientManyProductsQueryWithSearchId"
            op_hash = "36acf3be0f94c31250cafafe19125115775e0ce7"
            sort_val = qs.get("sort", ["orders_desc"])[0]
        else:
            op_name = "ClientProductGalleryQuery"
            op_hash = "bfc40da32b60f9404a4adb96b0856e3fbb04b076"
            sort_val = qs.get("sort", ["score_desc"])[0]

        graphql_url = "https://www.cetrogar.com.ar/api/graphql"
        skus_vistos = set()

        # 2. Paginamos la API (20 productos por página igual que el front)
        for pagina in range(1, 71):
            variables = {
                "first": 20,
                "after": str((pagina - 1) * 20),
                "sort": sort_val,
                "term": qs.get("term", [""])[0],
                "selectedFacets": selected_facets,
                "sponsoredCount": 3,
            }

            params = {
                "operationName": op_name,
                "operationHash": op_hash,
                "variables": json.dumps(variables, separators=(",", ":")),
            }

            try:
                res = await asyncio.to_thread(requests.get, graphql_url, headers=headers, params=params, timeout=15)
                if res.status_code != 200:
                    print(f" [X] Error HTTP {res.status_code} en Cetrogar pág {pagina}.")
                    break

                data = res.json()
                edges = data.get("data", {}).get("search", {}).get("products", {}).get("edges", [])

                if not edges:
                    print(f" -> Fin real del catálogo. La página {pagina} no devolvió datos.")
                    break

                nuevos_en_pagina = 0
                en_stock_pag = 0

                for edge in edges:
                    node = edge.get("node") or {}
                    sku = str(node.get("sku") or node.get("gtin") or "N/A").strip()

                    if sku in skus_vistos and sku != "N/A":
                        continue

                    titulo = node.get("name", "N/A")
                    if not titulo or titulo == "N/A":
                        continue

                    oferta = self._extraer_mejor_oferta(node)
                    skus_vistos.add(sku)
                    nuevos_en_pagina += 1
                    if oferta["en_stock"]:
                        en_stock_pag += 1

                    productos_capturados.append({
                        "retailer": retailer,
                        "categoria": categoria,
                        "id_origen": sku,
                        "titulo": titulo.strip(),
                        "marca": self._extraer_marca(node),
                        "link": self._construir_link(node),
                        "precio_venta": str(oferta["precio_venta"]),
                        "en_stock": oferta["en_stock"],
                        "vendedor": oferta["vendedor"],
                        "fecha_extraccion": datetime.now().isoformat(),
                    })

                if nuevos_en_pagina == 0:
                    print(f" -> Fin real del catálogo. La página {pagina} repite datos anteriores.")
                    break

                print(f" -> Pág {pagina}: {nuevos_en_pagina} artículos capturados ({en_stock_pag} en stock).")
                await asyncio.sleep(random.uniform(1.0, 2.0))

            except Exception as e:
                print(f" [X] Error en Cetrogar API pág {pagina}: {e}")
                break

        return productos_capturados

    async def start_browser(self):
        return None

    async def close_browser(self):
        pass