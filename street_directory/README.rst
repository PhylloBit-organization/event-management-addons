=================
Street Directory
=================

Directorio de ciudades y calles para las direcciones de los contactos y del
checkout de la tienda online.

Configuración
=============

#. *Ajustes > Compañías*, pestaña **Filtrado de calles**: marque **Activar
   Directorio de Calles** en las compañías que lo usan.
#. *Contactos > Configuración > Directorio de Calles*: cree las calles de cada
   ciudad operativa.

Uso
===

* **Contactos.** Con la opción activa, la dirección se elige con *Ciudad
  operativa*, *Calle* y *Número/Portal*; la calle y la ciudad estándar del
  contacto se rellenan solas («Calle, número»).
* **Tienda online.** En el formulario de dirección del checkout el cliente
  elige la ciudad, después la calle (el desplegable se carga desde
  ``/shop/get_streets_by_city``) y escribe el número. Se guardan en el contacto
  la ciudad, la calle y el número enlazados, además de la dirección en texto.
  Una calle que no es de la ciudad elegida, o una ciudad o calle que no
  existe, se rechaza en el formulario.

Historial
=========

18.0.3.1.0
----------

* Se recupera la ruta ``/shop/get_streets_by_city``, que el desplegable de
  calles necesita. La versión anterior del repositorio la sustituía por una
  herencia de ``_checkout_form_save``, método que no existe en Odoo 18, por lo
  que el checkout no podía completarse.
* La ciudad, la calle y el número se guardan enlazados en el contacto desde la
  tienda (campos permitidos en los formularios web) y se validan.
* Textos sin nombres de cliente. Tests.
