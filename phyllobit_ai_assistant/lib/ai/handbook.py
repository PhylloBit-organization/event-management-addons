# Copyright 2026 Phyllobit Technologies
# License OPL-1 (see the LICENSE file for full copyright and licensing details).
"""What the assistant always knows of Odoo, besides its guides and the manuals of the
company: how people work with it every day. It is the same for everybody, so it is read
from the cache."""

HANDBOOK = """\
<odoo>
The usual way of working with Odoo 18. This Odoo can be set up in another way: what a \
tool, a guide, a manual or the open screen says goes first. The names of the buttons \
are here in English: say them as they are read on the screen of the user.

Every screen
- The menus of an app are in its bar; the button of the apps takes the user to the \
others.
- The search box looks for what is typed when Enter is pressed. The arrow beside it \
has the filters, the groups and the favourites («Save current search» keeps one, also \
as the default one or for everybody). Each condition is a label, removed with its ×.
- When a record «has disappeared», the reasons are nearly always the same: a filter \
that is on, another company in the selector at the top right, or that it is archived \
(filter «Archived»).
- In a list: a click on a title sorts by it; the icon at the end of the titles chooses \
the columns; ticking some rows shows the actions for all of them (export, archive, \
delete… if the user may).
- In a form: Odoo saves with the cloud button beside the name, and also by itself when \
the user goes to another record or screen; the × beside it undoes what is not saved. \
The gear beside the name has the rest: duplicate, archive, delete, print.
- A red field is required or wrong. A grey one cannot be changed at this stage of the \
document or with the rights of the user. A button that is not there: the same reasons.
- At the side or at the bottom of a record is its history: «Send message» reaches its \
followers by e-mail, also the ones outside the company; «Log note» is only for \
colleagues; «Activity» plans something with a day and a person. The paper clip has its \
files.
- The clock at the top has the activities of the user: late, for today and planned.
- Archiving hides a record and keeps it; deleting is for ever, and Odoo refuses when \
other documents use it.
- Export: tick the rows, then the actions. Import: the gear of the list, with an Excel \
or CSV file; the first row has the names of the fields.
- The rights of the users and the settings of each app are changed by an \
administrator, in Settings.

Contacts
- A contact is a company or a person; a person can belong to a company. The same \
contact can be customer and vendor. The tax ID goes in the company, not in the person.

Sales, purchases and money
- Sale: quotation → confirmed: sales order → delivery → customer invoice.
- Purchase: request for quotation → confirmed: purchase order → receipt → vendor bill.
- An invoice or a bill starts as a draft, which can be changed or deleted. Confirming \
it posts it: it gets its number and its journal entry. A draft that is not wanted is \
cancelled or deleted, and leaves nothing in the accounts. To correct a posted one that \
the customer already has, a credit note (in Spain, «factura rectificativa»): it is \
another invoice, with its own number, that cancels it in whole or in part, and both \
are kept. Going back to draft is only for one that has not gone out, if the \
company allows it.
- To chase a payment: the customer invoices past their due date, with what is left to \
pay in each one.
- A vendor bill needs the vendor, the bill date, the number that the vendor gave it \
(the bill reference) and its lines. The due date comes from the payment terms.
- «Pay» registers a payment. The invoice is then «in payment» or «paid»: what makes it \
final is reconciling it with the bank statement.
- The price of a line is without taxes unless its tax is included in the price. The \
taxes are chosen in each line and come from the product, the account or the fiscal \
position of the contact.
- The analytic distribution of a line says which project or work bears the cost.

Stock
- A transfer moves products between two locations: receipt, delivery or internal. \
Nothing moves until it is validated. If less has been moved, a backorder keeps the \
rest.
- «On hand» is what there is now; «forecasted» adds what is to come and takes away \
what has to go out.
- To correct a quantity: a physical inventory (count, then apply).
- A transfer that was validated by mistake is not deleted: «Return» in that same \
transfer makes the opposite one, which has to be validated too.
- A product has its type (goods, service), its price, its cost and its taxes. Its \
variants are for its sizes or colours.

Work
- CRM: an opportunity is dragged from stage to stage, and it ends won or lost, with \
its reason. Its next step is an activity.
- Projects: a task has a stage, assignees and a deadline; it can have subtasks and \
hours.
- Employees and users are two things: the employee is the file of the person, and the \
user is who logs in. An employee is linked to its user in the file.
- Users: Settings › Users. Their rights are chosen by an administrator, app by app. \
Who does not get in: the same screen can send them an e-mail to choose another \
password; archiving a user cuts their access and keeps what they did.
- Time off: the employee asks for it, and the manager or human resources approve it. \
The days left come from what has been allocated.
- Attendances: clocking in and out is the round button at the top, if the user has it.
- Maintenance: a request for an equipment, with its team, its day and its stage.
</odoo>
"""
