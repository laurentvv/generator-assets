#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Lint tests for the agent-facing skill (.agents/skills/generator-assets).

Pattern ported from Spiffy Asset Studio's tests/test_community_skills.py
(MIT, (c) 2026 JaySpiffy): skills rot silently — broken relative links,
missing frontmatter, references that no longer exist. Three cheap checks
turn the skill into a regression-tested artifact.

Deliberately NOT enforced (would fail today, tracked as a chantier): the
<4 KB entry budget — our SKILL.md is a routing table ~28 KB and the split
into thin-entry + references is a separate, user-approved refactor.
"""

import re
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent / ".agents" / "skills" / "generator-assets"

_MD_LINK = re.compile(r"\[[^\]]+\]\(([^)#\s]+)(?:#[^)]*)?\)")


def _skill_markdown_files():
    files = sorted(SKILL_DIR.rglob("*.md"))
    assert files, "skill markdown files went missing"
    return files


def test_skillmd_has_frontmatter_with_name_and_description():
    text = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
    assert text.startswith("---\n"), "SKILL.md must start with a YAML frontmatter block"
    frontmatter = text.split("---", 2)[1]
    assert re.search(r"^name:\s*\S", frontmatter, re.M), "frontmatter must declare name:"
    assert re.search(r"^description:\s*\S", frontmatter, re.M), "frontmatter must declare description:"


def test_every_relative_markdown_link_resolves():
    """No rot: every relative .md link inside the skill must point at a real file."""
    broken = []
    for md in _skill_markdown_files():
        for target in _MD_LINK.findall(md.read_text(encoding="utf-8")):
            if "://" in target or target.startswith("/"):
                continue  # absolute/external links out of scope
            resolved = (md.parent / target).resolve()
            if not resolved.is_file():
                broken.append(f"{md.relative_to(SKILL_DIR)} -> {target}")
    assert not broken, f"broken relative markdown links: {broken}"


def test_references_folder_files_are_linked_from_skillmd():
    """Every reference doc must be reachable from SKILL.md (no orphan references):
    either a markdown link or an inline-code path mention."""
    skill_text = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
    linked = set(_MD_LINK.findall(skill_text)) | set(re.findall(r"`(references/[\w./-]+\.md)`", skill_text))
    for ref in sorted((SKILL_DIR / "references").glob("*.md")):
        rel = f"references/{ref.name}"
        assert rel in linked, f"orphan reference (not mentioned from SKILL.md): {rel}"


def test_skill_guardrails_mention_the_load_check():
    """The mandatory system-load guardrail (AGENTS.md rule) must stay documented
    where the agent actually reads — the skill."""
    text = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
    assert "check_charge_systeme" in text, "SKILL.md must document the load pre-check gate"
