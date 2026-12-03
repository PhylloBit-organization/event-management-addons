"""Read-only integrity check of the Odoo addons (run inside the Odoo container).

Usage (the database must be running; Odoo does not need to be):

* docker compose, from the folder of docker-compose.yml::

    docker compose run --rm --no-deps -T -e ODOO_DB=<database> \
        --entrypoint python3 <odoo service> - < tools/check_addons.py

* plain docker (e.g. a Portainer stack), with the mounts, network and
  environment of the stopped Odoo container::

    docker inspect -f '{{range .Config.Env}}{{println .}}{{end}}' <odoo> > /tmp/odoo.env
    docker run --rm -i --volumes-from <odoo> --network <network> \
        --env-file /tmp/odoo.env -e ODOO_DB=<database> \
        --entrypoint python3 <image> - < tools/check_addons.py
    rm /tmp/odoo.env

Reports: missing addons_path entries, duplicated modules, broken manifests,
Python files that do not compile, XML files that do not parse, missing
dependencies, and (if the database is reachable) installed modules without
code or with a code version lower than the installed one.
"""
import ast
import os
import sys
import xml.etree.ElementTree as ET

CONF = os.environ.get("ODOO_CONF") or os.environ.get("ODOO_RC") or "/etc/odoo/odoo.conf"
DB = os.environ.get("ODOO_DB", "")

from odoo.tools import config  # noqa: E402

config.parse_config(["-c", CONF])
import odoo  # noqa: E402
from odoo import release  # noqa: E402

SERIE = release.major_version  # "18.0"

paths = [p.strip() for p in config["addons_path"].split(",") if p.strip()]
core = os.path.join(os.path.dirname(odoo.__file__), "addons")  # base, web...
if core not in paths:
    paths.append(core)
problems = 0


def bad(msg):
    global problems
    problems += 1
    print("  [X] " + msg)


print(f"Config: {CONF}")
print("== addons_path")
for p in paths:
    if os.path.isdir(p):
        print(f"  [ok] {p}")
    else:
        bad(f"no existe: {p}")

print("== modulos")
found = {}
for p in paths:
    if not os.path.isdir(p):
        continue
    for name in sorted(os.listdir(p)):
        mod = os.path.join(p, name)
        if os.path.isfile(os.path.join(mod, "__manifest__.py")):
            found.setdefault(name, []).append(mod)
print(f"  {len(found)} modulos encontrados")

for name, locs in sorted(found.items()):
    if len(locs) > 1:
        bad(f"DUPLICADO {name} (Odoo usa el primero):\n        " + "\n        ".join(locs))

manifests = {}
for name, locs in sorted(found.items()):
    mod = locs[0]
    try:
        with open(os.path.join(mod, "__manifest__.py"), encoding="utf-8") as f:
            manifests[name] = ast.literal_eval(f.read())
    except Exception as e:
        bad(f"{name}: manifest ilegible ({e})")
        continue
    if mod.startswith(core + os.sep):
        continue  # Odoo's own code: only its manifest is read
    for root, dirs, files in os.walk(mod):
        dirs[:] = [d for d in dirs if d not in (".git", "__pycache__", "node_modules")]
        for fn in files:
            fp = os.path.join(root, fn)
            try:
                if fn.endswith(".py"):
                    with open(fp, encoding="utf-8") as f:
                        compile(f.read(), fp, "exec")
                elif fn.endswith(".xml") and os.path.getsize(fp):
                    ET.parse(fp)
            except Exception as e:
                bad(f"{name}: {os.path.relpath(fp, mod)}: {e}")
    for data in manifests[name].get("data", []) + manifests[name].get("demo", []):
        if not os.path.isfile(os.path.join(mod, data)):
            bad(f"{name}: falta el fichero de datos {data}")

installed = None
print("== base de datos")
if not DB:
    print("  (omitido: define ODOO_DB=<nombre> para revisarla)")
else:
    try:
        import psycopg2

        # Like the entrypoint of the official image: the environment
        # variables HOST, PORT, USER and PASSWORD win over odoo.conf, and
        # default to db:5432 and odoo/odoo.
        env = os.environ
        conn = psycopg2.connect(
            dbname=DB,
            host=env.get("HOST") or config["db_host"] or "db",
            port=env.get("PORT") or config["db_port"] or 5432,
            user=env.get("USER") or config["db_user"] or "odoo",
            password=env.get("PASSWORD") or config["db_password"] or "odoo",
        )
        cur = conn.cursor()
        cur.execute(
            "SELECT name, state, latest_version FROM ir_module_module "
            "WHERE state IN ('installed','to upgrade','to install','to remove') ORDER BY name"
        )
        rows = cur.fetchall()
        print(f"  {len(rows)} modulos instalados o pendientes en '{DB}'")
        installed = {r[0] for r in rows}

        def vtuple(v):
            return tuple(int(x) if x.isdigit() else 0 for x in (v or "0").split("."))

        for name, state, dbver in rows:
            if state != "installed":
                bad(f"{name}: estado '{state}' (operacion a medias)")
            if name not in found:
                bad(f"{name}: instalado pero SIN CODIGO en el addons_path")
                continue
            code = manifests.get(name, {}).get("version") or "1.0"
            full = code if code.startswith(SERIE + ".") else f"{SERIE}.{code}"
            if dbver and vtuple(full) < vtuple(dbver):
                bad(f"{name}: codigo {full} MAS ANTIGUO que el instalado {dbver}")
            elif dbver and vtuple(full) > vtuple(dbver):
                print(f"  [i] {name}: {dbver} -> {full} (necesita -u {name})")
        conn.close()
    except Exception as e:
        bad(f"no se pudo revisar la base: {e}")

print("== dependencias")
for name, man in sorted(manifests.items()):
    if not man.get("installable", True):
        continue
    for dep in man.get("depends", []):
        if dep in found:
            continue
        if installed is not None and name in installed:
            bad(f"{name} (instalado) depende de '{dep}', que no esta en el addons_path")
        else:
            where = "sin base revisada" if installed is None else "sin instalar"
            print(f"  [!] {name} ({where}) depende de '{dep}', que no esta")

print("== resultado")
print("  TODO OK" if not problems else f"  {problems} problema(s)")
sys.exit(1 if problems else 0)
