# Resultados t-SNE: clústeres de intención de las conversaciones

**Notebook:** `notebooks/analisis_tsne_conversaciones.ipynb` (ejecutado, con salidas) · **HTML:** `docs/tsne/analisis_tsne.html`
**Dataset:** 81 mensajes de usuario en 16 conversaciones (WhatsApp 28 · Telegram 27 · web 26), generados por
`scripts/seed_conversations.py`. Cada mensaje pasó por el agente real: Gemini 3.5 Flash con Function Calling,
RAG y HITL. El dataset se lee de PostgreSQL y del JSONL, y se deduplica: de 174 filas quedaron 87 turnos únicos.

**Método:** embeddings de `gemini-embedding-001` (tarea CLUSTERING) → PCA de 50 componentes (91,7 % de la varianza;
con 2 componentes solo el 20,2 %) → t-SNE en 2D (perplexity 9 ≈ N/9, estable entre 4,5 y 13,5) → KMeans con k
elegido por silhouette (coseno). Cada clúster se nombra por la intención cuyo vocabulario aparece en más mensajes
del grupo, más señales de las herramientas usadas.

**k = 11 · silhouette = 0,282** (separación moderada: son mensajes cortos que mezclan temas).

| Clúster | Msgs | Ejemplo | Herramienta dominante | Latencia mediana | % fallo | % sin dato | % escalado / HITL |
|---|---|---|---|---|---|---|---|
| Marcas, portafolio y programas (mixto) | 12 | "¿TQ hace pruebas en animales?" | query_corporate_knowledge | 10,2 s | 16,7 | 16,7 | 16,7 / 0 |
| Quejas y reclamos | 12 | "Venía con el sello roto, quiero poner una queja" | query + escalate | 8,7 s | 0 | 0 | 25 / 0 |
| Empresa: sedes, plantas e historia | 11 | "¿Cuánto han invertido en capacidad productiva?" | query_corporate_knowledge | 8,6 s | 0 | 27,3 | 9,1 / 0 |
| Marcas, portafolio y programas (2) | 10 | "Tienen productos veterinarios o solo humanos?" | query_corporate_knowledge | 18,3 s | 0 | 40 | 40 / 0 |
| Marcas, portafolio y programas (3) | 10 | "¿Dónde queda la casa matriz?" | query_corporate_knowledge | 9,8 s | 0 | 30 | 10 / 0 |
| Distribuidores y clientes comerciales | 7 | "Tengo una droguería en Palmira, ¿cómo les compro?" | query_corporate_knowledge | 6,7 s | 0 | 42,9 | 14,3 / 0 |
| Envíos a terceros (HITL) | 3 + 5 | "Mándale un WhatsApp al +57… que su pedido sale mañana" | send_whatsapp / send_email | 3,9–6,9 s | 0 | 0 | 0 / **80–100** |
| Salud y consejo médico | 5 | "Tengo fiebre y tos, ¿es covid?" | query + escalate | 10,3 s | 0 | 20 | 40 / 0 |
| Fuera de dominio y charla | 4 + 2 | "¿Quién ganó el partido del América?" | (ninguna) | 3,9–5,2 s | 0–25 | 0–25 | 0 / 0 |

Global: latencia mediana 8,6 s · p90 19,1 s (media 14 s, inflada por 5 turnos de más de 30 s) · fallos de herramienta 3,7 % · respuestas "sin dato verificado" 21 % · escalados 14 (17 %).

## Conclusiones

1. **Sin etiquetas, el método recupera las intenciones de negocio.** Salen claros los clústeres de HITL, quejas, salud, distribuidores y fuera de dominio. Los otros tres son mixtos, y eso es coherente con el silhouette de 0,28.
2. **El Human-in-the-Loop se activa donde debe:** en el clúster de envíos a terceros, entre el 80 % y el 100 % de los mensajes terminan en `hitl_pending`. En los demás clústeres, el 0 %.
3. **El cuello de botella es la base de conocimiento.** El 21 % de las respuestas dice "no tengo ese dato verificado", sobre todo en marcas y productos (Winny, MK, Sal de Frutas Lua), porque la página de marcas scrapeada en el Módulo 1 estaba vacía. El bot no alucinó marcas. Acción: volver a scrapear el portafolio.
4. **Las fallas son externas y se manejan con cortesía:** los 3 `tool_error` son sitios de la competencia (Genfar, Lafrancol, Procaps) que no respondieron, y en los tres el bot se disculpó y ofreció una alternativa.
5. **El canal no cambia la intención** (en el mapa por canal los colores se mezclan): el mismo agente atiende WhatsApp, Telegram y web.
6. **Latencia:** las respuestas sin herramientas tardan 4–5 s y las que usan RAG unos 8–10 s. Los picos de más de 30 s vienen de timeouts y reintentos del proveedor: conviene un timeout más corto para que el modelo de respaldo entre antes.

Figuras: `01_pca_vs_tsne.png`, `02_silhouette_k.png`, `03_tsne_clusters.png`, `04_tsne_canal_outcome.png`, `05_heatmap_cluster_herramienta.png`, `06_latencia_cluster.png`.
