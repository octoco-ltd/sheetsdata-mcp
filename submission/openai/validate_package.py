#!/usr/bin/env python3
"""Build and check the SheetsData plugin ZIP for OpenAI's plugin directory.

OpenAI publishes no validator or CLI for plugin packages: the portal validates
on upload. This script checks the rules OpenAI documents, read 2026-12-23 from

  https://developers.openai.com/plugins/deploy/submission         (manifest fields, limits)
  https://developers.openai.com/plugins/deploy/submission-errors  (error codes, final-submission rules)
  https://developers.openai.com/plugins/plugin-guidelines         (listing text)

and the mcp.json shape of Agent Plugins 1.1.0 (https://agent-plugins.org/schemas/1.1.0/),
the first version that allows the per-server ``extensions`` object OpenAI's own
example uses. Each finding names the OpenAI error code it stands for.

  python3 validate_package.py            # build the ZIP from the source folder, then check it
  python3 validate_package.py --check    # check the existing ZIP only

Exit status 1 when an upload or final-submission rule fails. "Dashboard" items
are things the ZIP cannot carry or that are entered in the portal; they are
listed, not failed. Stdlib only.
"""

from __future__ import annotations

import argparse
import io
import json
import re
import struct
import sys
import unicodedata
import zipfile
from pathlib import Path, PurePosixPath

HERE = Path(__file__).resolve().parent
SOURCE = HERE / "sheetsdata-openai-plugin"
ZIP_PATH = HERE / "sheetsdata-openai-plugin.zip"

PLUGIN_SCHEMA = "https://agent-plugins.org/schemas/1.0.0/plugin.schema.json"
MCP_SCHEMAS = {
    "https://agent-plugins.org/schemas/1.0.0/mcp.schema.json",
    "https://agent-plugins.org/schemas/1.1.0/mcp.schema.json",
}
CATEGORIES = {
    "Productivity", "Creativity", "Developer Tools", "Business & Operations",
    "Data & Analytics", "Communication", "Education & Research", "Security",
    "Finance", "Healthcare", "Travel", "Entertainment", "Other",
}
SEMVER = re.compile(
    r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)"
    r"(?:-[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*)?(?:\+[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*)?$"
)
HEX_COLOR = re.compile(r"^#[0-9A-Fa-f]{6}$")
# A fixed timestamp keeps the ZIP byte-identical across builds.
ZIP_DATE = (2026, 12, 23, 0, 0, 0)


class Report:
    def __init__(self) -> None:
        self.errors: list[str] = []
        self.dashboard: list[str] = []
        self.passed = 0

    def check(self, ok: bool, code: str, message: str) -> None:
        if ok:
            self.passed += 1
        else:
            self.errors.append(f"{code}: {message}")

    def todo(self, message: str) -> None:
        self.dashboard.append(message)


def supported_text(value: str, *, single_line: bool) -> bool:
    """No control characters (bar \\n where line breaks are allowed),
    no U+2028/U+2029, no invisible format characters."""
    for ch in value:
        if ch == "\n" and not single_line:
            continue
        if unicodedata.category(ch) in {"Cc", "Cf", "Zl", "Zp"}:
            return False
    return bool(value.strip())


def https_url(value: object) -> bool:
    return (
        isinstance(value, str)
        and re.fullmatch(r"https://[^\s/@#?]+(?:/[^\s#]*)?", value) is not None
        and "@" not in value.split("/")[2]
    )


def luminance(hex_color: str) -> float:
    def channel(c: int) -> float:
        s = c / 255
        return s / 12.92 if s <= 0.03928 else ((s + 0.055) / 1.055) ** 2.4

    r, g, b = (int(hex_color[i : i + 2], 16) for i in (1, 3, 5))
    return 0.2126 * channel(r) + 0.7152 * channel(g) + 0.0722 * channel(b)


def contrast(a: str, b: str) -> float:
    la, lb = sorted((luminance(a), luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def png_size(data: bytes) -> tuple[int, int] | None:
    if data[:8] != b"\x89PNG\r\n\x1a\n" or data[12:16] != b"IHDR":
        return None
    return struct.unpack(">II", data[16:24])


def build_zip() -> None:
    files = sorted(
        p for p in SOURCE.rglob("*")
        if p.is_file() and p.name != ".DS_Store"
    )
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as zf:
        for path in files:
            info = zipfile.ZipInfo(path.relative_to(SOURCE).as_posix(), ZIP_DATE)
            info.external_attr = 0o644 << 16
            info.compress_type = zipfile.ZIP_DEFLATED
            zf.writestr(info, path.read_bytes())
    ZIP_PATH.write_bytes(buffer.getvalue())


def check_archive(zf: zipfile.ZipFile, r: Report) -> dict[str, bytes]:
    names = zf.namelist()
    r.check(bool(names), "archive_empty", "the ZIP has no entries")
    r.check(len(names) <= 5000, "archive_too_many_entries", "more than 5,000 entries")
    r.check(ZIP_PATH.stat().st_size <= 100 * 2**20, "archive_too_large", "ZIP over 100 MB")
    files: dict[str, bytes] = {}
    seen: set[str] = set()
    total = 0
    for info in zf.infolist():
        name = info.filename
        parts = name.rstrip("/").split("/")
        r.check(name == name.strip(), "archive_member_path_has_outer_whitespace", name)
        r.check("\\" not in name, "archive_member_path_has_backslash", name)
        r.check(not name.startswith("/"), "archive_member_path_absolute", name)
        r.check("" not in parts, "archive_member_path_has_empty_segment", name)
        r.check(".." not in parts, "archive_member_path_has_parent_segment", name)
        r.check(len(parts) <= 20, "archive_member_path_too_deep", name)
        key = unicodedata.normalize("NFC", name).casefold()
        r.check(key not in seen, "archive_member_path_normalization_collision", name)
        seen.add(key)
        r.check(not info.flag_bits & 0x1, "archive_member_unreadable", f"{name} is encrypted")
        r.check(info.file_size <= 100 * 2**20, "archive_member_too_large", name)
        total += info.file_size
        if not info.is_dir():
            files[name] = zf.read(info)
    r.check(total <= 512 * 2**20, "archive_uncompressed_too_large", "over 512 MiB extracted")
    r.check("plugin.json" in files, "plugin_manifest_missing", "no plugin.json at the ZIP root")
    return files


def check_text(r: Report, code: str, field: str, value: object, limit: int, *, single_line: bool = True, required: bool = True) -> None:
    if value is None and not required:
        return
    r.check(isinstance(value, str) and supported_text(value, single_line=single_line),
            code + "_required" if code.startswith("submission") else code,
            f"{field} must be non-empty supported text{' on one line' if single_line else ''}")
    if isinstance(value, str):
        r.check(len(value) <= limit, code + "_too_long", f"{field} is {len(value)} characters; the limit is {limit}")


def check_image(r: Report, files: dict[str, bytes], field: str, ref: object) -> None:
    r.check(isinstance(ref, str) and ref.startswith("./"), "branding_asset_path_missing_root_prefix", f"{field} must start with ./")
    if not isinstance(ref, str):
        return
    path = str(PurePosixPath(ref))
    r.check(".." not in PurePosixPath(ref).parts, "declared_asset_path_unsafe", f"{field}: {ref}")
    data = files.get(path)
    r.check(data is not None, "declared_asset_file_missing", f"{field}: {ref}")
    if data is None:
        return
    r.check(len(data) <= 5 * 2**20, "image_file_too_large", f"{field} over 5 MiB")
    r.check(path.lower().endswith(".png"), "image_file_format_unsupported", f"{field}: this checker reads PNG only")
    size = png_size(data)
    r.check(size is not None, "raster_image_extension_content_mismatch", f"{field} is not a PNG")
    if size:
        w, h = size
        r.check(w == h, "raster_image_not_square", f"{field} is {w}x{h}")
        r.check(w >= 48, "raster_image_dimensions_too_small", f"{field} is {w}x{h}")
        r.check(w <= 4096, "raster_image_dimensions_too_large", f"{field} is {w}x{h}")


def check_plugin(r: Report, files: dict[str, bytes]) -> None:
    try:
        manifest = json.loads(files["plugin.json"].decode("utf-8"))
    except (KeyError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        r.check(False, "plugin_manifest_json_malformed", str(exc))
        return
    r.check(isinstance(manifest, dict), "plugin_manifest_root_not_object", "plugin.json")
    allowed = {"$schema", "name", "version", "description", "author", "homepage", "repository", "license", "keywords", "extensions"}
    r.check(set(manifest) <= allowed, "agent_plugins_schema", f"unknown top-level keys {sorted(set(manifest) - allowed)}")
    r.check(manifest.get("$schema") == PLUGIN_SCHEMA, "plugin_manifest_missing", f"$schema must be {PLUGIN_SCHEMA}")

    name = manifest.get("name")
    r.check(isinstance(name, str) and re.fullmatch(r"[a-z0-9](?:[a-z0-9]|-(?!-))*", name or "") is not None and len(name) <= 64,
            "plugin_name_format", "name: lowercase letters, digits and single hyphens, at most 64")
    version = manifest.get("version")
    r.check(isinstance(version, str) and SEMVER.fullmatch(version) is not None and len(version) <= 64,
            "plugin_version_not_semver", f"version {version!r}")
    check_text(r, "plugin_description", "description", manifest.get("description"), 1024, single_line=False)

    author = manifest.get("author") or {}
    check_text(r, "plugin_author_name", "author.name", author.get("name"), 120)
    if "email" in author:
        check_text(r, "plugin_author_email", "author.email", author["email"], 320)
    if "url" in author:
        r.check(https_url(author["url"]), "plugin_author_url_not_https", "author.url")
    if "homepage" in manifest:
        r.check(https_url(manifest["homepage"]), "plugin_homepage_format", "homepage")
    r.check(len(manifest.get("keywords", [])) <= 25, "keywords", "at most 25 keywords")

    openai = (manifest.get("extensions") or {}).get("com.openai") or {}
    ui = openai.get("interface") or {}
    r.check(isinstance(ui, dict) and bool(ui), "plugin_interface_wrong_type", "extensions.com.openai.interface missing")
    check_text(r, "submission_display_name", "displayName", ui.get("displayName"), 30)
    check_text(r, "submission_subtitle", "shortDescription", ui.get("shortDescription"), 30)
    check_text(r, "submission_description", "longDescription", ui.get("longDescription"), 4000, single_line=False)
    check_text(r, "submission_developer_name", "developerName", ui.get("developerName"), 80)
    r.check(ui.get("category") in CATEGORIES, "plugin_category_unknown", f"category {ui.get('category')!r}")
    caps = ui.get("capabilities", [])
    r.check(isinstance(caps, list) and len(caps) <= 20, "plugin_capabilities_too_many", "at most 20 capabilities")
    for cap in caps:
        check_text(r, "plugin_capability", "capability", cap, 120)
    for field, code in (("websiteURL", "plugin_website_url"), ("supportURL", "plugin_support_url"),
                        ("privacyPolicyURL", "plugin_privacy_policy_url"), ("termsOfServiceURL", "plugin_terms_of_service_url")):
        value = ui.get(field)
        r.check(https_url(value) and len(value) <= 1024, code + "_format", f"{field} must be an HTTPS URL of at most 1,024 characters")

    prompts = ui.get("defaultPrompt", [])
    prompts = [prompts] if isinstance(prompts, str) else prompts
    r.check(len(prompts) <= 3, "plugin_default_prompt_too_many", "at most 3 starter prompts")
    normalised = [" ".join(unicodedata.normalize("NFKC", p).split()).casefold() for p in prompts]
    r.check(len(set(normalised)) == len(normalised), "plugin_default_prompt_duplicate", "starter prompts repeat")
    for p in prompts:
        check_text(r, "plugin_default_prompt", "starter prompt", p, 128)
        r.check("@" not in p, "plugin_default_prompt_mention", p)

    if "brandColor" in ui:
        c = ui["brandColor"]
        r.check(bool(HEX_COLOR.fullmatch(c)), "plugin_brand_color_format", c)
        r.check(HEX_COLOR.fullmatch(c) is not None and contrast(c, "#FFFFFF") >= 2, "plugin_brand_color_contrast", f"{c} against white")
    if "brandColorDark" in ui:
        c = ui["brandColorDark"]
        r.check(bool(HEX_COLOR.fullmatch(c)), "plugin_brand_color_dark_format", c)
        r.check(HEX_COLOR.fullmatch(c) is not None and contrast(c, "#212121") >= 2, "plugin_brand_color_dark_contrast", f"{c} against #212121")

    r.check("logo" in ui, "plugin_logo_path_missing", "interface.logo")
    r.check("composerIcon" in ui, "plugin_composer_icon_path_missing", "interface.composerIcon")
    for field in ("logo", "composerIcon", "logoDark", "composerIconDark"):
        if field in ui:
            check_image(r, files, field, ui[field])

    review = openai.get("review") or {}
    r.check("test_credentials" not in review and "reviewer_instructions" not in review,
            "review_credentials_in_zip", "the ZIP must not carry test_credentials or reviewer_instructions")
    cases = review.get("test_cases") or {}
    positive, negative = cases.get("positive", []), cases.get("negative", [])
    r.check(len(positive) == 5, "test_cases", f"exactly 5 positive cases, found {len(positive)}")
    r.check(len(negative) == 3, "test_cases", f"exactly 3 negative cases, found {len(negative)}")
    for i, case in enumerate(positive, 1):
        for field in ("description", "prompt", "tools_triggered", "expected_behavior"):
            r.check(isinstance(case.get(field), str) and case[field].strip() != "", "test_cases", f"positive #{i} needs {field}")
        r.check(len(case.get("description", "")) <= 4000, "test_cases", f"positive #{i} description over 4,000")
    for i, case in enumerate(negative, 1):
        for field in ("description", "prompt"):
            r.check(isinstance(case.get(field), str) and case[field].strip() != "", "test_cases", f"negative #{i} needs {field}")
    r.check(isinstance(review.get("commerce", False), bool), "commerce", "review.commerce must be true or false")
    publication = openai.get("publication") or {}
    r.check(bool((publication.get("release_notes") or "").strip()), "release_notes", "publication.release_notes is required for MCP review")
    if not (review.get("demo_recording_url") or "").strip():
        r.todo("demo_recording_url: not in the ZIP. Required for final submission: add it to "
               "review.demo_recording_url and rebuild, or enter it under Review details.")
    else:
        r.check(https_url(review["demo_recording_url"]), "demo_recording_url", "must be an HTTPS URL")

    for skill_dir in sorted({n.split("/")[1] for n in files if n.startswith("skills/") and n.count("/") >= 2}):
        text = files.get(f"skills/{skill_dir}/SKILL.md")
        r.check(text is not None, "skill_manifest_missing", f"skills/{skill_dir}")
        if text is None:
            continue
        match = re.match(r"---\n(.*?)\n---\n(.*)", text.decode("utf-8"), re.S)
        r.check(match is not None, "skill_frontmatter_missing", f"skills/{skill_dir}/SKILL.md")
        if not match:
            continue
        front = dict(line.split(":", 1) for line in match.group(1).splitlines() if ":" in line)
        skill_name = front.get("name", "").strip()
        r.check(bool(skill_name), "skill_name_missing", skill_dir)
        r.check(0 < len(front.get("description", "").strip()) <= 1024, "skill_description_too_long", skill_dir)
        r.check(bool(match.group(2).strip()), "skill_body_empty", skill_dir)
        r.check(len(f"{name}:{skill_name}") <= 64, "skill_identity_too_long", skill_dir)
    r.check(any(n.startswith("skills/") and n.endswith("/SKILL.md") for n in files),
            "plugin_runtime_surface_missing", "a public submission ZIP needs at least one valid skill")


def check_mcp(r: Report, files: dict[str, bytes]) -> None:
    try:
        config = json.loads(files["mcp.json"].decode("utf-8"))
    except KeyError:
        r.check(False, "mcp_manifest_missing", "no mcp.json at the ZIP root")
        return
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        r.check(False, "mcp_manifest_json_malformed", str(exc))
        return
    r.check(config.get("$schema") in MCP_SCHEMAS, "agent_plugins_schema", "mcp.json $schema")
    servers = config.get("mcpServers")
    r.check(isinstance(servers, dict), "mcp_servers_wrong_type", "mcpServers must be an object")
    servers = servers or {}
    r.check(len(servers) == 1, "test_cases", "plugin-level test cases need exactly one MCP server")
    for key, server in servers.items():
        allowed = {"type", "url", "headers", "extensions"}
        r.check(set(server) <= allowed, "agent_plugins_schema", f"{key}: unknown keys {sorted(set(server) - allowed)}")
        r.check(server.get("type") == "streamable-http", "agent_plugins_schema", f"{key}: type must be streamable-http")
        r.check(https_url(server.get("url")), "remote_mcp_url", f"{key}: url must be a public HTTPS URL")
        r.check(not server.get("headers"), "mcp_auth_incomplete", f"{key}: public submissions allow no server headers")
        auth = ((server.get("extensions") or {}).get("com.openai") or {}).get("auth") or {}
        kind = auth.get("type")
        r.check(kind in {"none", "oauth", "mixed"}, "mcp_auth_incomplete", f"{key}: auth.type")
        if kind in {"oauth", "mixed"}:
            for field in ("authorizationUrl", "tokenUrl"):
                r.check(https_url(auth.get(field)), "mcp_auth_incomplete", f"{key}: auth.{field} must be HTTPS")
            client = auth.get("client") or {}
            mode = client.get("mode")
            r.check(mode in {"provided", "dcr", "cimd"}, "mcp_auth_incomplete", f"{key}: auth.client.mode")
            if mode == "dcr":
                r.check(https_url(auth.get("registrationUrl")), "mcp_auth_incomplete", f"{key}: dcr needs registrationUrl")
                r.check(set(client) == {"mode"}, "mcp_auth_incomplete", f"{key}: dcr client holds only mode")
            if mode == "cimd":
                r.check(set(client) == {"mode"}, "mcp_auth_incomplete", f"{key}: cimd client holds only mode")
            if mode == "provided":
                r.check(bool(client.get("clientId")), "mcp_auth_incomplete", f"{key}: provided needs clientId")
            for field in ("resource", "authorizationServerBase", "oidcConfigurationUrl", "oidcUserinfoEndpoint"):
                if field in auth:
                    r.check(https_url(auth[field]), "mcp_auth_incomplete", f"{key}: auth.{field} must be HTTPS")
            for scope in auth.get("baseScopes", []):
                r.check(isinstance(scope, str) and scope.strip() != "", "mcp_auth_incomplete", f"{key}: empty scope")
        r.check(not re.search(r'"(?:clientSecret|client_secret|privateKey|apiKey|accessToken)"', json.dumps(server)),
                "secrets_in_zip", f"{key}: no secrets in the ZIP")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--check", action="store_true", help="check the existing ZIP without rebuilding it")
    args = parser.parse_args()
    if not args.check:
        build_zip()
    r = Report()
    with zipfile.ZipFile(ZIP_PATH) as zf:
        r.check(zf.testzip() is None, "archive_format_not_zip", "a member fails its CRC")
        files = check_archive(zf, r)
    if "plugin.json" in files:
        check_plugin(r, files)
    check_mcp(r, files)
    for item in ("domain verification (/.well-known/openai-apps-challenge on the MCP host)",
                 "a successful, current tool scan after connecting the server",
                 "an annotation justification for each tool (see REPORT.md, item 5)",
                 "reviewer credentials under Review details",
                 "the policy attestations on Submit for review"):
        r.todo(item)
    print(f"{ZIP_PATH.name}: {len(files)} files, {ZIP_PATH.stat().st_size} bytes")
    print(f"{r.passed} checks passed, {len(r.errors)} failed")
    for e in r.errors:
        print(f"  FAIL {e}")
    print("Done in the dashboard, not in the ZIP:")
    for item in r.dashboard:
        print(f"  TODO {item}")
    return 1 if r.errors else 0


if __name__ == "__main__":
    sys.exit(main())
