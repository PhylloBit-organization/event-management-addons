=========================================
Sale Project - Single Project per Order
=========================================

Agrupa en **un único proyecto** todas las líneas de servicio de un pedido de
venta que generan proyecto, aunque cada servicio tenga su propia plantilla de
proyecto. Cada línea sigue generando su tarea dentro de ese proyecto.

.. contents::
   :local:

Problema
========

En Odoo 18 estándar, al confirmar un pedido con varios servicios que generan
proyecto (*Crear en el pedido* = *Proyecto* o *Proyecto y tarea*), Odoo
reutiliza el proyecto del pedido solo entre productos **sin plantilla** o con
**la misma plantilla**. Si cada servicio tiene una plantilla distinta, se crea
un proyecto por plantilla. Además, un proyecto fijado a mano en el pedido antes
de confirmarlo no se reutiliza para las líneas de *Proyecto y tarea*.

Comportamiento
==============

Al confirmar el pedido, o al añadir líneas a un pedido ya confirmado:

* La primera línea que necesita proyecto lo crea con la lógica estándar,
  incluida la copia de su plantilla. Si el usuario ya había fijado un proyecto
  en el pedido, se usa ese y no se crea ninguno.
* El resto de líneas *Proyecto* / *Proyecto y tarea* van a ese mismo
  proyecto.
* Cuando una línea trae una plantilla distinta, se **fusiona** en el proyecto:

  * se añaden sus etapas;
  * se copian sus tareas y subtareas, manteniendo la jerarquía y las
    dependencias, vinculadas a la línea de venta y al cliente;
  * cada plantilla se copia una sola vez por proyecto (campo técnico
    ``sps_merged_template_ids``), así que reconfirmar el pedido no duplica nada.

* Si el proyecto agrupa **varias** líneas, se renombra al nombre base del
  pedido (``<referencia cliente> - <pedido>`` o ``<pedido>``). Con una sola
  línea se mantiene el nombre estándar. Los proyectos elegidos a mano no se
  renombran nunca.
* **Proyectos globales:** si ``order.project_id`` es el proyecto fijo de un
  producto *Tarea*, no se usa como proyecto del pedido.
* **Multicompañía:** si el proyecto candidato es de otra compañía, se aplica el
  comportamiento estándar (se crea un proyecto) y se deja una nota en el
  chatter del pedido.

Configuración
=============

No necesita configuración. Solo depende de ``sale_project`` (Community) y no
depende de ningún módulo de alquiler.

Uso
===

El manual de usuario en Word, con capturas, está en el repositorio:
``docs/manuales/Manual_Un_proyecto_por_pedido_de_venta.docx``. Explica cómo
configurar los servicios y sus plantillas, confirmar un pedido y revisar el
proyecto.

Limitaciones
============

* Las líneas *Tarea* (``task_global_project``) mantienen
  el comportamiento estándar: su tarea va al proyecto fijado en el producto.
* No se fusionan los **hitos** de las plantillas. Solo se conservan los de la
  plantilla que crea el proyecto, como hace el estándar.
* Si el proyecto fijado a mano en el pedido no tiene cuenta analítica, el
  código estándar puede crear una cuenta analítica que queda sin usar.
* No se modifican pedidos confirmados antes de instalar el módulo. Al
  desinstalarlo vuelve el comportamiento estándar.

Tests
=====

::

    odoo -d <db_test> -i sale_project_single_project --test-enable \
        --test-tags /sale_project_single_project --stop-after-init

Créditos
========

Autor
-----

* andressmmc
