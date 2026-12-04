"""Regression tests for Cargo metadata reachability in desktop-sbom."""

import importlib.util
import os
import unittest


PATH = os.path.join(os.path.dirname(__file__), "desktop-sbom.py")
SPEC = importlib.util.spec_from_file_location("desktop_sbom", PATH)
desktop_sbom = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(desktop_sbom)


def metadata(enable_chrono=False):
    root = {"id": "root", "name": "lightagent-desktop", "version": "0.6.0", "source": None, "dependencies": [], "features": {}}
    middle = {
        "id": "middle", "name": "serde_with", "version": "3.24.0", "source": "registry", "features": {"chrono": ["dep:chrono_0_4"]},
        "dependencies": [{"name": "chrono", "rename": "chrono_0_4", "optional": True}],
    }
    chrono = {"id": "chrono", "name": "chrono", "version": "0.4.45", "source": "registry", "dependencies": [], "features": {}}
    return {
        "packages": [root, middle, chrono],
        "resolve": {"nodes": [
            {"id": "root", "features": [], "deps": [{"name": "middle", "pkg": "middle", "dep_kinds": [{"kind": None}]}]},
            {"id": "middle", "features": ["chrono"] if enable_chrono else [],
             "deps": [{"name": "chrono_0_4", "pkg": "chrono", "dep_kinds": [{"kind": None}]}]},
            {"id": "chrono", "features": [], "deps": []},
        ]},
    }


class OptionalDependencyReachabilityTests(unittest.TestCase):
    def test_inactive_optional_dependency_is_not_linked(self):
        graph = metadata()
        self.assertEqual({p["name"] for p in desktop_sbom.linked(graph, "lightagent-desktop")},
                         {"lightagent-desktop", "serde_with"})
        self.assertIsNone(desktop_sbom.shortest_path(graph, "lightagent-desktop", "chrono"))

    def test_enabled_optional_dependency_is_linked(self):
        graph = metadata(enable_chrono=True)
        self.assertEqual({p["name"] for p in desktop_sbom.linked(graph, "lightagent-desktop")},
                         {"chrono", "lightagent-desktop", "serde_with"})
        self.assertEqual(desktop_sbom.shortest_path(graph, "lightagent-desktop", "chrono"),
                         ["lightagent-desktop@0.6.0", "serde_with@3.24.0", "chrono@0.4.45"])


if __name__ == "__main__":
    unittest.main()
