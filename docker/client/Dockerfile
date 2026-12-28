# Odoo 18 image plus the Python libraries required by the third-party and
# OCA addons of a client database copy (see the "odoo-client" service).
FROM odoo:18.0
USER root
RUN pip3 install --no-cache-dir --break-system-packages \
        "schwifty==2024.4.0" pycountry openupgradelib xmlsig PyNaCl pycryptodome \
        "anthropic>=2"
USER odoo
