import glob
import json
import os

from frappe.tests.utils import FrappeTestCase

APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PREFIX = "rig_"


def get_legacy_names():
    with open(os.path.join(APP, "tests", "legacy_custom_fields.txt")) as legacy_file:
        return {line.strip() for line in legacy_file if line.strip()}


def get_custom_fields():
    """[(file, Custom Field name, fieldname)] of every custom/*.json of the app."""
    found = []
    for path in sorted(glob.glob(os.path.join(APP, "**", "custom", "*.json"), recursive=True)):
        with open(path) as json_file:
            for field in json.load(json_file).get("custom_fields", []):
                found.append((os.path.relpath(path, APP), field["name"], field["fieldname"]))
    return found


class TestCustomFieldNaming(FrappeTestCase):
    """Every Custom Field of this app is named rig_<name> (#308). docs/ai/architecture.md has the rule."""

    def test_new_fields_have_the_prefix(self):
        legacy = get_legacy_names()
        bad = [(path, name) for path, name, fieldname in get_custom_fields()
            if not fieldname.startswith(PREFIX) and name not in legacy]
        self.assertEqual(bad, [], "Custom Field without the {} prefix. Rename it, do not add it to the legacy list.".format(
            PREFIX))

    def test_legacy_list_has_no_stale_line(self):
        """A migrated or deleted field must leave the list, so that the list only gets shorter."""
        unprefixed = {name for _path, name, fieldname in get_custom_fields() if not fieldname.startswith(PREFIX)}
        self.assertEqual(sorted(get_legacy_names() - unprefixed), [])

    def test_warehouse_is_fully_migrated(self):
        self.assertEqual([name for name in get_legacy_names() if name.startswith("Warehouse-")], [])
