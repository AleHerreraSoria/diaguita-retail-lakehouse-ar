import asyncio
import json
import random
import re
import unicodedata
from datetime import datetime

import requests
from bs4 import BeautifulSoup


class FravegaScrapper:
    def __init__(self):
        self.headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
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
        if len(set(digitos)) == 1:
            return None
        if len(digitos) == 12:
            digitos = "0" + digitos
        return digitos

    @staticmethod
    def _resolver_ref(obj, apollo_state):
        """Si Apollo normalizó el objeto como {'__ref': '...'}, lo resuelve desde __APOLLO_STATE__."""
        if isinstance(obj, dict) and "__ref" in obj:
            return apollo_state.get(obj["__ref"], {})
        return obj if isinstance(obj, dict) else {}

    @staticmethod
    def _slugify(texto):
        """Convierte cualquier slug o título a ASCII limpio (elimina comillas como 65” y acentos)."""
        texto_norm = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode("ascii")
        return re.sub(r"[^a-zA-Z0-9]+", "-", texto_norm.lower()).strip("-")

    def _construir_link_producto(self, prod, item, sku_code, titulo):
        """
        Construye la ruta canónica /p/{slug_limpio}-{code}/ usando prod['code']
        (el código numérico público de publicación de Frávega).
        """
        raw_slug = item.get("slug") or prod.get("slug") or titulo or ""
        slug_limpio = self._slugify(raw_slug) if isinstance(raw_slug, str) else ""

        if sku_code and sku_code != "N/A" and slug_limpio:
            if slug_limpio.endswith(f"-{sku_code}"):
                return f"https://www.fravega.com/p/{slug_limpio}/"
            return f"https://www.fravega.com/p/{slug_limpio}-{sku_code}/"

        # Respaldo si llegara un link directo explícito
        for fuente in (item, prod):
            for campo in ("href", "url", "permalink", "canonicalUrl"):
                valor = fuente.get(campo)
                if isinstance(valor, str) and "/p/" in valor:
                    return valor if valor.startswith("http") else f"https://www.fravega.com{valor}"

        return ""

    def _extraer_vendedor(self, prod, item, pricing, apollo_state):
        """Extrae seller.commercialName para distinguir Frávega (1P) de vendedores externos (3P)."""
        for cand in (prod.get("seller"), item.get("seller"), pricing.get("seller")):
            if isinstance(cand, str) and cand.strip():
                return cand.strip()
            cand_res = self._resolver_ref(cand, apollo_state)
            for campo in ("commercialName", "name", "sellerName", "fantasyName", "businessName"):
                val = cand_res.get(campo)
                if isinstance(val, str) and val.strip():
                    return val.strip()

        return "Fravega"

    def _extraer_stock(self, prod, item, pricing, apollo_state):
        """
        Evalúa disponibilidad real en Frávega combinando precio positivo,
        item.active, enabledChannels y stock.labels.
        """
        precio_raw = pricing.get("salePrice")
        try:
            precio_num = float(precio_raw) if precio_raw is not None else 0.0
        except (TypeError, ValueError):
            precio_num = 0.0

        if precio_num <= 0:
            return False

        if item.get("active") is False:
            return False

        enabled_channels = prod.get("enabledChannels")
        if isinstance(enabled_channels, list) and len(enabled_channels) == 0:
            return False

        stock_node = self._resolver_ref(prod.get("stock"), apollo_state)
        if isinstance(stock_node, dict):
            labels = stock_node.get("labels")
            if isinstance(labels, list):
                for lbl in labels:
                    if isinstance(lbl, str) and any(
                        k in lbl.upper() for k in ("OUT_OF_STOCK", "NO_STOCK", "UNAVAILABLE", "SOLD_OUT")
                    ):
                        return False

            for campo in ("isAvailable", "available", "inStock", "hasStock"):
                if campo in stock_node and isinstance(stock_node[campo], bool):
                    return stock_node[campo]

        return True

    async def extraer_datos(self, *args):
        url = args[1] if len(args) == 3 else args[0]
        categoria = args[2] if len(args) == 3 else args[1]

        retailer = "fravega"
        print(f"\n[+] Extrayendo __NEXT_DATA__ (Frávega): FRAVEGA | {categoria}")
        productos_capturados = []
        claves_vistas = set()
        separador = "&" if "?" in url else "?"

        for pagina in range(1, 71):
            url_paginada = f"{url}{separador}page={pagina}"
            try:
                res = await asyncio.to_thread(requests.get, url_paginada, headers=self.headers, timeout=15)
                if res.status_code != 200:
                    break

                soup = BeautifulSoup(res.text, "html.parser")
                script = soup.find("script", id="__NEXT_DATA__")
                if not script or not script.string:
                    break

                data = json.loads(script.string)
                apollo_state = data.get("props", {}).get("pageProps", {}).get("__APOLLO_STATE__", {})
                root_query = apollo_state.get("ROOT_QUERY", {})

                encontrado = False
                for key, value in root_query.items():
                    if key.startswith("items(") and isinstance(value, dict) and "results" in value:
                        productos = value["results"]
                        if not productos:
                            break

                        encontrado = True
                        nuevos_en_pagina = 0
                        en_stock_pag = 0
                        vendedores_3p_pag = 0

                        for prod_raw in productos:
                            try:
                                prod = self._resolver_ref(prod_raw, apollo_state)
                                item = self._resolver_ref(prod.get("item"), apollo_state)
                                pricing = self._resolver_ref(prod.get("pricing"), apollo_state)
                                brand_data = self._resolver_ref(item.get("brand"), apollo_state)

                                raw_gtin = item.get("gtin")
                                if isinstance(raw_gtin, (str, int)):
                                    gtin_val = str(raw_gtin).strip()
                                else:
                                    gtin_data = self._resolver_ref(raw_gtin, apollo_state)
                                    gtin_val = gtin_data.get("number")

                                titulo = item.get("title", "N/A")
                                if not titulo or titulo == "N/A":
                                    continue

                                sku_code = str(prod.get("code") or "").strip()
                                gtin = str(gtin_val or "N/A").strip()
                                id_origen = sku_code if sku_code else gtin
                                ean_final = self._normalizar_ean(gtin_val)

                                vendedor = self._extraer_vendedor(prod, item, pricing, apollo_state)
                                clave_dedup = (id_origen, vendedor)

                                if id_origen != "N/A" and clave_dedup in claves_vistas:
                                    continue

                                link_producto = self._construir_link_producto(prod, item, sku_code, titulo)
                                en_stock = self._extraer_stock(prod, item, pricing, apollo_state)

                                claves_vistas.add(clave_dedup)
                                nuevos_en_pagina += 1
                                if en_stock:
                                    en_stock_pag += 1
                                if prod.get("marketplace") is True:
                                    vendedores_3p_pag += 1

                                productos_capturados.append({
                                    "retailer": retailer,
                                    "categoria": categoria,
                                    "id_origen": id_origen,
                                    "titulo": titulo.strip(),
                                    "marca": brand_data.get("name", "N/A"),
                                    "link": link_producto,
                                    "precio_venta": str(pricing.get("salePrice", "N/A")),
                                    "en_stock": en_stock,
                                    "vendedor": vendedor,
                                    "ean": ean_final,
                                    "modelo_origen": None,
                                    "specs_json": None,
                                    "fecha_extraccion": datetime.now().isoformat(),
                                })
                            except Exception:
                                continue

                        if nuevos_en_pagina == 0:
                            print(f" -> Fin real del catálogo. La página {pagina} repite datos anteriores.")
                            encontrado = False
                        else:
                            print(
                                f" -> Pág {pagina}: {nuevos_en_pagina} artículos nuevos "
                                f"({en_stock_pag} en stock | {vendedores_3p_pag} marketplace 3P)."
                            )
                        break

                if not encontrado:
                    break
                await asyncio.sleep(random.uniform(1.0, 2.5))

            except Exception as e:
                print(f" [X] Error en Frávega pág {pagina}: {e}")
                break

        return productos_capturados

    async def start_browser(self):
        return None

    async def close_browser(self):
        pass