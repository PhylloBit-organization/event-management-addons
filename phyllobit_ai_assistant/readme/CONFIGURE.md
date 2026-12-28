## First steps

1. Install the module. Phyllobit appears in the bottom corner of Odoo for every employee.
2. **Settings › Phyllobit AI Assistant**:
   - **Assistant**: turns everything on and off.
   - **For Every Employee**: untick it to try it with some users first, and give them the group
     *Phyllobit AI Assistant: User* in their access rights.
   - **Keep the Usage**: how many days the log is kept (0: forever).

The assistant's administrators (*Administrator* group) have the **Phyllobit AI Assistant**
application, with its overview, the guides, the manuals, the data and the usage.

## Artificial intelligence

**Settings › Phyllobit AI Assistant › Artificial intelligence**. It is off until you turn it on, and
the settings say what is sent before you do. See also *What leaves your Odoo*, below.

| Setting | What it does |
| --- | --- |
| Answer Any Question | Turns the AI on. Without it, Phyllobit has its guides, the menus and the quick questions |
| Key | The API key. It is kept on the server: only its last four characters are ever shown again. **Test** checks it without spending anything |
| Level | *Basic* covers the day-to-day work. *Advanced* uses a larger model for more complex questions and costs about twenty times more |
| Questions About the Data | Lets users ask for figures and for what is in a record |
| All the Data | Any record that the user can already open in Odoo can be asked about, not only the prepared data |
| Prepare Documents | «Prepare an invoice for…»: Phyllobit opens the form and fills it in. The user reviews it and saves it |
| Limits: questions a day for each user | Only the ones that go to the AI. 0: no limit |
| Limits: dollars a month | For everybody together. When it is reached, Phyllobit says so and carries on with its guides |
| Minimum Confidence | In developer mode. From 0 to 1: when Phyllobit is this sure of a guide, it offers it straight away and the AI is not asked |
| Price List | In developer mode: dollars per million tokens for each model, used to work out the cost of each question |

If another module by the same author already has a key (the AI bill readers), the key can be left
empty: that one is used.

The models are two system parameters, `phyllobit_ai_assistant.model_basic` and
`phyllobit_ai_assistant.model_advanced`, so you can switch when a new one comes out. Add its prices to
the price list.

## What can be asked

**Phyllobit AI Assistant › Data › What Can Be Asked**. What the company has prepared,
which goes first (with *All the Data* off, only this can be asked; what is archived is never asked):
vendor bills, opportunities, employees… Each entry says:

- **what is counted**, in words. It is always shown with the figure, so word it with care: «Vendor
  bills and their credit notes, excluding cancelled ones»;
- which records (**Only the Records**) and which **Date** «this month» refers to;
- which fields can be used to filter, to split the figure, to add it up or to be shown. An entry with a
  **Condition** is a word your company uses: «overdue», «in progress»;
- whether it **Can Be Counted**: «how many … are there?» is then answered at once, without the AI.

Users only get what they can already see in Odoo: the records, the fields and the companies of their
session. **Groups** can close some data to everyone else. An entry that is changed here is marked as
*customized* and updates leave it alone; **Restore the Original** undoes the changes.

**Data › Quick Questions** already know their answer: Phyllobit offers them on the screens of
those records and answers them without the AI.

## Documents that it prepares

«Make me an invoice for…», «prepare a task», «register this vendor bill»: with the AI and **Prepare
Documents** on, Phyllobit opens the form, looks up what it needs, writes the fields and the lines in
front of the user and says what is still missing. What it has written is marked on the form. It can
also complete or correct a form that is already open.

- **It never confirms or posts, and only saves when the user presses «Save in Odoo»** under the answer or
  writes «save it». The form can also be reviewed first, or discarded.
- It only writes in the forms, the fields and the companies of that user, and never in fields with
  passwords, bank accounts or identity documents. Payments and settings are closed to it. A new
  user can be prepared, but never their access rights.
- It leaves empty what nobody has told it. A name that matches several records is asked about.
- As always in Odoo, a form that has been changed is saved by Odoo itself when the user goes to another
  screen without discarding it.

## Your company's manuals

**Phyllobit AI Assistant › Manuals**. Short articles the AI reads to answer how your company works.
**Import Manuals** turns each section of a Word (.docx), Markdown or text file into an article: in
Word, the sections are the paragraphs with a *Heading* style. Importing the same file again updates
them and keeps what was chosen here. **In Every Question** is only for what is
always needed (what you call things, who signs a bill): it is paid for in every question.

Modules can bring their own manuals. An article of a module that is changed here is marked as
*customized* and updates leave it alone; **Restore the Original** undoes the changes. If you import a
manual with the same title, yours replaces the one of the module.

## Looking after it

**Phyllobit AI Assistant › Overview** shows how the last 7 days, 30 days or 12 weeks have gone. Every
figure, column and line opens the records behind it.

- **Where users stop**: the steps where they leave a guide and, with a warning, the ones where
  Phyllobit can't find the button. If a step is often there, its button has changed: press the line
  and fix the step.
- **Unanswered questions**: **Teach It** asks which guide answers one, and next time Phyllobit offers
  it without the AI. If there is no guide for it, record one.
- **What users missed**: what they wrote when a guide or an answer was not useful.
- **AI cost this month**, and its limit. If the AI stops answering, the overview says why.

And, from time to time:

- **Usage › Questions**, with **The AI Found a Guide**: what Phyllobit had to ask the AI. Select them and
  **Teach Them to Phyllobit** adds those words to their guides: next time the AI is not needed.
- **Data › Accuracy**: questions with their right answer. **Put Them to the AI** checks that it still
  understands them after changing the model, the level or the data. It costs what those questions cost.

## Creating and changing guides

**Phyllobit AI Assistant › Guides**.

- **Record one**: the quickest way, explained below.
- **Change one**: open it and edit its steps. A guide from a module that is changed here is marked as
  *customized* and updates leave it alone; **Restore the Original** undoes the changes.
- **Write one**: «New», or **Paste a Guide** with its JSON.
- **Translate it**: the texts of the guide and its steps have the usual language button.

A new guide is a draft that only administrators see until **Publish**. **Try It** plays it straight away.

### Recording a guide

1. Press **Record a Guide**, here or in Phyllobit's panel.
2. Do the task as usual, starting from its menu. Everything is recorded: the menu, the buttons, the
   fields you fill in, the tabs, the lines, the windows. The light shows what has been recorded.
3. When something needs explaining:
   - **Point at**: choose something on the screen, without pressing it, and say what it is;
   - **Say**: an explanation that points at nothing.
4. The arrow removes the last step. The × (or **Esc**) leaves the recording: at once if there is nothing
   recorded; otherwise it asks first.
5. **Finish**, give it a name, and it opens as a draft. Review its texts, **Try It** and **Publish**.

Good to know:

- **It is a real task**: what you save is saved. Use a test record, or press «Discard» at the end: the
  save button is written down as a step anyway.
- **It never keeps what you type** in the fields: only which fields they are.
- The buttons that save, confirm or post are always left to the user when the guide is played.
- What you do in a window opened from a field (to search, or to create what is missing) belongs to
  that field's step.
- Dragging is not recorded: explain it with **Say**.
- If the page is reloaded, the recording carries on where it was.

### The steps

| Type | What it does |
| --- | --- |
| `navigate` | Shows the way to a menu (`menu`), or opens an action that is not in any menu (`action`) |
| `point` | Goes to an element, lights it up and explains it |
| `say` | Explains something without pointing at anything |
| `ask` | Asks a question; each answer goes to a step or to another guide |
| `auto` | Phyllobit presses it itself. Only for the closed list of safe elements |
| `end` | The last bubble |

### When it continues (`wait`)

| Value | It continues when |
| --- | --- |
| `click` | the user presses the element |
| `value` | the field has a value |
| `appear` | the element in `wait_for` is on the screen |
| `disappear` | the element in `wait_for` is gone (a form that has been saved) |
| `next` | the user presses «Next» |

### How an element is found (`target`)

One selector per line, the best one first. They must survive a translation and a small change to
the view:

1. `[data-phyllobit-guide="…"]`, an attribute you can add to your own views;
2. the name of a field: `.o_field_widget[name="partner_id"]`;
3. the name of a button: `button[name="action_confirm"]`. The number of an action is written with its
   XML ID: `button[name="%(sale.action_quotations)d"]`;
4. a menu: `[data-menu-xmlid="sale.menu_sale_order"]`;
5. Odoo's own classes: `.o_list_button_add`, `.o_form_button_save`.

**Never** by text or by position (`:contains()`, `:nth-child()`, `[title=…]`): guides that do so
cannot be published.
