"""The plugin folder and the manifests of the three agents."""
import json
from pathlib import Path
import re
import struct
import unittest

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / "plugins/webapp7"
SKILL = PLUGIN / "skills/webapp7"
# Text and an icon. An installation receives these files and no others.
FILES = {
    "LICENSE", "README.md", "assets/icon.png", "plugin.json", ".claude-plugin/plugin.json", ".codex-plugin/plugin.json",
    "skills/webapp7/SKILL.md", "skills/webapp7/agents/openai.yaml",
    *(f"skills/webapp7/references/{name}.md" for name in ("cache-gate", "frameworks", "motion", "pwa", "starter", "webapp-principles")),
}


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


class PluginTests(unittest.TestCase):
    def setUp(self):
        self.agy = load(PLUGIN / "plugin.json")
        self.claude = load(PLUGIN / ".claude-plugin/plugin.json")
        self.codex = load(PLUGIN / ".codex-plugin/plugin.json")

    def test_only_text_and_an_icon(self):
        self.assertEqual({file.relative_to(PLUGIN).as_posix() for file in PLUGIN.rglob("*") if file.is_file()}, FILES)
        self.assertEqual((PLUGIN / "LICENSE").read_bytes(), (ROOT / "LICENSE").read_bytes())
        self.assertTrue((ROOT / "LICENSE").read_text(encoding="utf-8").startswith("MIT License\n\nCopyright (c) 2026 Technoetic\n"))

    def test_the_manifests_agree(self):
        claude, codex = load(ROOT / ".claude-plugin/marketplace.json"), load(ROOT / ".agents/plugins/marketplace.json")
        self.assertEqual((claude["name"], codex["name"]), ("technoetic-webapp7",) * 2)
        (first,), (second,) = claude["plugins"], codex["plugins"]
        self.assertEqual((first["source"], second["source"]), ("./plugins/webapp7", {"source": "local", "path": "./plugins/webapp7"}))
        self.assertEqual(second["policy"], {"installation": "AVAILABLE", "authentication": "ON_INSTALL"})
        self.assertRegex(first["version"], r"^\d+\.\d+\.\d+$")
        for manifest in (self.agy, self.claude, self.codex):
            self.assertEqual((manifest["name"], manifest["version"], manifest["description"]), ("webapp7", first["version"], first["description"]))
            self.assertEqual((manifest["license"], manifest["repository"]), ("MIT", "https://github.com/Technoetic/webapp7"))
        self.assertEqual({first["name"], second["name"]}, {"webapp7"})
        self.assertLessEqual(len(first["description"]), 1024)

    def test_every_agent_finds_the_icon_and_the_skill(self):
        # Codex silently ignores paths that do not begin with "./".
        look = self.codex["interface"]
        self.assertEqual({self.agy["logo"], self.claude["icon"], look["logo"], look["composerIcon"]}, {"./assets/icon.png"})
        self.assertEqual(self.codex["skills"], "./skills/")
        self.assertEqual([file.parent for file in PLUGIN.glob("skills/*/SKILL.md")], [SKILL])
        self.assertRegex((SKILL / "SKILL.md").read_text(encoding="utf-8"), r'\A---\nname: webapp7\ndescription: "[^"\n]+"\n---\n')
        data = (PLUGIN / "assets/icon.png").read_bytes()
        width, height = struct.unpack(">II", data[16:24])
        self.assertEqual((data[:8], width), (b"\x89PNG\r\n\x1a\n", height))
        self.assertTrue(512 <= width <= 2048 and len(data) < 200_000)

    def test_the_examples_call_this_skill(self):
        lines = (SKILL / "agents/openai.yaml").read_text(encoding="utf-8").splitlines()
        self.assertEqual(lines[0], "interface:")
        texts = dict(re.fullmatch(r'  ([a-z_]+): "([^"]+)"', line).groups() for line in lines[1:])
        self.assertEqual(set(texts), {"display_name", "short_description", "default_prompt"})
        prompt, = self.agy["suggestedPrompts"]
        self.assertEqual(self.codex["interface"]["defaultPrompt"], [prompt])
        self.assertEqual(texts["default_prompt"], "$webapp7:webapp7 " + prompt)
        self.assertEqual(texts["short_description"], self.codex["interface"]["shortDescription"])


if __name__ == "__main__":
    unittest.main()
