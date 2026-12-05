# 🛒 Diaguita Retail — End-to-End Price & Market Intelligence Lakehouse

[![Python](https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)](https://www.docker.com/)
[![AWS S3](https://img.shields.io/badge/AWS-S3_Landing_Zone-569A31?logo=amazons3&logoColor=white)](https://aws.amazon.com/s3/)
[![Databricks](https://img.shields.io/badge/Databricks-Unity_Catalog_%26_Delta_Lake-FF3621?logo=databricks&logoColor=white)](https://www.databricks.com/)
[![SQL](https://img.shields.io/badge/Serverless_SQL-AI%2FBI_Dashboard-0078D4?logo=databricks&logoColor=white)](https://www.databricks.com/)

Plataforma **Data Lakehouse End-to-End** diseñada para monitorear diariamente la dispersión de precios, el surtido comercial y la dinámica cambiaria en el mercado retail argentino. A partir de una única arquitectura automatizada, el sistema entrega valor dual: **Inteligencia Competitiva (B2B)** para decisiones de margen y catálogo, y **Asistente de Compra y Arbitraje (B2C)** en pesos argentinos (ARS) y Dólar MEP.

🎥 **[Ver presentación ejecutiva y demo completa en video (10 min)](https://youtu.be/zVr6GbMGegM)**

---

## 🎯 Problema de Negocio y Propuesta de Valor

En contextos de alta dispersión de precios y volatilidad cambiaria, un mismo producto puede presentar brechas superiores al **50%–150% entre cadenas el mismo día**:
* **Perspectiva B2B (Gerencia Comercial / Pricing):** Responde *¿dónde estoy caro o barato frente a la competencia?*, *¿mis precios acompañan al dólar MEP?* y *¿qué brecha de surtido tengo por categoría?*
* **Perspectiva B2C (Consumidor Final):** Responde *¿esta "oferta" es real o la semana pasada estaba más barata?* y *¿en qué cadena consigo el mismo modelo al menor precio hoy?*

---

## 🏗️ Arquitectura End-to-End

![Arquitectura End-to-End Diaguita Retail](docs/architecture_e2e.png)

1. **Extracción Desacoplada (Docker + Python + Playwright):**
   * En lugar de scraping frágil sobre HTML visual, los extractores consumen directamente las capas estructuradas de **6 cadenas líderes** de Argentina: **VTEX API** (Carrefour, Cetrogar, OnCity, MasOnline), **`__NEXT_DATA__`** (Frávega) y **JSON-LD / Schema.org** (Naldo).
   * Integración macroeconómica diaria vía **DolarAPI** (cotización Dólar MEP).
2. **Landing Zone & Orquestación Automatizada (AWS S3 + Databricks Jobs API):**
   * Aterrizaje particionado en **AWS S3** (`year/month/day/`).
   * Al finalizar la carga de retail y macro, `main_orchestrator.py` dispara automáticamente vía API el **Job de Databricks**, ejecutando todo el pipeline sin intervención manual.
3. **Arquitectura Medallion en Databricks (`Unity Catalog: bootcamp`):**
   * **Bronze:** Ingesta incremental en formato Delta conservando trazabilidad y metadatos de origen.
   * **Silver & Data Quality Gate (Cuarentena):** Limpieza, normalización con expresiones regulares y aislamiento automático de +20.600 registros anómalos (`PRECIO_CERO_O_NEGATIVO` por productos sin stock/SEO y `PRECIO_OUTLIER_PLACEHOLDER` de `$99.999.999`) en una tabla de **Cuarentena** auditada, evitando distorsionar los promedios de mercado.
   * **Gold (Star Schema + SCD Tipo 2):** Modelado dimensional (`fact_precios_retail`, `fact_macro_diaria`, dimensiones con historia **SCD2**), resolución de huecos cambiarios mediante *forward/backfill*, funciones de ventana (`LAG`) para detección de variaciones reales y motor de normalización de modelos canónicos para arbitraje multi-retailer.
4. **Consumo Analítico (Databricks AI/BI Dashboard sobre Serverless SQL):**
   * **Pestaña 1 — Resumen Ejecutivo (B2B):** KPIs globales, Brecha de Surtido por cadena, Mapa de Calor de Índice de Precio vs. Mercado (Base 100) y Auditoría de Cuarentena.
   * **Pestaña 2 — Asistente de Compra (B2C):** Evolución histórica de 15 días en ARS y USD MEP, Top 15 Subas y Oportunidades reales de compra, y buscador con enlace directo a tienda.
   * **Pestaña 3 — Comparador Multi-Retailer (B2B / B2C):** Cruce de 539+ modelos canónicos idénticos entre cadenas, cálculo de ahorro disponible y detección de brechas extremas.

---

## 📊 Vistas del Dashboard

| Resumen Ejecutivo (B2B) | Asistente de Compra (B2C) |
| :---: | :---: |
| ![Dashboard B2B](docs/dashboard_b2b.png) | ![Dashboard B2C](docs/dashboard_b2c.png) |

| Comparador Multi-Retailer (B2B / B2C) |
| :---: |
| ![Comparador Multi-Retailer](docs/dashboard_comparador.png) |

---

## 🚀 Roadmap de Evolución Post-MVP

* [ ] **Captura nativa de disponibilidad (`IsAvailable` / `InStock`):** Filtrar en Silver productos sin stock con precio residual para alertas B2C 100% accionables y habilitar un radar B2B de quiebres de stock de la competencia.
* [ ] **Arquitectura *Event-Driven* en AWS:** Migrar la consulta de `DolarAPI` y los disparadores a **AWS Lambda + S3 Event Notifications** para eliminar la dependencia del orquestador local.
* [ ] **Enriquecimiento con NLP / LLM en Silver:** Desagregar configuraciones finas de hardware (RAM, almacenamiento y procesador en notebooks) para llevar el matching multi-retailer a precisión granular.
* [ ] **Estandarización de partición temporal:** Unificar la clave de partición S3 a hora local Argentina (`UTC-3`) desde el inicio de cada corrida.

---

## 👨‍💻 Autor

**Alejandro Nelson Herrera Soria** — *Data Engineer | Analytics Engineer | Business Intelligence*  
[LinkedIn](https://www.linkedin.com/in/alejandro-nelson-herrera-soria/) · [GitHub](https://github.com/AleHerreraSoria)