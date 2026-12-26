import asyncio
import json
import random
import re
import urllib.parse
from datetime import datetime

import requests


# Claves administrativas o comerciales que no aportan a la resolución del producto
_NOISE_EXACT_KEYS = {
    "iva",
    "iii",
    "iil",
    "iin",
    "gross",
    "tax",
    "pagos",
    "seller",
    "origen",
    "incluye",
    "combinalo",
    "fraccionable",
    "saludable",
    "priceperunit",
}

_NOISE_SPEC_KEYWORDS = (
    "envío",
    "envio",
    "formas de pago",
    "matriz de pago",
    "cuotas",
    "financiación",
    "financiacion",
    "impuesto",
    "cantidad maxima",
    "cantidad máxima",
    "cantidad inicial",
    "bultos",
    "garantía",
    "garantia",
    "certificad",
    "certificación",
    "certificacion",
    "gramaje",
    "ec_",
    "status ",
    "estado por",
    "precio cuidado",
    "precio x unidad",
    "huella natural",
    "etiqueta",
    "país código",
    "pais codigo",
    "proveedor",
    "fecha alta",
    "fecha ultima",
    "tarjeta ",
    "surtido",
    "mostrar especificaciones",
    "tipo de tienda",
    "tipo de oferta",
    "ofrecido por",
    "meli_",
    "link marca",
    "preguntas frecuentes",
    "cambios y devoluciones",
    "madre ó relacionado",
    "descripción genexis",
    "descripcion genexis",
    "otras características",
    "otras caracteristicas",
)


class VtexApiScrapper:
    def __init__(self):
        self.headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Accept": "application/json",
        }

    @staticmethod
    def _normalizar_ean(raw_value):
        """Valida y normaliza códigos GTIN/EAN (8 a 14 dígitos). Convierte UPC-12 a EAN-13."""
        if raw_value is None:
            return None
        if isinstance(raw_value, list):
            raw_value = raw_value[0] if raw_value else None
        if raw_value is None:
            return None

        digitos = re.sub(r"\D", "", str(raw_value))
        if len(digitos) not in (8, 12, 13, 14):
            return None
        if len(set(digitos)) == 1:  # Descarta códigos dummy tipo 0000000000000
            return None
        if len(digitos) == 12:
            digitos = "0" + digitos
        return digitos

    @classmethod
    def _extraer_specs_y_modelo(cls, item):
        """Extrae el modelo declarado por origen y un JSON compacto de especificaciones técnicas."""
        all_specs = item.get("allSpecifications") or []
        specs_limpias = {}
        modelo_origen = None
        ean_spec = None

        for key in all_specs:
            key_str = str(key).strip()
            key_lower = key_str.lower()
            val = item.get(key)
            if not val:
                continue

            if isinstance(val, list):
                valores_limpios = [str(v).strip() for v in val if v is not None and str(v).strip()]
                if not valores_limpios:
                    continue
                val_str = " | ".join(valores_limpios)
            else:
                val_str = str(val).strip()
                if not val_str:
                    continue

            if key_lower == "ean" and ean_spec is None:
                ean_spec = cls._normalizar_ean(val_str)
                continue

            if key_lower == "modelo" and modelo_origen is None:
                modelo_origen = val_str

            if (
                key_lower in _NOISE_EXACT_KEYS
                or any(noise in key_lower for noise in _NOISE_SPEC_KEYWORDS)
                or "<" in val_str
                or len(val_str) > 160
            ):
                continue

            specs_limpias[key_str] = val_str

        specs_json = json.dumps(specs_limpias, ensure_ascii=False) if specs_limpias else None
        return modelo_origen, specs_json, ean_spec

    @classmethod
    def _seleccionar_mejor_oferta(cls, item, retailer_default):
        """
        Recorre los SKUs y sellers del producto en VTEX.
        - Si hay sellers con stock real, devuelve la oferta disponible de menor precio positivo + EAN de ese SKU.
        - Si ninguno tiene stock, devuelve la primera oferta encontrada con en_stock=False
          para conservar trazabilidad en la tabla de Cuarentena en Silver.
        """
        ofertas_disponibles = []
        primera_oferta_fallback = None

        for sku in item.get("items") or []:
            sku_ean = cls._normalizar_ean(sku.get("ean"))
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
                    "ean": sku_ean,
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
            "ean": None,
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
                    modelo_origen, specs_json, ean_spec = self._extraer_specs_y_modelo(item)
                    ean_final = oferta["ean"] or ean_spec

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
                        "ean": ean_final,
                        "modelo_origen": modelo_origen,
                        "specs_json": specs_json,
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