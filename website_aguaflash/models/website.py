from odoo import fields, models

# Delivery area the client gave on 09/12/2026. Codes shared by two towns
# (03110, 03550, 03559, 03699) appear once.
DELIVERY_ZIPS = ",".join(
    [f"030{number:02d}" for number in range(1, 17)]  # Alicante: 03001 to 03016
    + [
        "03110",  # Alicante and Mutxamel
        "03111",  # Mutxamel
        "03112",
        "03113",
        "03114",
        "03115",
        "03138",
        "03540",  # Alicante
        "03550",  # Sant Joan d'Alacant and Mutxamel
        "03559",  # Alicante and Sant Joan d'Alacant
        "03560",  # El Campello
        "03690",  # San Vicente del Raspeig
        "03699",  # Alicante and San Vicente del Raspeig
    ]
)
# Towns of each code, to tell where we deliver when a code is outside the area.
ALICANTE = "Alicante"
TOWNS = (ALICANTE, "San Vicente del Raspeig", "San Juan", "El Campello", "Mutxamel")
TOWNS_BY_ZIP = {f"030{number:02d}": (ALICANTE,) for number in range(1, 17)}
TOWNS_BY_ZIP.update(
    {
        "03110": (ALICANTE, "Mutxamel"),
        "03111": ("Mutxamel",),
        "03112": (ALICANTE,),
        "03113": (ALICANTE,),
        "03114": (ALICANTE,),
        "03115": (ALICANTE,),
        "03138": (ALICANTE,),
        "03540": (ALICANTE,),
        "03550": ("San Juan", "Mutxamel"),
        "03559": (ALICANTE, "San Juan"),
        "03560": ("El Campello",),
        "03690": ("San Vicente del Raspeig",),
        "03699": (ALICANTE, "San Vicente del Raspeig"),
    }
)


class Website(models.Model):
    _inherit = "website"

    aguaflash_design = fields.Boolean(
        string="Diseño Agua Flash",
        help="La portada y la página /contratar de este sitio usan el diseño de "
        "Agua Flash.",
    )
    aguaflash_zip_prefixes = fields.Char(
        string="Códigos postales con reparto",
        default=DELIVERY_ZIPS,
        help="Códigos postales donde se reparte, separados por comas. Uno de 5 cifras "
        "vale solo para ese código; uno más corto, para todos los que empiezan así "
        "(«03» sería toda la provincia de Alicante). Vacío: se acepta cualquiera.",
    )
    aguaflash_phone = fields.Char(
        string="Teléfono en la web",
        help="Teléfono que sale en la portada y en /contratar. Vacío: el de la empresa.",
    )
    aguaflash_instagram = fields.Char(
        string="Usuario de Instagram",
        default="aguaflash.es",
        help="Sin la @. Se usa en la portada para mostrar las últimas publicaciones.",
    )

    def _aguaflash_zip_list(self):
        """Delivery postal codes (or beginnings of codes), without blanks."""
        self.ensure_one()
        return [
            code.strip()
            for code in (self.aguaflash_zip_prefixes or "").split(",")
            if code.strip()
        ]

    def _aguaflash_zip_area(self):
        """Towns of the delivery codes, e.g. «Alicante, San Juan y Mutxamel», or ''."""
        towns = {
            town
            for code in self._aguaflash_zip_list()
            for town in TOWNS_BY_ZIP.get(code, ())
        }
        names = [town for town in TOWNS if town in towns]
        if len(names) < 2:
            return "".join(names)
        return ", ".join(names[:-1]) + " y " + names[-1]

    def _aguaflash_zip_allowed(self, zip_code):
        """Return whether the postal code is inside the delivery area.

        A full code (5 digits) only accepts itself; a shorter one, every code
        that starts with it.
        """
        codes = self._aguaflash_zip_list()
        zip_code = (zip_code or "").strip()
        return not codes or any(
            zip_code == code if len(code) >= 5 else zip_code.startswith(code)
            for code in codes
        )
