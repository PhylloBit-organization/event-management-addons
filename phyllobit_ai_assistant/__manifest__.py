# Copyright 2026 Phyllobit Technologies
# License OPL-1 (see the LICENSE file for full copyright and licensing details).
{
    "name": "Phyllobit AI Assistant",
    "summary": "The assistant that guides users inside Odoo: it points at each button, "
    "answers their questions and prepares documents for them to review",
    # The store asks to say here, too, what goes to an outside service.
    # pylint: disable-next=manifest-deprecated-key
    "description": """
Phyllobit AI Assistant
======================

Phyllobit shows, on the real screen, how each task is done in Odoo.

External service: none by default. The guides, the menus and the quick questions run
on your own server. Artificial intelligence is optional and off until an
administrator turns it on. With it, what Phyllobit cannot answer by itself is sent to
the API of Anthropic with your own key: the question and the last ones of the
conversation; the name, job and company of the user; the names of their menus and of
the buttons and fields on the screen; the articles of your manuals that match it; and
what Odoo found to answer it. What is written in a record or in a list is only read
when the question needs it. Nothing else is sent, and the module sends no usage
statistics to anyone.
""",
    "version": "18.0.1.2.0",
    "category": "Productivity",
    # Phyllobit's own module, with its own author and license (as the theme).
    # pylint: disable-next=manifest-required-author
    "author": "Phyllobit Technologies",
    "maintainer": "Phyllobit Technologies",
    # pylint: disable-next=license-allowed
    "license": "OPL-1",
    "depends": ["base_setup", "web"],
    "images": [
        "static/description/banner.png",
        "static/description/assistant_screenshot.png",
        "static/description/panel.png",
        "static/description/prepare.png",
        "static/description/answer.png",
        "static/description/tour.png",
        "static/description/recorder.png",
        "static/description/overview.png",
        "static/description/devices.png",
    ],
    "data": [
        "security/assistant_groups.xml",
        "security/ir.model.access.csv",
        "security/assistant_rules.xml",
        "data/parameters.xml",
        "data/guides.xml",
        "data/assistant.xml",
        "wizards/ai_guide_paste_views.xml",
        "wizards/ai_knowledge_import_views.xml",
        "wizards/ai_teach_views.xml",
        "views/ai_guide_run_views.xml",
        "views/ai_guide_views.xml",
        "views/ai_knowledge_views.xml",
        "views/ai_query_views.xml",
        "views/ai_data_model_views.xml",
        "views/ai_question_views.xml",
        "views/ai_log_views.xml",
        "views/ai_overview_views.xml",
        "views/res_config_settings_views.xml",
        "views/menus.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "phyllobit_ai_assistant/static/src/scss/assistant_variables.scss",
            "phyllobit_ai_assistant/static/src/scss/frog_pieces.scss",
            "phyllobit_ai_assistant/static/src/core/**/*",
            "phyllobit_ai_assistant/static/src/engine/**/*",
            "phyllobit_ai_assistant/static/src/frog/**/*",
            "phyllobit_ai_assistant/static/src/panel/**/*",
            "phyllobit_ai_assistant/static/src/chat/**/*",
            "phyllobit_ai_assistant/static/src/recorder/**/*",
            "phyllobit_ai_assistant/static/src/systray/**/*",
            "phyllobit_ai_assistant/static/src/assistant/**/*",
            "phyllobit_ai_assistant/static/src/overview/**/*",
            "phyllobit_ai_assistant/static/src/backend/**/*",
        ],
        # The engine doing the guides by itself, for the tests.
        "web.assets_tests": [
            "phyllobit_ai_assistant/static/tests/guide_player.js",
        ],
    },
    "application": True,
}
