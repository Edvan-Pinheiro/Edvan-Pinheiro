#!/usr/bin/env python3
"""Atualiza a vitrine de projetos, artigos do Dev.to no README.md e gera o card SVG dinamico."""

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import urllib.error
import urllib.parse
import urllib.request


USERNAME = os.environ.get("GH_USER", "Edvan-Pinheiro").strip()
DEVTO_USER = os.environ.get("DEVTO_USER", "edvan_pinheiro").strip()
TOKEN = os.environ.get("GITHUB_TOKEN", "").strip()
ROOT = Path(__file__).resolve().parent.parent
README_PATH = ROOT / "README.md"
OVERVIEW_SVG_PATH = ROOT / "assets" / "github-overview.svg"

START_MARKER = "<!-- PROJECTS:START -->"
END_MARKER = "<!-- PROJECTS:END -->"
ARTICLES_START_MARKER = "<!-- ARTICLES:START -->"
ARTICLES_END_MARKER = "<!-- ARTICLES:END -->"

LANG_COLORS = [
    "#0088FF",
    "#38BDF8",
    "#60A5FA",
    "#94A3B8",
    "#64748B",
]


def clean_text(value: str, fallback: str = "") -> str:
    """Remove caracteres reservados de XML/Markdown mantendo texto limpo."""
    text = (value or "").strip()
    if not text:
        text = fallback
    text = text.replace(chr(38), "e")
    text = text.replace("<", "(").replace(">", ")")
    text = text.replace('"', "'").replace("|", "/")
    text = re.sub(r"\s+", " ", text).strip()
    return text


def github_get(url: str):
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": f"{USERNAME}-profile-updater",
    }
    if TOKEN:
        headers["Authorization"] = f"Bearer {TOKEN}"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def fetch_public_repos(username: str) -> list:
    repos = []
    page = 1
    while True:
        url = f"https://api.github.com/users/{username}/repos?per_page=100"
        if page > 1:
            url = f"https://api.github.com/users/{username}/repos?page={page}"
        batch = github_get(url)
        if not isinstance(batch, list) or not batch:
            break
        repos.extend(batch)
        if len(batch) < 100:
            break
        page += 1

    filtered = []
    for repo in repos:
        if repo.get("fork"):
            continue
        if repo.get("archived"):
            continue
        if repo.get("private"):
            continue
        if str(repo.get("name", "")).lower() == username.lower():
            continue
        filtered.append(repo)

    filtered.sort(
        key=lambda r: (
            int(r.get("stargazers_count") or 0),
            str(r.get("pushed_at") or ""),
        ),
        reverse=True,
    )
    return filtered


def collect_languages(repos: list) -> list:
    totals = {}
    for repo in repos:
        lang_url = repo.get("languages_url")
        fetched = False
        if lang_url:
            try:
                lang_map = github_get(lang_url)
                if isinstance(lang_map, dict) and lang_map:
                    for lang, byte_count in lang_map.items():
                        totals[lang] = totals.get(lang, 0) + int(byte_count or 0)
                    fetched = True
            except (urllib.error.URLError, TimeoutError, ValueError):
                fetched = False
        if not fetched:
            primary = repo.get("language")
            if primary:
                totals[primary] = totals.get(primary, 0) + 1

    grand_total = sum(totals.values())
    if grand_total <= 0:
        return []

    ranked = sorted(totals.items(), key=lambda item: item[1], reverse=True)[:5]
    result = []
    for name, value in ranked:
        pct = (value / grand_total) * 100.0
        result.append((clean_text(name), pct))
    return result


def build_projects_markdown(repos: list) -> str:
    if not repos:
        return "_Nenhum repositorio publico encontrado no momento._"

    lines = [
        "| Projeto | Descrição | Linguagem | Stars | Atualizado |",
        "| :--- | :--- | :--- | :---: | :---: |",
    ]
    for repo in repos:
        name = clean_text(repo.get("name", "Projeto"))
        url = clean_text(repo.get("html_url", f"https://github.com/{USERNAME}"))
        desc = clean_text(
            repo.get("description", ""),
            fallback="Repositorio oficial em desenvolvimento.",
        )
        if len(desc) > 130:
            desc = desc[:127].rstrip() + "..."
        lang = clean_text(repo.get("language", ""), fallback="Multi")
        stars = int(repo.get("stargazers_count") or 0)
        pushed = str(repo.get("pushed_at") or "")[:10] or "-"
        lines.append(
            f"| [**{name}**]({url}) | {desc} | `{lang}` | {stars} | `{pushed}` |"
        )
    return "\n".join(lines)


def fetch_devto_articles(username: str, limit: int = 5):
    """Busca artigos recentes na API publica do Dev.to com fallback silencioso."""
    query = urllib.parse.urlencode({"username": username, "per_page": limit})
    url = f"https://dev.to/api/articles?{query}"
    headers = {
        "Accept": "application/json",
        "User-Agent": f"{USERNAME}-profile-updater",
    }
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        if isinstance(data, list):
            return data[:limit]
    except (urllib.error.URLError, TimeoutError, ValueError, OSError):
        return None
    return None


def build_articles_markdown(articles: list) -> str:
    if not articles:
        return f"_Confira os artigos técnicos publicados em [dev.to/{DEVTO_USER}](https://dev.to/{DEVTO_USER})._"

    lines = [
        "| Artigo | Publicado | Leitura |",
        "| :--- | :---: | :---: |",
    ]
    for article in articles:
        title = clean_text(article.get("title", ""), fallback="Artigo técnico")
        if len(title) > 110:
            title = title[:107].rstrip() + "..."
        raw_url = str(article.get("url") or f"https://dev.to/{DEVTO_USER}").strip()
        url = raw_url.split("?")[0].replace(chr(38), "")
        published = str(article.get("published_timestamp") or "")[:10]
        if not published:
            published = clean_text(article.get("readable_publish_date", ""), fallback="-")
        reading_min = int(article.get("reading_time_minutes") or 0)
        reading_label = f"{reading_min} min" if reading_min > 0 else "-"
        lines.append(f"| [**{title}**]({url}) | `{published}` | `{reading_label}` |")
    return "\n".join(lines)


def update_readme_file(table_md: str, articles_md=None) -> None:
    content = README_PATH.read_text(encoding="utf-8")
    pattern = re.compile(
        re.escape(START_MARKER) + r".*?" + re.escape(END_MARKER),
        flags=re.DOTALL,
    )
    replacement = f"{START_MARKER}\n{table_md}\n{END_MARKER}"
    if not pattern.search(content):
        raise RuntimeError("Marcadores PROJECTS:START / PROJECTS:END ausentes no README.md")
    updated = pattern.sub(replacement, content, count=1)

    if articles_md is not None:
        articles_pattern = re.compile(
            re.escape(ARTICLES_START_MARKER) + r".*?" + re.escape(ARTICLES_END_MARKER),
            flags=re.DOTALL,
        )
        if articles_pattern.search(updated):
            articles_replacement = (
                f"{ARTICLES_START_MARKER}\n{articles_md}\n{ARTICLES_END_MARKER}"
            )
            updated = articles_pattern.sub(articles_replacement, updated, count=1)

    if chr(38) in updated:
        updated = updated.replace(chr(38), "e")

    README_PATH.write_text(updated, encoding="utf-8")


def build_overview_svg(repos: list, languages: list) -> str:
    repo_count = len(repos)
    total_stars = sum(int(r.get("stargazers_count") or 0) for r in repos)
    lang_count = len(languages)
    today_utc = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    bar_rows = []
    bar_x = 640
    bar_max_w = 496
    start_y = 106
    row_gap = 29

    if not languages:
        bar_rows.append(
            f'    <text x="{bar_x}" y="{start_y + 12}" fill="#94A3B8" '
            'font-family="ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace" '
            'font-size="12">Sem dados de linguagem disponiveis</text>'
        )
    else:
        for idx, (lang_name, pct) in enumerate(languages):
            y = start_y + idx * row_gap
            color = LANG_COLORS[idx % len(LANG_COLORS)]
            fill_w = max(8.0, round((pct / 100.0) * bar_max_w, 1))
            bar_rows.append(
                f'    <text x="{bar_x}" y="{y}" fill="#E2E8F0" '
                'font-family="ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace" '
                f'font-size="12" font-weight="600">{lang_name}</text>\n'
                f'    <text x="{bar_x + bar_max_w}" y="{y}" text-anchor="end" fill="#94A3B8" '
                'font-family="ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace" '
                f'font-size="11.5">{pct:.1f}%</text>\n'
                f'    <rect x="{bar_x}" y="{y + 7}" width="{bar_max_w}" height="7" rx="3.5" fill="#161E2B" />\n'
                f'    <rect x="{bar_x}" y="{y + 7}" width="{fill_w}" height="7" rx="3.5" fill="{color}" />'
            )

    bars_svg = "\n".join(bar_rows)

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 264" width="1200" height="264" role="img" aria-labelledby="ov-title ov-desc">
  <title id="ov-title">Visao Geral Dinamica - GitHub Edvan Pinheiro</title>
  <desc id="ov-desc">Metricas reais atualizadas automaticamente via API oficial do GitHub para Edvan-Pinheiro.</desc>
  <defs>
    <linearGradient id="ovBg" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#0A0E14" />
      <stop offset="100%" stop-color="#0D1117" />
    </linearGradient>
    <clipPath id="ovClip">
      <rect x="0" y="0" width="1200" height="264" rx="14" ry="14" />
    </clipPath>
  </defs>

  <g clip-path="url(#ovClip)">
    <rect x="0" y="0" width="1200" height="264" fill="url(#ovBg)" />
    <rect x="44" y="0" width="84" height="3" fill="#0088FF" />

    <!-- Header -->
    <circle cx="52" cy="38" r="3.5" fill="#0088FF" />
    <text x="66" y="42" fill="#FFFFFF" font-family="system-ui, -apple-system, Segoe UI, Roboto, Helvetica, Arial, sans-serif" font-size="15" font-weight="600" letter-spacing="0.2">Visão Geral do GitHub · {USERNAME}</text>
    <text x="1148" y="42" text-anchor="end" fill="#64748B" font-family="ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace" font-size="11" letter-spacing="1.0">ATUALIZADO {today_utc} UTC</text>
    <line x1="44" y1="58" x2="1156" y2="58" stroke="#1E293B" stroke-width="1" />

    <!-- Left KPI Cards -->
    <g font-family="ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace">
      <rect x="44" y="78" width="170" height="148" rx="10" fill="#070A0F" stroke="#1E293B" stroke-width="1" />
      <text x="64" y="108" fill="#64748B" font-size="10.5" letter-spacing="1.2">REPOSITÓRIOS</text>
      <text x="64" y="168" fill="#FFFFFF" font-family="system-ui, -apple-system, Segoe UI, Roboto, Helvetica, Arial, sans-serif" font-size="44" font-weight="700">{repo_count}</text>
      <text x="64" y="204" fill="#0088FF" font-size="11">PÚBLICOS ATIVOS</text>

      <rect x="230" y="78" width="170" height="148" rx="10" fill="#070A0F" stroke="#1E293B" stroke-width="1" />
      <text x="250" y="108" fill="#64748B" font-size="10.5" letter-spacing="1.2">STARS TOTAIS</text>
      <text x="250" y="168" fill="#FFFFFF" font-family="system-ui, -apple-system, Segoe UI, Roboto, Helvetica, Arial, sans-serif" font-size="44" font-weight="700">{total_stars}</text>
      <text x="250" y="204" fill="#94A3B8" font-size="11">RECONHECIMENTO</text>

      <rect x="416" y="78" width="170" height="148" rx="10" fill="#070A0F" stroke="#1E293B" stroke-width="1" />
      <text x="436" y="108" fill="#64748B" font-size="10.5" letter-spacing="1.2">LINGUAGENS</text>
      <text x="436" y="168" fill="#FFFFFF" font-family="system-ui, -apple-system, Segoe UI, Roboto, Helvetica, Arial, sans-serif" font-size="44" font-weight="700">{lang_count}</text>
      <text x="436" y="204" fill="#94A3B8" font-size="11">PREDOMINANTES</text>
    </g>

    <!-- Vertical Divider -->
    <line x1="612" y1="78" x2="612" y2="226" stroke="#1E293B" stroke-width="1" />

    <!-- Right Language Bars -->
    <text x="640" y="84" fill="#64748B" font-family="ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace" font-size="10.5" letter-spacing="1.2">DISTRIBUIÇÃO POR LINGUAGEM</text>
{bars_svg}

    <rect x="0.5" y="0.5" width="1199" height="263" rx="14" ry="14" fill="none" stroke="#1E293B" stroke-width="1" />
  </g>
</svg>
"""


def main() -> None:
    repos = fetch_public_repos(USERNAME)
    languages = collect_languages(repos)
    table_md = build_projects_markdown(repos)

    articles = fetch_devto_articles(DEVTO_USER, limit=5)
    articles_md = build_articles_markdown(articles) if articles is not None else None

    update_readme_file(table_md, articles_md=articles_md)

    OVERVIEW_SVG_PATH.parent.mkdir(parents=True, exist_ok=True)
    svg_content = build_overview_svg(repos, languages)
    OVERVIEW_SVG_PATH.write_text(svg_content, encoding="utf-8")

    articles_info = f"{len(articles)} artigos do Dev.to" if articles is not None else "artigos mantidos em fallback"
    print(
        f"Atualizado com sucesso: {len(repos)} repositorios publicos, "
        f"{len(languages)} linguagens predominantes, {articles_info}."
    )


if __name__ == "__main__":
    main()
