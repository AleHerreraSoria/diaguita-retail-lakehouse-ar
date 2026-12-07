import asyncio
import random
import urllib.parse
from datetime import datetime

import requests


class VtexApiScrapper:
    def __init__(self):
        self.headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Accept": "application/json",
        }

    @staticmethod
    def _seleccionar_mejor_oferta(item, retailer_default):
        """
        Recorre los SKUs y sellers del producto en VTEX.
        - Si hay sellers con stock real, devuelve la oferta disponible de menor precio positivo.
        - Si ninguno tiene stock, devuelve la primera oferta encontrada con en_stock=False
          para conservar trazabilidad en la tabla de Cuarentena en Silver.
        """
        ofertas_disponibles = []
        primera_oferta_fallback = None

        for sku in item.get("items") or []:
            for seller in sku.get("sellers") or []:
                offer = seller.get("commertialOffer") or {}
                precio_raw = offer.get("Price")
                cantidad = offer.get("AvailableQuantity") or 0
                is_available = offer.get("IsAvailable")
                is_unlimited = bool(offer.get("IsUnlimited"))
                vendedor = (seller.get("sellerName") or retailer_default).strip()

                try:
                    precio_num = float(precio_raw) if precio_raw is not None else 0.0
                except (TypeError, ValueError):
                    precio_num = 0.0

                tiene_stock = (cantidad > 0) or is_unlimited
                en_stock = (is_available is not False) and tiene_stock

                oferta_actual = {
                    "precio_venta": precio_raw if precio_raw is not None else "N/A",
                    "precio_num": precio_num,
                    "en_stock": en_stock,
                    "vendedor": vendedor,
                }

                if primera_oferta_fallback is None:
                    primera_oferta_fallback = oferta_actual

                if en_stock and precio_num > 0:
                    ofertas_disponibles.append(oferta_actual)

        if ofertas_disponibles:
            return min(ofertas_disponibles, key=lambda x: x["precio_num"])

        if primera_oferta_fallback is not None:
            primera_oferta_fallback["en_stock"] = False
            return primera_oferta_fallback

        return {
            "precio_venta": "N/A",
            "en_stock": False,
            "vendedor": retailer_default,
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

        for pagina in range(1, 1001):  # Límite de 1000 páginas por seguridad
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

                en_stock_pag = 0

                for item in data:
                    titulo = item.get("productName", "N/A")
                    if not titulo or titulo == "N/A":
                        continue

                    oferta = self._seleccionar_mejor_oferta(item, retailer.capitalize())
                    if oferta["en_stock"]:
                        en_stock_pag += 1

                    productos_capturados.append({
                        "retailer": retailer,
                        "categoria": categoria,
                        "id_origen": str(item.get("productReference", "N/A")),
                        "titulo": titulo.strip(),
                        "marca": item.get("brand", "N/A"),
                        "link": item.get("link", ""),
                        "precio_venta": str(oferta["precio_venta"]),
                        "en_stock": oferta["en_stock"],
                        "vendedor": oferta["vendedor"],
                        "fecha_extraccion": datetime.now().isoformat(),
                    })

                print(f" -> Pág {pagina}: {len(data)} artículos capturados ({en_stock_pag} en stock).")

                await asyncio.sleep(random.uniform(1.0, 2.5))  # Retardo anti-bloqueo entre páginas

            except Exception as e:
                print(f" [X] Error crítico en VTEX API para {retailer} pág {pagina}: {e}")
                break

        return productos_capturados

    async def start_browser(self):
        return None

    async def close_browser(self):
        pass