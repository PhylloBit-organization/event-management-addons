# Copyright 2026 Phyllobit Technologies
# License OPL-1 (see the LICENSE file for full copyright and licensing details).
{
    "name": "Phyllobit AI Assistant: Events",
    "summary": "Phyllobit for companies that rent equipment for events: NFC tags, "
    "vendor bills read with AI and the hours of the staff",
    "version": "18.0.1.0.0",
    "category": "Productivity",
    "author": "Phyllobit Technologies",
    "maintainer": "Phyllobit Technologies",
    "license": "OPL-1",
    # What explains a module that is not installed is loaded, but nobody sees it.
    "depends": ["phyllobit_ai_assistant"],
    "data": ["data/guides.xml", "data/assistant.xml", "data/knowledge.xml"],
    "auto_install": True,
}
