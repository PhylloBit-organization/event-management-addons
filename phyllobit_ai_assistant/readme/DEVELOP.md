## Guides in your own module

Put the JSON in `<module>/data/guides/<file>.json` (a list of guides) and load it from a data file. The
module needs `phyllobit_ai_assistant` in its `depends`:

```xml
<odoo>
    <function model="phyllobit.ai.guide" name="_load_guide_files">
        <value>my_module</value>
        <value eval="['sales', 'warehouse']" />
    </function>
</odoo>
```

Each guide, step and answer gets its own XML ID, so they are translated with the module's `.po` files
and removed with it.

### The JSON of a guide

```json
{
  "code": "contact_create",
  "name": "Create a contact",
  "description": "A customer, a vendor or a person.",
  "keywords": ["new contact", "add a customer"],
  "modules": ["contacts"],
  "start": {"menu": "contacts.menu_contacts"},
  "models": ["res.partner"],
  "views": ["list", "kanban"],
  "steps": [
    {"id": "open", "type": "navigate", "menu": "contacts.menu_contacts",
     "text": "Here are all the contacts."},
    {"id": "new", "text": "Press **New**.", "wait": "appear",
     "target": [".o-kanban-button-new", ".o_list_button_add"],
     "wait_for": ".o_form_view .o_form_status_indicator_new_record"},
    {"id": "name", "text": "Type the name.", "wait": "value",
     "target": ".o_field_widget[name='name']"},
    {"id": "save", "text": "Save it.", "wait": "disappear", "user_only": true,
     "target": ".o_form_button_save", "wait_for": ".o_form_status_indicator_new_record"},
    {"id": "end", "type": "end", "text": "Done!"}
  ]
}
```

| Key of the guide | What it is |
| --- | --- |
| `code`, `name`, `description` | Its fixed name, its title and one line that says what it teaches |
| `keywords` | How users ask for it. Phyllobit uses them to find the guide |
| `modules`, `without` | Modules that must be installed, and modules that hide it |
| `groups` | XML IDs of the groups that see it. Left out: whoever has the menu |
| `start` | The `menu` (or the `action`) where it begins. If a menu changes place between versions, list them all: it begins in the first one that the user has |
| `models`, `views` | The screens where Phyllobit offers it |

| Key of a step | What it is |
| --- | --- |
| `id`, `type`, `text` | Its name, its type and what Phyllobit says (`**bold**`) |
| `target` | The selectors of its element |
| `open` | What to open first (a menu, a tab) when the element is not in sight |
| `wait`, `wait_for` | When it continues |
| `menu`, `action` | Where a `navigate` goes. `menu` can also be a list |
| `goto` | The next step, when it is not the one below |
| `otherwise` | The step to go to when its element is not there |
| `optional` | Skipped when its element is not there |
| `auto_allowed` | «Do it for me» can press it (only safe elements) |
| `user_only` | Always left to the user |
| `options` | The answers of an `ask`: `label`, and `goto` or `goto_guide` |

## Data of your own module

In `<module>/data/assistant/<file>.json`, with `_load_data_files` of `phyllobit.ai.data_model`:

```json
{
  "data": [{
    "code": "rentals", "name": "Rentals", "criterion": "Rentals, excluding cancelled ones",
    "keywords": ["hires"], "model": "my.rental", "domain": [["state", "!=", "cancel"]],
    "date": "start_date", "menu": "my_module.menu_rental",
    "fields": [
      {"name": "late", "label": "Late", "domain": "[('end_date', '<', context_today().strftime('%Y-%m-%d'))]"},
      {"name": "partner_id", "label": "Customer", "uses": "filter group show"},
      {"name": "amount_total", "label": "Amount", "uses": "filter measure show"}
    ]
  }],
  "queries": [{
    "code": "rentals_late", "name": "Late rentals", "keywords": ["who has not returned it"],
    "data": "rentals", "filters": [{"field": "late"}], "show": ["partner_id"]
  }]
}
```

«How many rentals are there?» is answered without writing any query: the number of records of that data. Its
`name` is a plural that reads well after «Number of». With `"countable": false`, nobody is told that number:
for data whose records say nothing by themselves, such as balances or stock.

An amount that Odoo stores with a minus sign (vendor bills) has `"opposite": true`: it is shown, added up
and sorted as a positive one.

A module with a key for the same provider can share it: extend `_get_key_parameters` of
`phyllobit.ai.service`.

## Manuals of your own module

Put them in `<module>/data/knowledge/<file>.md`, one file for each manual: its title is the first
heading, and each of the other headings is an article. Load them from a data file:

```xml
<function model="phyllobit.ai.knowledge" name="_load_manual_files">
    <value>my_module</value>
    <value eval="{'01_rentals': '', '02_repairs': 'maintenance'}" />
    <value eval="['00_our_company']" />
</function>
```

The second value says which module each manual needs (nothing: none), so that nobody reads about
something that is not installed. The files of the third one go in every question: keep them short. The
articles are searched in the language in which they are written.

## Documents that it prepares

It works on any form that the user can edit, also the ones of your modules: there is nothing to do.
A new record is opened from the menu of its data (`menu` in the JSON of the data) or from any menu whose
list has a «New» button. To close some models to it, extend `_get_closed_models` of
`phyllobit.ai.service`.

## Tests

`tests/` has a test for each guide: a browser follows it on its own up to the save button. Run them after
every Odoo update:

```
odoo-bin -d test -u phyllobit_ai_assistant --test-tags phyllobit_guides --stop-after-init
```

None of the tests needs a key: the AI's answers are simulated.
