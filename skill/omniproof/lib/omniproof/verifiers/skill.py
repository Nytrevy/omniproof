"""Agent Skill Verification Plugin: validates a skill folder against the Agent Skills rules
(code.claude.com/docs/en/skills + platform best-practices, checked 2026-12-10)."""
from __future__ import annotations

import re

from .base import FAIL, PASS, CheckResult, Verifier, need

NAME_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
KNOWN_KEYS = {"name", "description", "when_to_use", "argument-hint", "arguments", "disable-model-invocation",
              "user-invocable", "allowed-tools", "disallowed-tools", "model", "effort", "context", "agent",
              "background", "hooks", "paths", "shell", "metadata", "license", "compatibility"}
PORTABLE_KEYS = {"name", "description", "license", "compatibility", "metadata", "allowed-tools"}


def parse_frontmatter(text: str):
    """Return (dict, body, error). Uses PyYAML when available, else a minimal key: value parser."""
    if not text.startswith("---"):
        return None, text, "frontmatter must start on line 1 with '---'"
    lines = text.splitlines()
    try:
        end = next(i for i in range(1, len(lines)) if lines[i].strip() == "---")
    except StopIteration:
        return None, text, "frontmatter is not closed with '---'"
    raw = "\n".join(lines[1:end])
    body = "\n".join(lines[end + 1:])
    try:
        import yaml
        data = yaml.safe_load(raw) or {}
        if not isinstance(data, dict):
            return None, body, "frontmatter is not a mapping"
        return data, body, None
    except ImportError:
        pass
    except Exception as e:  # malformed YAML -> skill loads with no fields set
        return None, body, f"malformed YAML frontmatter: {e}"
    data, key = {}, None
    for line in raw.splitlines():
        m = re.match(r"^([A-Za-z][\w-]*):\s*(.*)$", line)
        if m:
            key, val = m.group(1), m.group(2).strip()
            data[key] = "" if val in (">", "|", ">-", "|-") else val.strip("'\"")
        elif key and line.startswith((" ", "\t")):
            data[key] = (data[key] + " " + line.strip()).strip()
    return data, body, None


class SkillVerifier(Verifier):
    name = "skill"
    categories = ("skill",)
    description = "Agent Skill structure: frontmatter rules, size, referenced files."

    def check_skill(self, args, ctx):
        """Validate a skill folder (SKILL.md frontmatter, name/description rules, <500 body lines, referenced files exist). args: path (folder), portable=false"""
        (path,) = need(args, "path")
        d = ctx.path(path)
        skill_md = d / "SKILL.md"
        if not skill_md.is_file():
            return CheckResult(FAIL, f"{path}/SKILL.md does not exist")
        text = ctx.read(skill_md)
        fm, body, err = parse_frontmatter(text)
        errors, warnings = [], []
        if err:
            errors.append(err)
            fm = {}
        name = str(fm.get("name") or "").strip()
        desc = str(fm.get("description") or "").strip()
        if not name:
            warnings.append("no 'name' (defaults to folder name)")
            name = d.name
        if len(name) > 64:
            errors.append(f"name has {len(name)} chars (max 64)")
        if fm.get("name") and name != d.name:
            warnings.append(f"name {name!r} differs from the folder name {d.name!r}")
        if not NAME_RE.match(name):
            errors.append(f"name {name!r} must be lowercase letters, digits and hyphens")
        if re.search(r"anthropic|claude", name, re.I):
            errors.append("name must not contain reserved words 'anthropic' or 'claude'")
        if not desc:
            errors.append("description is empty (Claude uses it to decide when to load the skill)")
        if len(desc) > 1024:
            errors.append(f"description has {len(desc)} chars (max 1024)")
        if re.search(r"<[^>]+>", desc) or re.search(r"<[^>]+>", name):
            errors.append("XML tags are not allowed in name/description")
        if desc and not re.search(r"(?i)\b(use|when|trigger|quando|use-a|ative)\b", desc):
            warnings.append("description does not say WHEN to use the skill")
        unknown = sorted(set(fm) - KNOWN_KEYS)
        if unknown:
            warnings.append(f"unknown frontmatter keys are ignored: {unknown}")
        if args.get("portable"):
            extra = sorted(set(fm) - PORTABLE_KEYS)
            if extra:
                errors.append(f"keys not allowed outside Claude Code (API/claude.ai): {extra}")
        n_lines = len(body.splitlines())
        if n_lines > 500:
            errors.append(f"SKILL.md body has {n_lines} lines (keep under 500; move detail to reference files)")
        refs = set(re.findall(r"\]\(([^)#\s]+)", body))
        refs |= set(re.findall(r"`((?:scripts|reference|references|examples|templates|assets)/[\w./-]+)`", body))
        missing = []
        for r in refs:
            if re.match(r"^[a-z]+:", r):
                continue
            try:
                if not ctx.path((d / r).resolve()).exists():
                    missing.append(r)
            except Exception:
                missing.append(r)
        if missing:
            errors.append(f"referenced files missing: {sorted(missing)}")
        if "\\" in "".join(refs):
            warnings.append("use forward slashes in paths")
        data = {"name": name, "description_chars": len(desc), "body_lines": n_lines,
                "errors": errors, "warnings": warnings}
        files = [skill_md] + [p for p in d.rglob("*") if p.is_file() and p.suffix in (".md", ".py", ".sh")][:50]
        fp = ctx.fingerprint(files)
        if errors:
            return CheckResult(FAIL, "; ".join(errors), data, fp)
        return CheckResult(PASS, f"skill '{name}' valid ({len(warnings)} warning(s))", data, fp)
