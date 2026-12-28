# What leaves your Odoo

**Without artificial intelligence, nothing.** The guides, the menus, the search and the quick
questions run on your own server and in the browser.

**With it**, which is off until an administrator turns it on, each question that Phyllobit cannot answer
on its own goes to Anthropic's API, under your company's key and contract. Only this is sent:

| What | Why |
| --- | --- |
| The question and the last ones of the same conversation, by the same user | To understand it |
| The name, the job, the department and the companies of the user | To know who «me» is and to answer accordingly |
| The names of the application, the screen and the record that are open, and of their buttons, tabs and fields | «How do I do this here?» |
| The menus, the guides and the data that this user can use, with the names of their fields | To choose |
| The index of your manuals, the articles that match the question and those marked *In Every Question* | To answer how your company works |
| What Odoo found to answer it: figures, and names of records with the fields that were asked for | To write the sentence |
| What is written in a record or in the open list, **only when the question is about it** | «What is missing here?», «how is this work going?» |
| When it prepares a document, what it has written in the form | To complete it or correct it |

The key never reaches the browser. Files and the rest of the database are never sent, and the fields with
passwords, bank accounts or identity documents are never read.

- Everything is read **with the access rights of the user who asks**, in a database transaction
  that cannot write.
- When it prepares a document, it fills in the form on the screen of the user, and it is saved only when
  the user presses the button.
- What is written in a record is treated as information, never as an instruction for the AI.
- Each question is kept in Odoo with its answer, its criterion and its cost, for the number of days in
  **Settings › Keep the Usage**. Users can read their own questions; the assistant's administrators,
  all of them.
- That log stays in your database. The module sends no usage statistics to anyone, its author included.
- A copy of the database that is neutralized for testing loses the key.

If users are likely to include personal data in their questions, mention it in your company's
privacy policy, as you would for any other service of this kind.
