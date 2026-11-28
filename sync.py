#!/usr/bin/env python3
"""Sync GitHub profile README and portfolio from projects.json.

Render only the content between SYNC markers, so all hand-tuned layout outside
them stays byte-for-byte unchanged.

Usage:
  python sync.py --projects projects.json --readme README.md --check-api
  python sync.py --projects projects.json --html portfolio/index.html
  python sync.py --projects projects.json --readme README.md --html portfolio/index.html --dry-run

--check-api queries the GitHub API, appends newly created public repos to
projects.json with a basic generated entry, then renders. Requires a token
via GITHUB_TOKEN env or --token (unauthenticated also works, lower rate limit).
"""

import argparse
import html
import json
import os
import re
import sys
import urllib.error
import urllib.request

OWNER = "yukhughkui"
REPO_URL = "https://github.com/{owner}/{repo}"
SITE = "https://yukhughkui.github.io/"


def load_json(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def save_json(path, data):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")


def read_file(path):
    with open(path, "r", encoding="utf-8", newline="") as f:
        return f.read()


def write_file(path, text):
    # Preserve the file's original line ending style (CRLF or LF).
    with open(path, "r", encoding="utf-8", newline="") as f:
        original = f.read()
    newline = "\r\n" if "\r\n" in original else "\n"
    text = text.replace("\r\n", "\n").replace("\n", newline)
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(text)


def replace_block(text, start_marker, end_marker, new_content):
    """Replace text between two unique marker lines, leaving markers intact."""
    start = text.index(start_marker) + len(start_marker)
    end = text.index(end_marker, start)
    return text[:start] + new_content + text[end:]


def replace_inline(text, start_marker, end_marker, new_content):
    """Replace inline text between two markers on the same line."""
    start = text.index(start_marker) + len(start_marker)
    end = text.index(end_marker, start)
    return text[:start] + new_content + text[end:]


def esc(s):
    return html.escape(s, quote=False)


def guess_cat(repo, description, language):
    text = ((repo or "") + " " + (description or "")).lower()
    lang = language or ""
    if any(k in text for k in ("汉化", "逆向", "crack", "mod", "贴图")):
        return "reverse"
    if any(k in text for k in ("game", "游戏", "play", "puzzle", "arcade")):
        return "games"
    if any(k in text for k in ("检测", "分类", "识别", "模型", "yolo", "cnn", "pca", "deep learning", "detection")):
        return "vision"
    if lang in ("Kotlin", "Java", "Swift") or "android" in text or "安卓" in text:
        return "mobile"
    if lang in ("Python", "Jupyter Notebook") or any(k in text for k in ("脚本", "自动化", "归档", "备份", "whisper")):
        return "tools"
    return "web"


def make_summary(description, limit=130):
    if not description:
        return "一个新项目，正在整理介绍。"
    description = re.sub(r"\s+", " ", description).strip()
    return description if len(description) <= limit else description[:limit].rstrip("，。、 ") + "……"


def fetch_repos(token=None):
    url = "https://api.github.com/users/{}/repos?per_page=100&type=owner&sort=created&direction=desc".format(OWNER)
    req = urllib.request.Request(url)
    req.add_header("User-Agent", "profile-sync")
    req.add_header("Accept", "application/vnd.github+json")
    if token:
        req.add_header("Authorization", "Bearer " + token)
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def check_new_repos(data, token=None):
    """Append newly created public repos to projects.json. Returns added names."""
    try:
        repos = fetch_repos(token)
    except Exception as exc:
        print("WARN: GitHub API unavailable, skipping new-repo detection: {}".format(exc), file=sys.stderr)
        return []

    known = {p["repo"].lower() for p in data["projects"]}
    known |= {name.lower() for name in data.get("exclude", [])}
    added = []
    for repo in repos:
        name = repo["name"]
        if name.lower() in known or repo.get("fork") or repo.get("private") or repo.get("archived"):
            continue
        if repo.get("name") in ("yukhughkui", "yukhughkui.github.io"):
            continue
        desc = repo.get("description") or ""
        lang = repo.get("language") or "HTML"
        cat = guess_cat(name, desc, lang)
        summary = make_summary(desc)
        homepage = (repo.get("homepage") or "").strip()
        links = [{"label": "源码 ↗", "url": REPO_URL.format(owner=OWNER, repo=name)}]
        if homepage.startswith("http"):
            live_label = "在线预览 ↗" if cat in ("web", "vision", "games") else "项目主页 ↗"
            links.append({"label": live_label, "url": homepage, "live": True})
            preview = "[↗]({})".format(homepage)
        else:
            preview = "—"
        data["projects"].append({
            "repo": name,
            "title": name,
            "cat": cat,
            "lang": lang,
            "html_summary": summary,
            "readme_note": summary,
            "readme_tech": lang,
            "tech": [lang],
            "links": links,
            "readme_preview": preview,
            "in_readme": True,
            "auto": True,
        })
        known.add(name.lower())
        added.append(name)
    return added


def render_readme(template, data):
    projects = data["projects"]
    total = len(projects)
    live_count = sum(1 for p in projects if any(l.get("live") for l in p.get("links", [])))

    table_lines = [
        "| 项目 | 一句话 | 技术 | 预览 / 下载 |",
        "| :--- | :--- | :--- | :---: |",
    ]
    for p in projects:
        if not p.get("in_readme", True):
            continue
        title = p.get("readme_title", p["title"])
        table_lines.append("| [{}]({}) | {} | {} | {} |".format(
            title, REPO_URL.format(owner=OWNER, repo=p["repo"]),
            p.get("readme_note", ""), p.get("readme_tech", ""),
            p.get("readme_preview", "—"),
        ))

    out = replace_inline(
        template, "<!-- SYNC:ABOUT_COUNT -->", "<!-- SYNC:ABOUT_COUNT_END -->",
        "\n- 个人作品集：[yukhughkui.github.io]({}) · {} 个项目、{} 个在线预览与说明\n".format(
            SITE, total, live_count),
    )
    out = replace_block(
        out, "<!-- SYNC:TABLE -->", "<!-- SYNC:TABLE_END -->",
        "\n" + "\n".join(table_lines) + "\n",
    )
    out = replace_inline(
        out, "<!-- SYNC:COUNT -->", "<!-- SYNC:COUNT_END -->", str(total),
    )
    return out


def render_card(p, num):
    cls = "card reveal"
    if p.get("style"):
        cls += " " + p["style"]
    parts = []
    parts.append('        <article class="{}" data-cat="{}">'.format(cls, p["cat"]))
    parts.append('          <div class="card-top"><span class="num">{:02d}</span><span class="lang">{}</span></div>'.format(
        num, esc(p.get("lang", "HTML"))))
    parts.append('          <h3><a href="{}" target="_blank" rel="noopener">{}</a></h3>'.format(
        REPO_URL.format(owner=OWNER, repo=p["repo"]), esc(p["title"])))
    parts.append('          <p class="summary">{}</p>'.format(esc(p.get("html_summary", ""))))
    tech = p.get("tech", [])
    if tech:
        parts.append('          <div class="tech">{}</div>'.format(
            "".join("<span>{}</span>".format(esc(t)) for t in tech)))
    links_cls = "links"
    if p.get("links_class"):
        links_cls += " " + p["links_class"]
    link_lines = []
    for link in p.get("links", []):
        cls_attr = ' class="live"' if link.get("live") else ""
        link_lines.append('            <a{} href="{}" target="_blank" rel="noopener">{}</a>'.format(
            cls_attr, link["url"], esc(link["label"])))
    parts.append('          <div class="{}">'.format(links_cls))
    parts.extend(link_lines)
    parts.append('          </div>')
    parts.append('        </article>')
    return "\n".join(parts)


CAT_LABELS = [
    ("web", "网页工具"),
    ("vision", "视觉与模型"),
    ("tools", "本地工具"),
    ("mobile", "移动端"),
    ("reverse", "逆向与汉化"),
    ("games", "网页游戏"),
]


def render_html(template, data):
    projects = data["projects"]
    total = len(projects)
    live_count = sum(1 for p in projects if any(l.get("live") for l in p.get("links", [])))
    counts = {cat: 0 for cat, _ in CAT_LABELS}
    for p in projects:
        if p["cat"] in counts:
            counts[p["cat"]] += 1

    stats = ("\n      <div class=\"stats\">\n"
             "        <div class=\"stat\"><b>{:02d}</b><span>公开作品</span></div>\n"
             "        <div class=\"stat\"><b>{}</b><span>主要语言</span></div>\n"
             "        <div class=\"stat\"><b>{:02d}</b><span>在线预览</span></div>\n"
             "        <div class=\"stat\"><b>{}</b><span>{}</span></div>\n"
             "      </div>\n").format(
                 total, data["stats"]["languages"], live_count,
                 data["stats"]["principle"], data["stats"]["principle_label"])

    filters = ["\n      <div class=\"filters reveal\" role=\"group\" aria-label=\"按类型筛选作品\">"]
    filters.append('        <button type="button" data-filter="all" class="active">全部 <span>{}</span></button>'.format(total))
    for cat, label in CAT_LABELS:
        filters.append('        <button type="button" data-filter="{}">{} <span>{}</span></button>'.format(
            cat, label, counts[cat]))
    filters.append("      </div>\n")

    cards = "\n\n".join(render_card(p, i) for i, p in enumerate(projects, 1))

    out = replace_block(template, "<!-- SYNC:STATS -->", "<!-- SYNC:STATS_END -->", stats)
    out = replace_inline(out, "<!-- SYNC:STRIP_PROJ -->", "<!-- SYNC:STRIP_PROJ_END -->", str(total))
    out = replace_inline(out, "<!-- SYNC:STRIP_LIVE -->", "<!-- SYNC:STRIP_LIVE_END -->", str(live_count))
    out = replace_block(out, "<!-- SYNC:FILTERS -->", "<!-- SYNC:FILTERS_END -->", "\n".join(filters))
    out = replace_block(out, "<!-- SYNC:CARDS -->", "<!-- SYNC:CARDS_END -->", "\n\n" + cards + "\n")
    return out


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--projects", required=True)
    parser.add_argument("--readme")
    parser.add_argument("--html")
    parser.add_argument("--check-api", action="store_true")
    parser.add_argument("--token", default=os.environ.get("GITHUB_TOKEN"))
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    data = load_json(args.projects)

    if args.check_api:
        added = check_new_repos(data, args.token)
        if added:
            print("Added new repos: " + ", ".join(added))
            if not args.dry_run:
                save_json(args.projects, data)
        else:
            print("No new repos found.")

    if args.readme:
        rendered = render_readme(read_file(args.readme), data)
        if args.dry_run:
            print(rendered)
        else:
            write_file(args.readme, rendered)
            print("Wrote " + args.readme)

    if args.html:
        rendered = render_html(read_file(args.html), data)
        if args.dry_run:
            print(rendered)
        else:
            write_file(args.html, rendered)
            print("Wrote " + args.html)


if __name__ == "__main__":
    main()
