# Content of the two-page quick guide of sale_brochure (see build_docx.py).
# **text** is a UI label (bold), checked against the screenshots.

MANUAL = {
    "filename": "Guia_rapida_Presentacion_comercial.docx",
    "quick_guide": True,
    "title": "Presentación comercial",
    "subtitle": "Un PDF con los productos del presupuesto, adjunto al correo del "
    "cliente",
    "header": "Presentación comercial",
    "blocks": [
        ("h1", "Preparar la plantilla (una vez)"),
        ("ruta", ["Ventas", "Configuración", "Plantillas de presentación"]),
        (
            "bullets",
            [
                "Lo hace un responsable de ventas. Suba una imagen **A4 horizontal** "
                "por página; las que no tengan imagen no salen.",
                "Elija los colores. Si deja vacía la **Compañía**, la plantilla "
                "sirve para todas.",
            ],
        ),
        (
            "img",
            "01-plantilla-de-presentacion.png",
            "Plantilla con sus páginas y colores.",
            0.6,
        ),
        ("h1", "Completar los productos"),
        ("ruta", ["Ventas", "Productos", "Productos"]),
        (
            "bullets",
            [
                "En la pestaña **Presentación**, escriba la descripción y los "
                "beneficios. Sea breve: es una hoja.",
                "Fotos: la imagen del producto y, con tienda online, dos de su "
                "galería.",
            ],
        ),
        (
            "img",
            "02-producto-pestana-presentacion.png",
            "Textos del producto para la presentación.",
            0.6,
        ),
        ("pagebreak",),
        ("h1", "Enviarla con el presupuesto"),
        ("ruta", ["Ventas", "Pedidos", "Presupuestos"]),
        (
            "steps",
            [
                "Elija la **Plantilla de presentación** y marque **Adjuntar "
                "presentación al correo**.",
                "Pulse **Enviar por correo electrónico**, compruebe que están los dos "
                "PDF y pulse **Enviar**.",
            ],
        ),
        (
            "img",
            "04-correo-con-los-dos-pdf.png",
            "Correo con el presupuesto y la presentación.",
            0.55,
        ),
        (
            "img",
            "05-pdf-portada-y-producto.png",
            "Resultado: portada con el cliente y una hoja por producto.",
            0.86,
        ),
        ("h1", "Conviene saber"),
        (
            "bullets",
            [
                "**Verla sin enviarla:** en el presupuesto, rueda dentada › "
                "**Imprimir** › **Presentación comercial**.",
                "**Varios a la vez:** márquelos en la lista, **Acciones** › **Enviar "
                "un correo**, y elija una plantilla de correo. Se adjunta en los "
                "que tengan la casilla marcada.",
                "**Reenvíos:** cada envío lleva un PDF nuevo; los ya enviados no "
                "cambian.",
                "**Si sale un aviso de error,** el correo no se ha enviado. Puede "
                "desmarcar la casilla y enviarlo sin la presentación.",
            ],
        ),
    ],
}
