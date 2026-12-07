import asyncio
import json
import random
from datetime import datetime

import requests
from bs4 import BeautifulSoup


class NaldoScrapper:
    def __init__(self):
        self.headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        }

    @staticmethod
    def _parsear_disponibilidad(availability_raw):
        """
        Interpreta URLs o valores de Schema.org ItemAvailability.
        Devuelve True (disponible), False (sin stock) o None (no especificado).
        """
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
    def _extraer_vendedor(nodo_oferta, default="Naldo"):
        seller = (nodo_oferta or {}).get("seller")
        if isinstance(seller, dict):
            nombre = seller.get("name")
            if isinstance(nombre, str) and nombre.strip():
                return nombre.strip()
        elif isinstance(seller, str) and seller.strip():
            return seller.strip()
        return default

    @staticmethod
    def _a_float(valor):
        try:
            return float(valor) if valor is not None else 0.0
        except (TypeError, ValueError):
            return 0.0

    def _extraer_mejor_oferta(self, item):
        """
        Resuelve tanto Offer simple como AggregateOffer (con o sin lista anidada 'offers').
        Prioriza la oferta disponible con menor precio positivo; si no hay stock,
        conserva el registro con en_stock=False para la tabla de Cuarentena en Silver.
        """
        offers_node = item.get("offers")
        if not offers_node:
            return {"precio_venta": "N/A", "en_stock": False, "vendedor": "Naldo"}

        parent_dict = offers_node if isinstance(offers_node, dict) else {}
        parent_avail = self._parsear_disponibilidad(parent_dict.get("availability"))
        parent_vendedor = self._extraer_vendedor(parent_dict, default="Naldo")
        parent_low_price = parent_dict.get("lowPrice") if parent_dict.get("lowPrice") is not None else parent_dict.get("price")
        offer_count = parent_dict.get("offerCount")

        sub_ofertas = []
        if isinstance(offers_node, list):
            sub_ofertas = [o for o in offers_node if isinstance(o, dict)]
        elif isinstance(offers_node, dict):
            nested = offers_node.get("offers")
            if isinstance(nested, list):
                sub_ofertas = [o for o in nested if isinstance(o, dict)]
            elif isinstance(nested, dict):
                sub_ofertas = [nested]
            else:
                sub_ofertas = [offers_node]

        ofertas_disponibles = []
        primera_fallback = None

        for oferta in sub_ofertas:
            precio_raw = oferta.get("price")
            if precio_raw is None:
                precio_raw = oferta.get("lowPrice") if oferta.get("lowPrice") is not None else parent_low_price

            precio_num = self._a_float(precio_raw)
            vendedor = self._extraer_vendedor(oferta, default=parent_vendedor)
            avail = self._parsear_disponibilidad(oferta.get("availability"))
            if avail is None:
                avail = parent_avail

            sin_ofertas_activas = isinstance(offer_count, (int, float)) and offer_count <= 0
            en_stock = (precio_num > 0) and (not sin_ofertas_activas) and (avail is not False)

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

        return {"precio_venta": "N/A", "en_stock": False, "vendedor": parent_vendedor}

    @staticmethod
    def _extraer_marca(item):
        brand = item.get("brand")
        if isinstance(brand, dict):
            return (brand.get("name") or "N/A").strip()
        if isinstance(brand, str) and brand.strip():
            return brand.strip()
        return "N/A"

    @staticmethod
    def _extraer_link(item):
        link = item.get("@id") or item.get("url") or ""
        if not isinstance(link, str):
            return ""
        link = link.strip()
        if link.startswith("/"):
            return f"https://www.naldo.com.ar{link}"
        return link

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
                if res.status_code != 200:
                    break

                soup = BeautifulSoup(res.text, "html.parser")
                scripts_ld = soup.find_all("script", type="application/ld+json")

                encontrado = False
                for script in scripts_ld:
                    if script.string:
                        try:
                            data = json.loads(script.string)
                            if isinstance(data, dict) and data.get("@type") == "ItemList":
                                items = data.get("itemListElement", [])
                                if not items:
                                    break

                                encontrado = True
                                nuevos_en_pagina = 0
                                en_stock_pag = 0

                                for element in items:
                                    item = element.get("item") or {}
                                    sku = str(item.get("sku", "N/A")).strip()

                                    if sku in skus_vistos and sku != "N/A":
                                        continue

                                    titulo = item.get("name", "N/A")
                                    if not titulo or titulo == "N/A":
                                        continue

                                    oferta = self._extraer_mejor_oferta(item)
                                    skus_vistos.add(sku)
                                    nuevos_en_pagina += 1
                                    if oferta["en_stock"]:
                                        en_stock_pag += 1

                                    productos_capturados.append({
                                        "retailer": retailer,
                                        "categoria": categoria,
                                        "id_origen": sku,
                                        "titulo": titulo.strip(),
                                        "marca": self._extraer_marca(item),
                                        "link": self._extraer_link(item),
                                        "precio_venta": str(oferta["precio_venta"]),
                                        "en_stock": oferta["en_stock"],
                                        "vendedor": oferta["vendedor"],
                                        "fecha_extraccion": datetime.now().isoformat(),
                                    })

                                if nuevos_en_pagina == 0:
                                    print(f" -> Fin real del catálogo. La página {pagina} repite datos anteriores.")
                                    encontrado = False
                                else:
                                    print(
                                        f" -> Pág {pagina}: {nuevos_en_pagina} artículos nuevos capturados "
                                        f"({en_stock_pag} en stock)."
                                    )
                                break
                        except json.JSONDecodeError:
                            continue

                if not encontrado:
                    break
                await asyncio.sleep(random.uniform(1.0, 2.5))

            except Exception as e:
                print(f" [X] Error en Naldo pág {pagina}: {e}")
                break

        return productos_capturados

    async def start_browser(self):
        return None

    async def close_browser(self):
        pass