# Manuales de usuario en Word

Genera los manuales de `payroll_timesheet` y `sale_project_single_project` en
`docs/manuales/`, sobre la plantilla de manual de la empresa, con capturas de
una base de demostración con nombres genéricos.

| Fichero | Para qué |
| --- | --- |
| `seed_manual.py` | Datos de demostración: compañía, empleados, contratos, hojas, nóminas, plantillas, servicios y un presupuesto. Deja cada flujo en el estado que necesitan las capturas. |
| `shoot.py` | Recorre Odoo con Chromium sin interfaz (Playwright) y guarda las capturas en `docs/manuales/capturas/<módulo>/`. Pulsa algunos botones (cargar horas, calcular la nómina, confirmar el pedido), así que necesita una base recién creada. |
| `Dockerfile` | Imagen con Chromium y Playwright para Python. |
| `rebuild.sh` | Borra y crea la base `pts_manual`, carga los datos y hace las capturas. |
| `seed_sale_brochure.py` | Datos de demostración de la guía rápida de `sale_brochure`, en una base propia (`-i sale_brochure,sale_management,website_sale`). Las capturas se hicieron con Chrome a mano, y la figura 4 con las páginas 1 y 3 del PDF. |
| `content/<módulo>.py` | Texto del manual: apartados, rutas de menú, pasos, tablas, figuras y preguntas. `**texto**` es una etiqueta de Odoo (en negrita). |
| `build_docx.py` | Monta el Word: reutiliza la portada, la cabecera, el pie, los estilos, el recuadro RUTA, las tablas y los pies de figura de la plantilla, y cambia el cuerpo por el contenido. Recorta el fondo vacío de las capturas (necesita Pillow). |
| `word_export.ps1` | Abre cada Word con Microsoft Word, actualiza el índice y la numeración de figuras, guarda y exporta un PDF para revisarlo. |

## Uso

1. Capturas, desde la raíz del repo en WSL o Linux, con `docker compose up -d`:

   ```bash
   bash tools/manuals/rebuild.sh                          # los dos módulos
   bash tools/manuals/rebuild.sh --only payroll_timesheet # uno
   ```

   La base se llama `pts_manual` (cambia con `DB=...`); debe empezar por
   `pts_` para que la sirva el Odoo del puerto 8069. Se entra como
   `admin` / `admin`, el usuario por defecto de una base nueva.

2. Word, en Windows:

   ```powershell
   python tools\manuals\build_docx.py docs\Plantilla.docx payroll_timesheet sale_project_single_project
   & tools\manuals\word_export.ps1 docs\manuales\Manual_Liquidacion_de_horas_en_nomina.docx docs\manuales\Manual_Un_proyecto_por_pedido_de_venta.docx
   ```

   Revise el PDF y bórrelo: solo se guardan los Word.

Con `"quick_guide": True` en el contenido se genera una **guía rápida**: sin
portada ni índice, con el título en la primera página (dos páginas en total).
Ejemplo: `content/sale_brochure.py`.

Si cambia una pantalla o una etiqueta, repita los dos pasos y revise las
imágenes y las páginas antes de hacer commit.
