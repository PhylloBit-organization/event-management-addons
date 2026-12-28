# Copyright 2026 Phyllobit Technologies
# License OPL-1 (see the LICENSE file for full copyright and licensing details).

import json

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.tools import file_open

from odoo.addons.base.models.ir_model import MODULE_UNINSTALL_FLAG

from ..lib.guide_schema import CODE, code_from, menus_of


class PhyllobitAiPackageTexts(models.AbstractModel):
    """The texts that a module brings, with their translations."""

    _name = "phyllobit.ai.package.texts"
    _description = "Texts That a Module Brings to the Assistant"

    def _mark_customized(self):
        """The record, or the one it is a line of, is not the one of its module."""
        raise NotImplementedError

    def _load_records_write(self, values):
        """The new version of a text comes with its new translations.

        Odoo keeps the ones that a record already has when its module is updated: the
        frog would go on with the old words in every language but English. Without
        them, the same update fills them in from the files of the module.
        """
        result = super()._load_records_write(values)
        installed = {code for code, _name in self.env["res.lang"].get_installed()}
        others = dict.fromkeys(installed - {"en_US"}, False)
        for name in values:
            if others and self._fields[name].translate:
                self.update_field_translations(name, dict(others))
        return result

    def update_field_translations(self, field_name, translations, source_lang=None):
        """A text that is translated by hand is a change like any other."""
        result = super().update_field_translations(
            field_name, translations, source_lang=source_lang
        )
        self._mark_customized()
        return result


class PhyllobitAiPackageMixin(models.AbstractModel):
    """What a module brings and the administrator can change.

    The updates of the module leave alone what has been changed by hand, and a button
    brings the original back.
    """

    _name = "phyllobit.ai.package.mixin"
    _inherit = "phyllobit.ai.package.texts"
    _description = "Record That a Module Brings to the Assistant"
    # What can be changed without taking the record over: the updates do not touch it.
    _own_fields = frozenset({"active", "sequence", "customized"})
    # The part of its XML ID that goes before the code: «guide_», «data_»…
    _package_prefix = ""

    customized = fields.Boolean(
        readonly=True,
        copy=False,
        help="Changed here: updates of its module leave it as it is.",
    )
    package = fields.Char(
        readonly=True, copy=False, help="Module and file where it comes from."
    )

    @api.model_create_multi
    def create(self, vals_list):
        """Its code comes out of its name: nobody has to think of one."""
        used = {vals.get("code") for vals in vals_list}
        for vals in vals_list:
            if not vals.get("code"):
                code = code_from(vals.get("name"))
                if not CODE.match(code):
                    code = self._package_prefix.strip("_")
                vals["code"] = self._free_code(code, used)
                used.add(vals["code"])
        return super().create(vals_list)

    def copy_data(self, default=None):
        vals_list = super().copy_data(default)
        if "name" not in (default or {}):
            for record, vals in zip(self, vals_list, strict=True):
                vals["name"] = self.env._("%s (copy)", record.name)
        return vals_list

    @api.model
    def _free_code(self, code, used=()):
        """A code that no other one has, not even an archived one.

        :param used: more codes that are already taken
        """
        same = self.with_context(active_test=False).search(
            [("code", "=like", f"{code}%")]
        )
        taken = {*used, *same.mapped("code")}
        number = 2
        free = code
        while free in taken:
            free = f"{code}_{number}"
            number += 1
        return free

    def write(self, vals):
        result = super().write(vals)
        if set(vals) - self._own_fields:
            self._mark_customized()
        return result

    def _get_package_records(self):
        """The records with their lines: ``[recordset]``."""
        return [self]

    def _get_package_data(self):
        """Their external identifiers."""
        # sudo: only the administrators of Odoo can read them.
        data = self.env["ir.model.data"].sudo()
        for records in self._get_package_records():
            data |= data.search(
                [("model", "=", records._name), ("res_id", "in", records.ids)]
            )
        return data

    def _mark_customized(self):
        context = self.env.context
        if context.get("install_mode") or context.get(MODULE_UNINSTALL_FLAG):
            return
        records = self.filtered(lambda record: record.package and not record.customized)
        if records:
            # Without this, the update would delete what its module does not load.
            records._get_package_data().noupdate = True
            records.customized = True

    @api.model
    def _menu_of(self, names):
        """The first of the menus that there is in this database."""
        for xmlid in menus_of(names):
            menu = self.env.ref(xmlid, raise_if_not_found=False)
            if menu:
                return menu
        return self.env["ir.ui.menu"]

    @api.model
    def _get_menu(self, names, menus):
        """The XML ID of the first of the menus that the user has, or an empty text.

        :param dict menus: the menus of the user (``_get_user_menus``)
        """
        return next((xmlid for xmlid in menus_of(names) if xmlid in menus), "")

    @api.model
    def _read_package(self, folder, package):
        """The JSON file of a package: ``module/name`` in ``module/data/<folder>/``."""
        module, name = package.split("/")
        with file_open(
            f"{module}/data/{folder}/{name}.json", filter_ext=(".json",)
        ) as file:
            return json.load(file)

    def _find_original(self, entries):
        """What the module says of this record; its code can have been changed."""
        self.ensure_one()
        xmlid = self.get_external_id()[self.id]
        code = xmlid.partition(".")[2].removeprefix(self._package_prefix)
        for entry in entries:
            if entry["code"] == code:
                return entry
        raise UserError(
            self.env._("Its module no longer includes it: make a copy of it.")
        )

    def _forget_changes(self):
        """The updates write this record again."""
        self._get_package_data().noupdate = False
        self.customized = False

    def _load_translations(self):
        """The texts of the original, in all the languages."""
        module = self.package.partition("/")[0]
        languages = [code for code, _name in self.env["res.lang"].get_installed()]
        self.env["ir.module.module"]._load_module_terms(
            [module], languages, overwrite=True
        )
