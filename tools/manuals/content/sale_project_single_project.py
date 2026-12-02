# Content of the Word user manual of sale_project_single_project (see
# build_docx.py). **text** is a UI label (bold), checked against the
# screenshots and the Spanish labels of Odoo 18.

MANUAL = {
    "filename": "Manual_Un_proyecto_por_pedido_de_venta.docx",
    "title": "Un proyecto por pedido de venta",
    "subtitle": "Todos los servicios de un pedido en un único proyecto, con las "
    "tareas de cada plantilla",
    "header": "Un proyecto por pedido de venta",
    "blocks": [
        # ------------------------------------------------------------ 1
        ("h1", "Para qué sirve"),
        (
            "p",
            "Al confirmar un pedido de venta con varios servicios que crean "
            "proyecto, Odoo crea un proyecto por cada plantilla de proyecto "
            "distinta. Con este módulo, todos esos servicios van a **un solo "
            "proyecto** del pedido: cada línea tiene su tarea, y las tareas, "
            "subtareas y etapas de cada plantilla se copian dentro de ese "
            "proyecto.",
        ),
        (
            "table",
            ["", "Sin el módulo", "Con el módulo"],
            [
                [
                    "Pedido con 3 servicios de 3 plantillas distintas",
                    "3 proyectos",
                    "1 proyecto",
                ],
                [
                    "Tareas de las plantillas",
                    "Cada una en su proyecto",
                    "Todas en el proyecto del pedido, con sus subtareas",
                ],
                [
                    "Etapas de las plantillas",
                    "Cada una en su proyecto",
                    "Se añaden al proyecto del pedido",
                ],
                [
                    "Proyecto elegido a mano en el presupuesto",
                    "Solo lo usan algunos servicios",
                    "Lo usan todos los servicios que crean proyecto",
                ],
            ],
            [3360, 3000, 3000],
        ),
        (
            "p",
            "No hay nada que activar: al instalar el módulo cambia lo que pasa al "
            "confirmar un pedido. Las capturas son de una base de demostración: un "
            "cliente pide un castillo hinchable, una animación infantil y un equipo "
            "de sonido, y cada servicio tiene su propia plantilla.",
        ),
        # ------------------------------------------------------------ 2
        ("h1", "Preparar los servicios (una vez)"),
        ("ruta", ["Ventas", "Productos", "Productos"]),
        (
            "p",
            "Abra cada servicio que deba generar trabajo en un proyecto. En la "
            "pestaña **Información general**:",
        ),
        (
            "steps",
            [
                "**Tipo de producto**: **Servicio**.",
                "**Crear en el pedido**: **Proyecto y tarea** (crea una tarea para "
                "la línea dentro del proyecto del pedido, lo habitual) o "
                "**Proyecto** (solo usa el proyecto, sin tarea propia).",
                "**Plantilla de proyecto** (opcional): el proyecto del que se "
                "copian las tareas, subtareas y etapas de ese servicio.",
                "Guarde.",
            ],
        ),
        (
            "img",
            "01-producto-crear-en-pedido.png",
            "Servicio con Crear en el pedido y Plantilla de proyecto.",
        ),
        (
            "p",
            "Los servicios con **Crear en el pedido** = **Tarea** (en un proyecto "
            "fijo del producto) o **Nada** no cambian con este módulo.",
        ),
        ("h2", "Las plantillas de proyecto"),
        (
            "bullets",
            [
                "Una plantilla es un proyecto normal con las tareas tipo del "
                "servicio, por ejemplo **Transporte y montaje** con la subtarea "
                "**Revisión de seguridad**.",
                "Use en todas las plantillas **las mismas etapas** (**Por "
                "preparar**, **En curso**, **Terminado**…). Si cada plantilla tiene "
                "sus propias etapas con el mismo nombre, el proyecto del pedido "
                "mostrará columnas repetidas.",
                "Los hitos de las plantillas no se copian (apartado 6).",
            ],
        ),
        # ------------------------------------------------------------ 3
        ("h1", "Vender y confirmar"),
        ("ruta", ["Ventas", "Pedidos", "Presupuestos"]),
        (
            "steps",
            [
                "**Nuevo**: el cliente y una línea por servicio del evento.",
                "Si quiere, rellene la **Referencia del cliente** (pestaña **Otra "
                "Información**): se usa en el nombre del proyecto.",
            ],
        ),
        (
            "img",
            "02-presupuesto-varios-servicios.png",
            "Presupuesto con tres servicios de plantillas distintas.",
        ),
        (
            "steps",
            [
                "Pulse **Confirmar**. El pedido crea **un solo proyecto**: el botón "
                "**Proyectos** de arriba marca 1, y **Tareas** cuenta las tareas de "
                "las líneas más las copiadas de las plantillas.",
            ],
            {"continue": True},
        ),
        (
            "img",
            "03-pedido-confirmado.png",
            "Pedido confirmado: un proyecto y sus tareas.",
        ),
        # ------------------------------------------------------------ 4
        ("h1", "El proyecto del pedido"),
        (
            "p",
            "Pulse el botón **Proyectos** del pedido. Cuando agrupa varias líneas, "
            "el proyecto se llama **<referencia del cliente> - <pedido>**, o solo "
            "**<pedido>** si no hay referencia. Con una sola línea conserva el "
            "nombre estándar de Odoo.",
        ),
        ("img", "04-proyecto-unico.png", "El proyecto único del pedido."),
        (
            "p",
            "Pulse **Tareas** en el proyecto. Hay una tarea por cada línea del "
            "pedido (**Alquiler castillo hinchable**…) y las tareas de cada "
            "plantilla (**Transporte y montaje**, **Asignar monitores**, **Prueba "
            "de sonido**…), con sus subtareas. Todas quedan vinculadas a la línea "
            "de venta que las originó y al cliente.",
        ),
        (
            "img",
            "05-tareas-del-proyecto.png",
            "Tareas del proyecto por etapa.",
        ),
        ("ruta", ["Proyecto", "Proyectos"]),
        (
            "p",
            "Solo hay un proyecto nuevo para el pedido. Las plantillas no cambian.",
        ),
        (
            "img",
            "06-lista-de-proyectos.png",
            "Lista de proyectos: uno para el pedido y las plantillas.",
        ),
        # ------------------------------------------------------------ 5
        ("h1", "Otros casos"),
        (
            "table",
            ["Caso", "Qué pasa"],
            [
                [
                    "Elige un proyecto en el presupuesto antes de confirmar "
                    "(pestaña **Otra Información**, grupo **Facturación**, campo "
                    "**Proyecto**)",
                    "No se crea ningún proyecto: todos los servicios usan ese, y se "
                    "copian en él las plantillas. Su nombre no cambia.",
                ],
                [
                    "Añade una línea a un pedido ya confirmado",
                    "Va al proyecto del pedido; si trae una plantilla nueva, se "
                    "copian sus tareas.",
                ],
                [
                    "Cancela el pedido, lo pasa a presupuesto y lo vuelve a confirmar",
                    "No se duplica nada: cada plantilla se copia una sola vez por "
                    "proyecto.",
                ],
                [
                    "Varios servicios con la misma plantilla",
                    "Sus tareas se copian una vez; cada línea tiene su propia tarea.",
                ],
                [
                    "Un servicio **Tarea** (proyecto fijo del producto) en el mismo "
                    "pedido",
                    "Su tarea va a su proyecto fijo, como siempre. Ese proyecto "
                    "nunca se usa como proyecto del pedido.",
                ],
                [
                    "El proyecto elegido es de otra compañía",
                    "Se crea un proyecto nuevo (comportamiento estándar) y queda "
                    "una nota en el historial del pedido.",
                ],
                [
                    "Confirma varios pedidos a la vez",
                    "Cada pedido tiene su propio proyecto.",
                ],
            ],
            [4100, 5260],
        ),
        # ------------------------------------------------------------ 6
        ("h1", "Lo que no hace"),
        (
            "bullets",
            [
                "No copia los **hitos** de las plantillas: solo se conservan los de "
                "la plantilla que crea el proyecto, como en el estándar.",
                "No cambia los pedidos confirmados antes de instalar el módulo.",
                "Si el proyecto elegido a mano no tiene cuenta analítica, Odoo "
                "puede crear una que queda sin usar.",
                "Al desinstalarlo vuelve el comportamiento estándar.",
            ],
        ),
        # ------------------------------------------------------------ 7
        ("h1", "Preguntas frecuentes"),
        (
            "faq",
            "¿Por qué siguen saliendo varios proyectos por pedido?",
            "El pedido se confirmó antes de instalar el módulo, o sus servicios no "
            "tienen Crear en el pedido = Proyecto y tarea o Proyecto.",
        ),
        (
            "faq",
            "¿Por qué el proyecto tiene columnas repetidas?",
            "Cada plantilla usa sus propias etapas con el mismo nombre. Use las "
            "mismas etapas en todas las plantillas.",
        ),
        (
            "faq",
            "¿Por qué una tarea del pedido fue a otro proyecto?",
            "Ese servicio es Tarea, con un proyecto fijo en el producto. Cámbielo a "
            "Proyecto y tarea si debe ir al proyecto del pedido.",
        ),
        (
            "faq",
            "¿Por qué el proyecto no se renombró?",
            "Lo eligió a mano en el presupuesto, o solo tiene una línea. Es lo "
            "esperado; puede renombrarlo a mano.",
        ),
        (
            "faq",
            "¿Faltan los hitos de una plantilla?",
            "Solo se conservan los de la plantilla que crea el proyecto. Créelos a "
            "mano en el proyecto.",
        ),
    ],
}
