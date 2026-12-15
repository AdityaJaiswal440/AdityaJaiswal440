"""Generate kinetic SMIL SVGs and live README.md for AdityaJaiswal440's GitHub profile.

Zero external dependencies: runs natively on Python 3.11+ inside GitHub Actions
and locally using cached GraphQL/REST snapshots when GITHUB_TOKEN is unset.
"""

from __future__ import annotations

import argparse
import base64
import html
import json
import math
import os
import re
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

LOGIN = "AdityaJaiswal440"
FLAGSHIP_REPOS = [
    "AdityaJaiswal440/Neral-AI-Platform",
    "AdityaJaiswal440/TensorRank-IndiaRuns",
    "Coder-Aayush26/Intelligent-Transportation-System-Project",
    "AdityaJaiswal440/Self-Maintaining-APIs",
]
DEFAULT_REPO_STARS = {
    "AdityaJaiswal440/Neral-AI-Platform": 1,
    "AdityaJaiswal440/TensorRank-IndiaRuns": 4,
    "Coder-Aayush26/Intelligent-Transportation-System-Project": 3,
    "AdityaJaiswal440/Self-Maintaining-APIs": 0,
}
DEFAULT_REPO_COMMITS = {
    "Coder-Aayush26/Intelligent-Transportation-System-Project": 18,
}


@dataclass(frozen=True)
class Palette:
    mode: str
    bg_a: str
    bg_b: str
    bg_c: str
    surface: str
    surface_alt: str
    border: str
    border_accent: str
    text: str
    text_sub: str
    text_dim: str
    cyan: str
    mint: str
    rose: str
    track: str
    grid_stroke: str
    grid_opacity: float


DARK = Palette(
    mode="dark",
    bg_a="#050608",
    bg_b="#0a0d14",
    bg_c="#0e1522",
    surface="#0b0f17",
    surface_alt="#111827",
    border="#1f2937",
    border_accent="#22d3ee",
    text="#f8fafc",
    text_sub="#94a3b8",
    text_dim="#64748b",
    cyan="#22d3ee",
    mint="#34d399",
    rose="#fb7185",
    track="#161f2e",
    grid_stroke="#ffffff",
    grid_opacity=0.04,
)

LIGHT = Palette(
    mode="light",
    bg_a="#f8fafc",
    bg_b="#f1f5f9",
    bg_c="#e2e8f0",
    surface="#ffffff",
    surface_alt="#f1f5f9",
    border="#cbd5e1",
    border_accent="#0284c7",
    text="#09090b",
    text_sub="#334155",
    text_dim="#64748b",
    cyan="#0284c7",
    mint="#059669",
    rose="#e11d48",
    track="#e2e8f0",
    grid_stroke="#0f172a",
    grid_opacity=0.05,
)


@dataclass(frozen=True)
class LangStat:
    name: str
    pct: float
    color: str


@dataclass(frozen=True)
class CommitItem:
    repo: str
    full_repo: str
    sha: str
    date: str
    message: str


@dataclass(frozen=True)
class Telemetry:
    total_contributions: int
    total_commits: int
    total_prs: int
    total_issues: int
    active_days: int
    longest_streak: int
    current_streak: int
    peak_count: int
    peak_date: str
    flagship_stars: int
    repo_stars: dict[str, int]
    repo_commits: dict[str, int]
    languages: list[LangStat]
    recent_commits: list[CommitItem]
    calendar_weeks: list[list[tuple[int, str]]]
    weekday_totals: list[int]


def esc(val: object) -> str:
    return html.escape(str(val), quote=True)


def truncate(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def _read_json(path: Path) -> Any:
    raw = path.read_bytes()
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        return json.loads(raw.decode("utf-16"))
    try:
        return json.loads(raw.decode("utf-8-sig"))
    except UnicodeDecodeError:
        return json.loads(raw.decode("cp1252"))


def _gh_graphql(query: str, token: str) -> dict[str, Any]:
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": query}).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": "AdityaJaiswal440-Profile-Builder",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _gh_rest(url: str, token: str | None = None) -> Any:
    headers = {"User-Agent": "AdityaJaiswal440-Profile-Builder"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _gh_commit_count(repo: str, author: str, token: str | None = None) -> int | None:
    """Return total commits by `author` in `repo` via GitHub Link pagination header."""
    headers = {"User-Agent": "AdityaJaiswal440-Profile-Builder"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    url = f"https://api.github.com/repos/{repo}/commits?author={author}&per_page=1"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=20) as resp:
        link = resp.headers.get("Link", "")
        match = re.search(r'[?&]page=(\d+)>;\s*rel="last"', link)
        if match:
            return int(match.group(1))
        data = json.loads(resp.read().decode("utf-8"))
        return len(data) if isinstance(data, list) else None


def fetch_telemetry(stats_cache: Path | None = None, commits_cache: Path | None = None) -> Telemetry:
    token = os.getenv("GITHUB_TOKEN")
    if stats_cache and stats_cache.exists():
        raw_stats = _read_json(stats_cache)
    elif token:
        query = f"""
        {{
          user(login: "{LOGIN}") {{
            contributionsCollection {{
              totalCommitContributions
              totalPullRequestContributions
              totalIssueContributions
              contributionCalendar {{
                totalContributions
                weeks {{
                  contributionDays {{ contributionCount date }}
                }}
              }}
            }}
            repositories(first: 100, ownerAffiliations: [OWNER, COLLABORATOR], isFork: false) {{
              nodes {{
                name
                stargazerCount
                languages(first: 10, orderBy: {{field: SIZE, direction: DESC}}) {{
                  edges {{ size node {{ name color }} }}
                }}
              }}
            }}
          }}
        }}
        """
        raw_stats = _gh_graphql(query, token)
    else:
        raise RuntimeError("Neither cached stats nor GITHUB_TOKEN is available.")

    user = raw_stats["data"]["user"]
    cc = user["contributionsCollection"]
    weeks_raw = cc["contributionCalendar"]["weeks"]
    days = [d for w in weeks_raw for d in w["contributionDays"]]
    calendar_weeks = [
        [(int(d["contributionCount"]), str(d["date"])) for d in w["contributionDays"]]
        for w in weeks_raw
    ]
    active_days = sum(1 for d in days if d["contributionCount"] > 0)

    weekday_totals = [0] * 7
    for d in days:
        wd_idx = (datetime.strptime(d["date"][:10], "%Y-%m-%d").weekday() + 1) % 7
        weekday_totals[wd_idx] += int(d["contributionCount"])

    longest, running = 0, 0
    for d in days:
        if d["contributionCount"] > 0:
            running += 1
            longest = max(longest, running)
        else:
            running = 0

    current_streak = 0
    for idx, d in enumerate(reversed(days)):
        if d["contributionCount"] > 0:
            current_streak += 1
        elif idx == 0:
            # Today may not have commits yet; yesterday still keeps the streak alive.
            continue
        else:
            break

    peak_day = max(days, key=lambda d: d["contributionCount"], default={"contributionCount": 0, "date": ""})

    # Aggregate pure source code bytes (exclude Jupyter JSON cell bloat)
    lang_totals: dict[str, dict[str, Any]] = {}
    for repo in user["repositories"]["nodes"]:
        for edge in repo.get("languages", {}).get("edges", []):
            name = edge["node"]["name"]
            if name == "Jupyter Notebook":
                continue
            color = edge["node"].get("color") or "#64748b"
            lang_totals.setdefault(name, {"size": 0, "color": color})
            lang_totals[name]["size"] += int(edge["size"])

    total_bytes = sum(v["size"] for v in lang_totals.values()) or 1
    top_langs = sorted(lang_totals.items(), key=lambda x: x[1]["size"], reverse=True)[:5]
    languages = [
        LangStat(name=k, pct=round((v["size"] / total_bytes) * 100, 1), color=v["color"])
        for k, v in top_langs
    ]

    # Collect flagship commit feed authored by Aditya across the 4 chosen repos
    raw_commits: list[dict[str, Any]] = []
    if commits_cache and commits_cache.exists():
        raw_commits = _read_json(commits_cache)
    else:
        for repo in FLAGSHIP_REPOS:
            try:
                items = _gh_rest(f"https://api.github.com/repos/{repo}/commits?author={LOGIN}&per_page=5", token)
                for item in items:
                    raw_commits.append(
                        {
                            "repo": repo.split("/", 1)[1],
                            "full_repo": repo,
                            "sha": item["sha"][:7],
                            "date": item["commit"]["author"]["date"],
                            "author": item["commit"]["author"]["name"],
                            "msg": item["commit"]["message"].splitlines()[0],
                        }
                    )
            except Exception:
                continue

    aditya_commits = [
        CommitItem(
            repo=c["repo"],
            full_repo=c["full_repo"],
            sha=c["sha"],
            date=c["date"][:10],
            message=c["msg"],
        )
        for c in raw_commits
        if "aditya" in c["author"].lower()
    ]
    aditya_commits.sort(key=lambda c: c.date, reverse=True)
    seen: set[str] = set()
    recent: list[CommitItem] = []
    for item in aditya_commits:
        if item.repo not in seen:
            recent.append(item)
            seen.add(item.repo)

    repo_stars = dict(DEFAULT_REPO_STARS)
    repo_commits = dict(DEFAULT_REPO_COMMITS)
    if token:
        for repo in FLAGSHIP_REPOS:
            try:
                rinfo = _gh_rest(f"https://api.github.com/repos/{repo}", token)
                repo_stars[repo] = int(rinfo.get("stargazers_count", repo_stars.get(repo, 0)))
            except Exception:
                pass
        for repo in DEFAULT_REPO_COMMITS:
            try:
                cnt = _gh_commit_count(repo, LOGIN, token)
                if cnt is not None:
                    repo_commits[repo] = cnt
            except Exception:
                pass

    flagship_stars = sum(repo_stars.values())

    return Telemetry(
        total_contributions=int(cc["contributionCalendar"]["totalContributions"]),
        total_commits=int(cc["totalCommitContributions"]),
        total_prs=int(cc["totalPullRequestContributions"]),
        total_issues=int(cc["totalIssueContributions"]),
        active_days=active_days,
        longest_streak=longest,
        current_streak=current_streak,
        peak_count=int(peak_day["contributionCount"]),
        peak_date=str(peak_day["date"]),
        flagship_stars=flagship_stars,
        repo_stars=repo_stars,
        repo_commits=repo_commits,
        languages=languages,
        recent_commits=recent,
        calendar_weeks=calendar_weeks,
        weekday_totals=weekday_totals,
    )


def _b64_png(path: Path) -> str:
    return "data:image/png;base64," + base64.b64encode(path.read_bytes()).decode("ascii")


def _dither_corner(x0: float, y0: float, color: str, flip_x: bool = False, flip_y: bool = False) -> str:
    """Emit crisp 1-bit Bayer dithered pixel blocks for corner decoration."""
    matrix = [
        [1, 0, 1, 0, 1, 0, 0, 0],
        [0, 1, 0, 1, 0, 0, 1, 0],
        [1, 0, 1, 0, 0, 1, 0, 0],
        [0, 1, 0, 0, 1, 0, 0, 0],
        [1, 0, 0, 1, 0, 0, 0, 0],
        [0, 0, 1, 0, 0, 0, 0, 0],
    ]
    rects = []
    step = 6
    rows = len(matrix)
    cols = len(matrix[0])
    for r, row in enumerate(matrix):
        for c, val in enumerate(row):
            if not val:
                continue
            px = x0 + ((cols - 1 - c) if flip_x else c) * step
            py = y0 + ((rows - 1 - r) if flip_y else r) * step
            rects.append(f'<rect x="{px:.0f}" y="{py:.0f}" width="4" height="4" fill="{color}" opacity="0.45"/>')
    return "\n    ".join(rects)


def render_banner(p: Palette, tel: Telemetry, b64_banner: str) -> str:
    m = p.mode
    w, h = 1280, 680

    # 40px architectural grid
    grid_lines = []
    for gx in range(0, w + 1, 40):
        grid_lines.append(f'<line x1="{gx}" y1="0" x2="{gx}" y2="{h}" stroke="{p.grid_stroke}" stroke-width="1"/>')
    for gy in range(0, h + 1, 40):
        grid_lines.append(f'<line x1="0" y1="{gy}" x2="{w}" y2="{gy}" stroke="{p.grid_stroke}" stroke-width="1"/>')

    # Floating 1-bit phosphor squares
    particles = []
    px_specs = [
        (95, 590, 4, 6.2, 0.2), (180, 620, 3, 7.1, 1.4), (275, 560, 4, 5.8, 0.7),
        (390, 640, 3, 6.8, 2.3), (490, 580, 4, 5.9, 1.1), (610, 635, 3, 7.4, 3.0),
        (710, 595, 4, 6.5, 0.5), (755, 520, 3, 6.1, 2.1), (1180, 610, 4, 6.9, 1.7),
        (1225, 550, 3, 5.7, 0.9), (660, 490, 3, 6.4, 3.4), (315, 650, 3, 7.0, 2.6),
    ]
    for idx, (px, py, sz, dur, beg) in enumerate(px_specs):
        col = p.cyan if idx % 3 != 2 else p.mint
        particles.append(
            f'<rect x="{px}" y="{py}" width="{sz}" height="{sz}" fill="{col}" opacity="0">'
            f'<animate attributeName="opacity" values="0;0.75;0" dur="{dur}s" begin="{beg}s" repeatCount="indefinite"/>'
            f'<animateTransform attributeName="transform" type="translate" values="0 0;0 -340" dur="{dur}s" begin="{beg}s" repeatCount="indefinite"/>'
            f'</rect>'
        )

    # Tech stack pills (2 crisp rows on left column — grounded in flagship systems)
    row1 = ["Atomic SHAP", "TreeExplainer", "Fail-Closed API", "RRF (k=60)", "HyDE + BM25", "MiniLM-L6"]
    row2 = ["36-Rule Guard", "AST Diff", "Haversine GIS", "Gemini Vision", "VAPID Push", "SSE Auto-PR"]
    # Staggered Tech Pills
    pills_svg = []
    pill_idx = 0
    for r_idx, row_items in enumerate((row1, row2)):
        cx = 56.0
        cy = 286 + r_idx * 38
        for item in row_items:
            pw = max(62.0, len(item) * 7.2 + 22)
            delay = 0.65 + pill_idx * 0.045
            pills_svg.append(
                f'<g opacity="0" transform="translate({cx:.1f},{cy})">'
                f'<animate attributeName="opacity" from="0" to="1" begin="{delay:.2f}s" dur="0.35s" fill="freeze"/>'
                f'<animateTransform attributeName="transform" type="translate" from="{cx:.1f} {cy+12}" to="{cx:.1f} {cy}" begin="{delay:.2f}s" dur="0.4s" fill="freeze" calcMode="spline" keySplines="0.2 0.8 0.2 1"/>'
                f'<rect x="0" y="0" width="{pw:.1f}" height="28" rx="6" fill="{p.surface_alt}" stroke="{p.border}"/>'
                f'<text x="{pw/2:.1f}" y="18.5" text-anchor="middle" font-family="Consolas,ui-monospace,monospace" font-size="11.5" font-weight="700" fill="{p.text}">{esc(item)}</text>'
                f'</g>'
            )
            cx += pw + 9
            pill_idx += 1

    # Code typing lines inside floating terminal (always dark terminal contrast)
    code_lines = [
        ("# Atomic SHAP Alignment — EAG Closure (Neral-AI v6.1)", "#64748b", 420),
        ('cols = [c.split("__")[-1] for c in pre.get_feature_names_out()]', "#22d3ee", 460),
        ("phi  = shap.TreeExplainer(model).shap_values(X_post)", "#f8fafc", 390),
        ("driver = cols[int(np.argmax(phi[0]))]  # zero displacement", "#34d399", 445),
        ('return {"risk": round(prob, 4), "trigger": driver}', "#cbd5e1", 395),
    ]
    code_svg = []
    for idx, (cline, ccol, max_w) in enumerate(code_lines):
        ly = 514 + idx * 23
        beg = 0.45 + idx * 0.22
        code_svg.append(
            f'<clipPath id="code_{m}_{idx}"><rect x="74" y="{ly-14}" width="0" height="19">'
            f'<animate attributeName="width" from="0" to="{max_w}" begin="{beg:.2f}s" dur="0.45s" fill="freeze"/>'
            f'</rect></clipPath>'
            f'<text x="74" y="{ly}" font-family="Consolas,ui-monospace,monospace" font-size="12" fill="{ccol}" clip-path="url(#code_{m}_{idx})">{esc(cline)}</text>'
        )

    # Equalizer telemetry bars (bottom middle)
    eq_bars = []
    eq_heights = [16, 30, 22, 40, 26, 46, 18, 36, 28, 48, 22, 34]
    for i, bh in enumerate(eq_heights):
        bx = 594 + i * 13.5
        by = 636 - bh
        dur = 1.5 + (i % 4) * 0.25
        beg = 3.2 + i * 0.06
        eq_bars.append(
            f'<rect x="{bx:.1f}" y="{by}" width="9" height="{bh}" rx="2" fill="url(#eqGrad_{m})" opacity="0">'
            f'<animate attributeName="opacity" from="0" to="1" begin="{beg:.2f}s" dur="0.3s" fill="freeze"/>'
            f'<animate attributeName="height" values="{bh};{max(6, bh//3)};{bh}" dur="{dur:.2f}s" begin="{beg+0.5:.2f}s" repeatCount="indefinite"/>'
            f'<animate attributeName="y" values="{by};{636 - max(6, bh//3)};{by}" dur="{dur:.2f}s" begin="{beg+0.5:.2f}s" repeatCount="indefinite"/>'
            f'</rect>'
        )

    # CRT scanlines pattern inside portrait monitor
    crt_lines = "\n      ".join(
        f'<line x1="836" y1="{y}" x2="1156" y2="{y}" stroke="#000000" stroke-width="1" opacity="0.22"/>'
        for y in range(124, 444, 4)
    )

    # Rotating roles
    roles = [
        "> Explainable AI & Atomic SHAP",
        "> 100K-Scale Offline Retrieval & Ranking",
        "> Multimodal Mobility AI & Spatial Systems Builder",
        "> Autonomous Code & Self-Maintaining API",
    ]
    roles_svg = []
    for idx, rtext in enumerate(roles):
        t0 = idx * 0.25
        t1 = t0 + 0.025
        t2 = t0 + 0.21
        t3 = t0 + 0.235
        roles_svg.append(
            f'<text x="56" y="186" font-family="Consolas,ui-monospace,monospace" font-size="18.5" font-weight="700" fill="{p.cyan}" opacity="0">'
            f'<animate attributeName="opacity" values="0;0;1;1;0;0" keyTimes="0;{t0:.3f};{t1:.3f};{t2:.3f};{t3:.3f};1" dur="16s" begin="1.4s" repeatCount="indefinite"/>'
            f'{esc(rtext)}</text>'
        )

    return f"""<svg width="{w}" height="{h}" viewBox="0 0 {w} {h}" xmlns="http://www.w3.org/2000/svg" role="img">
  <defs>
    <clipPath id="bClip_{m}"><rect x="0" y="0" width="{w}" height="{h}" rx="24"/></clipPath>
    <linearGradient id="bg_{m}" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="{p.bg_a}"/>
      <stop offset="55%" stop-color="{p.bg_b}"/>
      <stop offset="100%" stop-color="{p.bg_c}"/>
    </linearGradient>
    <linearGradient id="eqGrad_{m}" x1="0" y1="1" x2="0" y2="0">
      <stop offset="0%" stop-color="{p.cyan}"/>
      <stop offset="100%" stop-color="{p.mint}"/>
    </linearGradient>
    <linearGradient id="scan_{m}" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="{p.cyan}" stop-opacity="0"/>
      <stop offset="50%" stop-color="{p.cyan}" stop-opacity="0.9"/>
      <stop offset="100%" stop-color="{p.cyan}" stop-opacity="0"/>
    </linearGradient>
    <linearGradient id="scanSoft_{m}" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="{p.mint}" stop-opacity="0"/>
      <stop offset="50%" stop-color="{p.mint}" stop-opacity="0.28"/>
      <stop offset="100%" stop-color="{p.mint}" stop-opacity="0"/>
    </linearGradient>
    <filter id="orbBlur_{m}" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="42"/></filter>
    <filter id="glow_{m}" x="-40%" y="-40%" width="180%" height="180%">
      <feGaussianBlur stdDeviation="3.2" result="b"/>
      <feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge>
    </filter>
    <filter id="cyanToRose_{m}" color-interpolation-filters="sRGB">
      <feColorMatrix type="matrix" values="0 0 0 0 0.984  0 0 0 0 0.443  0 0 0 0 0.522  0 0 0 1 0"/>
    </filter>
    <mask id="reveal_{m}" maskUnits="userSpaceOnUse" x="836" y="124" width="320" height="320">
      <rect x="836" y="124" width="320" height="0" fill="#ffffff">
        <animate attributeName="height" from="0" to="320" begin="0.2s" dur="1.1s" fill="freeze" calcMode="spline" keySplines="0.25 0.9 0.4 1"/>
      </rect>
    </mask>
    <clipPath id="quoteClip_{m}">
      <rect x="74" y="210" width="0" height="46">
        <animate attributeName="width" from="0" to="620" begin="0.45s" dur="0.9s" fill="freeze" calcMode="spline" keySplines="0.3 0.9 0.4 1"/>
      </rect>
    </clipPath>
    <clipPath id="crtClip_{m}"><rect x="836" y="124" width="320" height="320" rx="10"/></clipPath>
  </defs>

  <g clip-path="url(#bClip_{m})">
    <rect x="0" y="0" width="{w}" height="{h}" fill="url(#bg_{m})"/>
    <g opacity="{p.grid_opacity}">{"".join(grid_lines)}</g>

    <!-- Atmospheric phosphor orbs -->
    <circle cx="180" cy="120" r="190" fill="{p.cyan}" opacity="{0.08 if m == 'dark' else 0.06}" filter="url(#orbBlur_{m})"/>
    <circle cx="1050" cy="560" r="210" fill="{p.mint}" opacity="{0.07 if m == 'dark' else 0.05}" filter="url(#orbBlur_{m})"/>

    <!-- 1-Bit Bayer dither corner accents -->
    {_dither_corner(22, 22, p.cyan)}
    {_dither_corner(1206, 616, p.mint, flip_x=True, flip_y=True)}

    <!-- Drifting 1-bit phosphor squares -->
    {"".join(particles)}

    <!-- Top status line -->
    <circle cx="62" cy="52" r="4.5" fill="{p.mint}">
      <animate attributeName="opacity" values="1;0.3;1" dur="2s" repeatCount="indefinite"/>
    </circle>
    <text x="76" y="56" font-family="Consolas,ui-monospace,monospace" font-size="12" font-weight="700" fill="{p.text_sub}" letter-spacing="1.2">SYS.ONLINE // B.TECH AI &amp; DS @ GSV VADODARA // 2024–2028</text>

    <!-- Hero Title with chromatic 1-bit micro-glitch -->
    <g opacity="0">
      <animate attributeName="opacity" from="0" to="1" begin="0.15s" dur="0.5s" fill="freeze"/>
      <animateTransform attributeName="transform" type="translate" from="0 24" to="0 0" begin="0.15s" dur="0.55s" fill="freeze" calcMode="spline" keySplines="0.2 0.8 0.2 1"/>
      <!-- Chromatic glitch ghost layers (brief periodic flash) -->
      <text x="53" y="138" font-family="-apple-system,BlinkMacSystemFont,'Segoe UI',Helvetica,Arial,sans-serif" font-size="66" font-weight="900" letter-spacing="-1.5" fill="{p.cyan}" opacity="0">
        <animate attributeName="opacity" values="0;0;0.75;0;0.6;0;0" keyTimes="0;0.82;0.835;0.85;0.865;0.88;1" dur="5.5s" repeatCount="indefinite"/>
        ADITYA JAISWAL
      </text>
      <text x="59" y="138" font-family="-apple-system,BlinkMacSystemFont,'Segoe UI',Helvetica,Arial,sans-serif" font-size="66" font-weight="900" letter-spacing="-1.5" fill="{p.rose}" opacity="0">
        <animate attributeName="opacity" values="0;0;0.7;0;0.5;0;0" keyTimes="0;0.82;0.835;0.85;0.865;0.88;1" dur="5.5s" repeatCount="indefinite"/>
        ADITYA JAISWAL
      </text>
      <text x="56" y="138" font-family="-apple-system,BlinkMacSystemFont,'Segoe UI',Helvetica,Arial,sans-serif" font-size="66" font-weight="900" letter-spacing="-1.5" fill="{p.text}">ADITYA JAISWAL</text>
    </g>

    <!-- Cycling roles -->
    {"".join(roles_svg)}

    <!-- Quote bar -->
    <rect x="56" y="212" width="664" height="44" rx="8" fill="{p.surface_alt}" stroke="{p.border}"/>
    <rect x="56" y="212" width="4" height="44" rx="2" fill="{p.cyan}"/>
    <text x="74" y="239" font-family="Georgia,'Times New Roman',serif" font-style="italic" font-size="16" fill="{p.text}" clip-path="url(#quoteClip_{m})">“A black box in production is a liability. I ship deterministic systems.”</text>

    <!-- Staggered Tech Pills -->
    {"".join(pills_svg)}

    <!-- Hackathons & Signal -->
    <text x="56" y="384" font-family="Consolas,ui-monospace,monospace" font-size="11.5" font-weight="700" letter-spacing="1.6" fill="{p.cyan}">HACKATHONS &amp; ENGINEERING SIGNAL</text>
    <g opacity="0" transform="translate(-20,0)">
      <animate attributeName="opacity" from="0" to="1" begin="0.4s" dur="0.35s" fill="freeze"/>
      <animateTransform attributeName="transform" type="translate" from="-20 0" to="0 0" begin="0.4s" dur="0.4s" fill="freeze" calcMode="spline" keySplines="0.2 0.8 0.2 1"/>
      <rect x="56" y="400" width="6" height="6" fill="{p.mint}"/>
      <text x="72" y="407" font-family="Consolas,ui-monospace,monospace" font-size="12.5" fill="{p.text_sub}">Hackathons: <tspan fill="{p.text}" font-weight="700">Adobe India</tspan> · <tspan fill="{p.text}" font-weight="700">IndiaRuns</tspan> · <tspan fill="{p.text}" font-weight="700">Tata Innovent</tspan> · <tspan fill="{p.text}" font-weight="700">Odoo</tspan></text>
    </g>
    <g opacity="0" transform="translate(-20,0)">
      <animate attributeName="opacity" from="0" to="1" begin="0.52s" dur="0.35s" fill="freeze"/>
      <animateTransform attributeName="transform" type="translate" from="-20 0" to="0 0" begin="0.52s" dur="0.4s" fill="freeze" calcMode="spline" keySplines="0.2 0.8 0.2 1"/>
      <rect x="56" y="424" width="6" height="6" fill="{p.cyan}"/>
      <text x="72" y="431" font-family="Consolas,ui-monospace,monospace" font-size="12.5" fill="{p.text_sub}">Flagships: <tspan fill="{p.text}" font-weight="700">Neral-AI v6.1</tspan> (99.99% Recall)  ·  <tspan fill="{p.text}" font-weight="700">TensorRank</tspan> (100K CPU)</text>
    </g>
    <g opacity="0" transform="translate(-20,0)">
      <animate attributeName="opacity" from="0" to="1" begin="0.64s" dur="0.35s" fill="freeze"/>
      <animateTransform attributeName="transform" type="translate" from="-20 0" to="0 0" begin="0.64s" dur="0.4s" fill="freeze" calcMode="spline" keySplines="0.2 0.8 0.2 1"/>
      <rect x="56" y="448" width="6" height="6" fill="{p.rose}"/>
      <text x="72" y="455" font-family="Consolas,ui-monospace,monospace" font-size="12.5" fill="{p.text_sub}">Systems: <tspan fill="{p.text}" font-weight="700">Real-time crowdsourced platform</tspan>  ·  <tspan fill="{p.text}" font-weight="700">Self-Maintaining-APIs</tspan></text>
    </g>

    <!-- Floating Code Window (Bottom Left) -->
    <rect x="56" y="476" width="516" height="166" rx="12" fill="{'#090c12' if m == 'dark' else '#0f172a'}" stroke="{p.border}"/>
    <rect x="56" y="476" width="516" height="28" rx="12" fill="#131926"/>
    <rect x="56" y="492" width="516" height="12" fill="#131926"/>
    <circle cx="74" cy="490" r="4.5" fill="#ff5f56"/>
    <circle cx="90" cy="490" r="4.5" fill="#ffbd2e"/>
    <circle cx="106" cy="490" r="4.5" fill="#27c93f"/>
    <text x="314" y="494" text-anchor="middle" font-family="Consolas,monospace" font-size="11" fill="#94a3b8">atomic_shap.py — Neral-AI v6.1</text>
    {"".join(code_svg)}

    <!-- Live Telemetry Bars (Bottom Middle) -->
    <text x="594" y="574" font-family="Consolas,ui-monospace,monospace" font-size="11" font-weight="700" letter-spacing="1.4" fill="{p.cyan}">SIGNAL TELEMETRY</text>
    {"".join(eq_bars)}

    <!-- Right CRT 1-Bit Glitch Portrait Frame (always dark CRT screen for crisp 1-bit pixel contrast) -->
    <rect x="804" y="92" width="384" height="432" rx="16" fill="#07090d" stroke="{p.border_accent}" stroke-opacity="0.55" stroke-width="1.5"/>
    <!-- Pixel corner brackets -->
    <path d="M820 118 V108 H832 M1160 108 H1172 V118 M820 462 V472 H832 M1160 472 H1172 V462" stroke="{p.cyan}" stroke-width="2" fill="none"/>

    <g clip-path="url(#crtClip_{m})">
      <g mask="url(#reveal_{m})">
        <!-- Base 1-bit dithered artwork (cyan) -->
        <image x="836" y="124" width="320" height="320" href="{b64_banner}"/>
        <!-- Chromatic RGB glitch ghost slices flashing cleanly -->
        <image x="831" y="124" width="320" height="320" href="{b64_banner}" filter="url(#cyanToRose_{m})" opacity="0">
          <animate attributeName="opacity" values="0;0;0.85;0;0.65;0;0" keyTimes="0;0.74;0.755;0.77;0.785;0.80;1" dur="6.2s" repeatCount="indefinite"/>
        </image>
        <image x="841" y="124" width="320" height="320" href="{b64_banner}" opacity="0">
          <animate attributeName="opacity" values="0;0;0.8;0;0.6;0;0" keyTimes="0;0.74;0.755;0.77;0.785;0.80;1" dur="6.2s" repeatCount="indefinite"/>
        </image>
        <!-- Subtle CRT scanlines -->
        {crt_lines}
      </g>
      <!-- Continuous soft radar sweep -->
      <rect x="836" y="94" width="320" height="28" fill="url(#scanSoft_{m})">
        <animateTransform attributeName="transform" type="translate" values="0 0;0 350" dur="3.6s" begin="2.2s" repeatCount="indefinite"/>
      </rect>
    </g>

    <!-- Initial laser reveal line -->
    <rect x="836" y="122" width="320" height="5" fill="url(#scan_{m})" opacity="0">
      <animate attributeName="opacity" values="1;1;0" keyTimes="0;0.9;1" dur="1.1s" begin="0.2s" fill="freeze"/>
      <animateTransform attributeName="transform" type="translate" from="0 0" to="0 320" begin="0.2s" dur="1.1s" fill="freeze" calcMode="spline" keySplines="0.25 0.9 0.4 1"/>
    </rect>

    <!-- CRT Frame Footer -->
    <line x1="824" y1="458" x2="1168" y2="458" stroke="#1e293b"/>
    <text x="836" y="484" font-family="Consolas,monospace" font-size="11.5" font-weight="700" fill="#e2e8f0">@AdityaJaiswal440</text>
    <text x="1156" y="484" text-anchor="end" font-family="Consolas,monospace" font-size="11" fill="#22d3ee">[ 1-BIT_DITHER.SYS ]</text>
    <text x="836" y="505" font-family="Consolas,monospace" font-size="10.5" fill="#64748b">GSV AI &amp; DS · VADODARA</text>
    <text x="1156" y="505" text-anchor="end" font-family="Consolas,monospace" font-size="10.5" fill="#34d399">● ACTIVE</text>

    <!-- Bottom-Right Live Telemetry Strip -->
    <rect x="804" y="542" width="384" height="100" rx="12" fill="{p.surface}" stroke="{p.border}"/>
    <text x="824" y="568" font-family="Consolas,monospace" font-size="10.5" font-weight="700" letter-spacing="1.2" fill="{p.cyan}">VERIFIED GITHUB TELEMETRY (12M)</text>
    <text x="824" y="602" font-family="-apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif" font-size="24" font-weight="800" fill="{p.text}">{tel.total_contributions}</text>
    <text x="824" y="622" font-family="Consolas,monospace" font-size="10" fill="{p.text_dim}">CONTRS</text>

    <text x="920" y="602" font-family="-apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif" font-size="24" font-weight="800" fill="{p.cyan}">{tel.total_commits}</text>
    <text x="920" y="622" font-family="Consolas,monospace" font-size="10" fill="{p.text_dim}">COMMITS</text>

    <text x="1020" y="602" font-family="-apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif" font-size="24" font-weight="800" fill="{p.mint}">{tel.active_days}d</text>
    <text x="1020" y="622" font-family="Consolas,monospace" font-size="10" fill="{p.text_dim}">ACTIVE</text>

    <text x="1104" y="602" font-family="-apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif" font-size="24" font-weight="800" fill="{p.rose}">{tel.peak_count}</text>
    <text x="1104" y="622" font-family="Consolas,monospace" font-size="10" fill="{p.text_dim}">PEAK/DAY</text>
  </g>
</svg>"""


def render_field_unit(p: Palette, tel: Telemetry) -> str:
    """Render an original Teenage-Engineering / 1-bit CRT Pocket AI Field Unit."""
    m = p.mode
    w, h = 680, 356

    # Chassis palette: matte obsidian in dark mode, brushed anodized aluminum in light mode
    if m == "dark":
        body_top, body_bot = "#141923", "#090c12"
        body_stroke = "#293446"
        bevel = "#334155"
        key_fill, key_stroke = "#111622", "#263142"
        screw_fill, screw_slot = "#1e293b", "#090c12"
        label_col = "#94a3b8"
        dial_outer, dial_inner = "#1e293b", "#0d121b"
    else:
        body_top, body_bot = "#eef2f6", "#d8e0ea"
        body_stroke = "#94a3b8"
        bevel = "#ffffff"
        key_fill, key_stroke = "#f8fafc", "#cbd5e1"
        screw_fill, screw_slot = "#cbd5e1", "#64748b"
        label_col = "#475569"
        dial_outer, dial_inner = "#cbd5e1", "#e2e8f0"

    # Left speaker / cooling dot matrix (5x7 crisp 1-bit holes)
    vent_dots = []
    for r in range(7):
        for c in range(4):
            vx = 40 + c * 10
            vy = 94 + r * 11
            vent_dots.append(f'<circle cx="{vx}" cy="{vy}" r="2.1" fill="{screw_slot}" opacity="0.75"/>')

    # Top sequential boot LEDs
    leds = [
        ("PWR", "#34d399", 0.25),
        ("SHAP", "#22d3ee", 0.45),
        ("RANK", "#34d399", 0.65),
        ("GEO", "#22d3ee", 0.85),
        ("SYNC", "#fb7185", 1.05),
    ]
    led_svg = []
    for idx, (lname, lcol, lbeg) in enumerate(leds):
        lx = 98 + idx * 54
        led_svg.append(
            f'<circle cx="{lx}" cy="46" r="3.5" fill="{lcol}" opacity="0.2">'
            f'<animate attributeName="opacity" values="0.2;1;0.75;1" dur="2.8s" begin="{lbeg:.2f}s" repeatCount="indefinite"/>'
            f'</circle>'
            f'<text x="{lx + 9}" y="49.5" font-family="Consolas,monospace" font-size="9" font-weight="700" fill="{label_col}">{lname}</text>'
        )

    # 4 Bottom Tactile Mechanical Keys (animate slight keystroke press sequentially)
    keys = [
        ("01", "NERAL-AI", "#22d3ee", 1.2),
        ("02", "TENSORRANK", "#34d399", 2.4),
        ("03", "ITS-GEO", "#22d3ee", 3.6),
        ("04", "SELF-API", "#fb7185", 4.8),
    ]
    keys_svg = []
    for idx, (knum, kname, kcol, kbeg) in enumerate(keys):
        kx = 38 + idx * 124
        ky = 248
        keys_svg.append(
            f'<g transform="translate(0,0)">'
            f'<animateTransform attributeName="transform" type="translate" '
            f'values="0 0;0 0;0 3;0 0;0 0" keyTimes="0;0.1;0.16;0.24;1" '
            f'dur="4.8s" begin="{kbeg:.1f}s" repeatCount="indefinite"/>'
            f'<rect x="{kx}" y="{ky + 4}" width="112" height="50" rx="9" fill="#050608" opacity="0.35"/>'
            f'<rect x="{kx}" y="{ky}" width="112" height="48" rx="9" fill="{key_fill}" stroke="{key_stroke}" stroke-width="1.2"/>'
            f'<rect x="{kx + 12}" y="{ky + 9}" width="26" height="3.5" rx="1.75" fill="{kcol}">'
            f'<animate attributeName="opacity" values="0.45;1;0.45" dur="4.8s" begin="{kbeg:.1f}s" repeatCount="indefinite"/>'
            f'</rect>'
            f'<text x="{kx + 98}" y="{ky + 14}" text-anchor="end" font-family="Consolas,monospace" font-size="8.5" fill="{label_col}">{knum}</text>'
            f'<text x="{kx + 12}" y="{ky + 34}" font-family="Consolas,monospace" font-size="11.5" font-weight="800" fill="{"#f8fafc" if m == "dark" else "#0f172a"}">{kname}</text>'
            f'</g>'
        )

    # Dual oscilloscope / chord waveform curves inside OLED screen
    wave_a = "M 114 192 Q 130 174 146 192 T 178 192 T 210 192 T 242 192 T 274 192 T 306 192 T 338 192 T 370 192 T 402 192 T 434 192 T 466 192 T 498 192"
    wave_b = "M 114 192 Q 130 210 146 192 T 178 192 T 210 192 T 242 192 T 274 192 T 306 192 T 338 192 T 370 192 T 402 192 T 434 192 T 466 192 T 498 192"

    # Subtle OLED scanlines
    oled_scans = "\n        ".join(
        f'<line x1="94" y1="{y}" x2="518" y2="{y}" stroke="#000000" stroke-width="1" opacity="0.22"/>'
        for y in range(74, 224, 4)
    )

    # Corner machined hex screws
    screws = []
    for sx, sy in ((34, 28), (646, 28), (34, 304), (646, 304)):
        screws.append(
            f'<circle cx="{sx}" cy="{sy}" r="6" fill="{screw_fill}" stroke="{body_stroke}" stroke-width="1"/>'
            f'<line x1="{sx - 3}" y1="{sy - 2}" x2="{sx + 3}" y2="{sy + 2}" stroke="{screw_slot}" stroke-width="1.5"/>'
        )

    return f"""<svg width="{w}" height="{h}" viewBox="0 0 {w} {h}" xmlns="http://www.w3.org/2000/svg" role="img">
  <defs>
    <linearGradient id="chassis_{m}" x1="0" y1="0" x2="0.4" y2="1">
      <stop offset="0%" stop-color="{body_top}"/>
      <stop offset="100%" stop-color="{body_bot}"/>
    </linearGradient>
    <linearGradient id="glassShine_{m}" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#ffffff" stop-opacity="0"/>
      <stop offset="46%" stop-color="#ffffff" stop-opacity="0"/>
      <stop offset="50%" stop-color="#ffffff" stop-opacity="0.14"/>
      <stop offset="54%" stop-color="#ffffff" stop-opacity="0"/>
      <stop offset="100%" stop-color="#ffffff" stop-opacity="0"/>
    </linearGradient>
    <filter id="unitShadow_{m}" x="-20%" y="-20%" width="140%" height="150%">
      <feGaussianBlur stdDeviation="8"/>
    </filter>
    <clipPath id="oledClip_{m}"><rect x="92" y="72" width="428" height="154" rx="10"/></clipPath>
  </defs>

  <!-- Breathing ground levitation shadow -->
  <ellipse cx="340" cy="336" rx="285" ry="10" fill="#000000" opacity="{0.42 if m == 'dark' else 0.16}" filter="url(#unitShadow_{m})">
    <animate attributeName="rx" values="285;268;285" dur="4.4s" repeatCount="indefinite"/>
    <animate attributeName="opacity" values="{0.42 if m == 'dark' else 0.16};{0.26 if m == 'dark' else 0.10};{0.42 if m == 'dark' else 0.16}" dur="4.4s" repeatCount="indefinite"/>
  </ellipse>

  <!-- Floating Hardware Unit (entrance rise + gentle zero-G levitation) -->
  <g transform="translate(0,18)" opacity="0">
    <animate attributeName="opacity" from="0" to="1" begin="0.1s" dur="0.55s" fill="freeze"/>
    <animateTransform id="unitEnter_{m}" attributeName="transform" type="translate" from="0 22" to="0 0" begin="0.1s" dur="0.65s" fill="freeze" calcMode="spline" keySplines="0.2 0.8 0.2 1"/>
    <animateTransform attributeName="transform" type="translate" values="0 0;0 -6;0 0" dur="4.4s" begin="unitEnter_{m}.end" repeatCount="indefinite" calcMode="spline" keySplines="0.45 0.05 0.55 0.95;0.45 0.05 0.55 0.95"/>

    <!-- Main enclosure -->
    <rect x="16" y="10" width="648" height="312" rx="22" fill="url(#chassis_{m})" stroke="{body_stroke}" stroke-width="1.5"/>
    <rect x="17.5" y="11.5" width="645" height="309" rx="20.5" fill="none" stroke="{bevel}" stroke-opacity="0.22"/>

    <!-- Machined corner screws -->
    {"".join(screws)}

    <!-- Top LED telemetry strip & model engraving -->
    {"".join(led_svg)}
    <text x="614" y="49" text-anchor="end" font-family="Consolas,monospace" font-size="10" font-weight="700" letter-spacing="1.4" fill="{label_col}">AJ-440 // NEURAL FIELD UNIT</text>
    <line x1="92" y1="60" x2="614" y2="60" stroke="{body_stroke}" stroke-opacity="0.55"/>

    <!-- Left speaker dot matrix -->
    {"".join(vent_dots)}

    <!-- Recessed Jet-Black 1-Bit OLED Glass Display -->
    <rect x="90" y="70" width="432" height="158" rx="12" fill="#040609" stroke="{body_stroke}" stroke-width="1.5"/>
    <g clip-path="url(#oledClip_{m})">
      <rect x="92" y="72" width="428" height="154" fill="#05070b"/>

      <!-- OLED Live Text Readout -->
      <text x="110" y="99" font-family="Consolas,monospace" font-size="10.5" font-weight="700" fill="#34d399">● KERNEL READY // GSV-2024-AIDS</text>
      <text x="502" y="99" text-anchor="end" font-family="Consolas,monospace" font-size="9.5" font-weight="700" fill="#64748b">[ XAI · RRF · AST ]</text>
      <text x="110" y="122" font-family="-apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif" font-size="18" font-weight="800" fill="#f8fafc">Aditya Jaiswal</text>
      <text x="110" y="141" font-family="Consolas,monospace" font-size="11" fill="#94a3b8">@AdityaJaiswal440 · AI &amp; MLOps Engineer</text>
      <text x="110" y="160" font-family="Consolas,monospace" font-size="10" fill="#22d3ee">{tel.total_contributions} CONTRS · {tel.active_days} ACTIVE DAYS · XAI + RRF</text>

      <!-- Dual-trace Oscilloscope / Chord Wave -->
      <rect x="110" y="170" width="392" height="44" rx="6" fill="#090d14" stroke="#1e293b"/>
      <path d="{wave_a}" fill="none" stroke="#22d3ee" stroke-width="1.8" opacity="0.9">
        <animate attributeName="d" values="{wave_a};{wave_b};{wave_a}" dur="2.6s" repeatCount="indefinite" calcMode="spline" keySplines="0.45 0.05 0.55 0.95;0.45 0.05 0.55 0.95"/>
      </path>
      <path d="{wave_b}" fill="none" stroke="#34d399" stroke-width="1.1" opacity="0.55">
        <animate attributeName="d" values="{wave_b};{wave_a};{wave_b}" dur="3.4s" repeatCount="indefinite" calcMode="spline" keySplines="0.45 0.05 0.55 0.95;0.45 0.05 0.55 0.95"/>
      </path>

      <!-- Subtle CRT scanlines + glass sweep -->
      {oled_scans}
      <rect x="-140" y="72" width="180" height="154" fill="url(#glassShine_{m})" transform="skewX(-18)">
        <animateTransform attributeName="transform" type="translate" values="0 0;780 0" dur="4.2s" begin="1.0s" repeatCount="indefinite" additive="sum"/>
      </rect>
    </g>

    <!-- Right Tactile Rotary Dial (Smoothly tuning model temperature / chord) -->
    <g transform="translate(580,142)">
      <circle cx="0" cy="0" r="42" fill="{dial_outer}" stroke="{body_stroke}" stroke-width="1.5"/>
      <circle cx="0" cy="0" r="34" fill="{dial_inner}" stroke="#22d3ee" stroke-opacity="0.35"/>
      <!-- Tick marks around dial -->
      <circle cx="-32" cy="18" r="1.8" fill="#64748b"/>
      <circle cx="-36" cy="0" r="1.8" fill="#64748b"/>
      <circle cx="-26" cy="-26" r="1.8" fill="#22d3ee"/>
      <circle cx="0" cy="-37" r="1.8" fill="#22d3ee"/>
      <circle cx="26" cy="-26" r="1.8" fill="#34d399"/>
      <circle cx="36" cy="0" r="1.8" fill="#34d399"/>
      <circle cx="32" cy="18" r="1.8" fill="#fb7185"/>
      <!-- Rotating notch -->
      <g>
        <animateTransform attributeName="transform" type="rotate" values="-35;48;-15;30;-35" dur="7.5s" repeatCount="indefinite" calcMode="spline" keySplines="0.4 0 0.6 1;0.4 0 0.6 1;0.4 0 0.6 1;0.4 0 0.6 1"/>
        <circle cx="0" cy="0" r="24" fill="{body_top}" stroke="{body_stroke}"/>
        <rect x="-2.2" y="-21" width="4.4" height="12" rx="2.2" fill="#22d3ee"/>
      </g>
    </g>
    <text x="580" y="204" text-anchor="middle" font-family="Consolas,monospace" font-size="9" font-weight="700" letter-spacing="1.2" fill="{label_col}">TEMP / GAIN</text>

    <!-- Bottom 4 Mechanical Keys + Status Indicator -->
    {"".join(keys_svg)}
    <rect x="534" y="252" width="96" height="50" rx="9" fill="#050608" opacity="0.35"/>
    <rect x="534" y="248" width="96" height="48" rx="9" fill="{key_fill}" stroke="{key_stroke}" stroke-width="1.2"/>
    <text x="582" y="268" text-anchor="middle" font-family="Consolas,monospace" font-size="9" font-weight="700" fill="{label_col}">MODE</text>
    <text x="582" y="285" text-anchor="middle" font-family="Consolas,monospace" font-size="11" font-weight="800" fill="{p.mint}">XAI·LIVE</text>
  </g>
</svg>"""


def _signal_grade(tel: Telemetry) -> tuple[str, float]:
    """Compute a deterministic signal grade and SVG ring dashoffset from telemetry."""
    score = (
        0.35 * min(1.0, tel.total_contributions / 600.0)
        + 0.25 * min(1.0, tel.active_days / 100.0)
        + 0.20 * min(1.0, tel.longest_streak / 14.0)
        + 0.20 * min(1.0, tel.flagship_stars / 10.0)
    )
    if score >= 0.92:
        grade = "S"
    elif score >= 0.80:
        grade = "A+"
    elif score >= 0.65:
        grade = "A"
    elif score >= 0.50:
        grade = "B+"
    else:
        grade = "B"
    circumference = 238.76
    fill_ratio = max(0.15, min(0.96, score))
    dashoffset = circumference * (1.0 - fill_ratio)
    return grade, dashoffset


def render_stats(p: Palette, tel: Telemetry) -> str:
    m = p.mode
    w, h = 480, 236
    grade, ring_offset = _signal_grade(tel)
    rows = [
        ("⚡", "12M Contributions", str(tel.total_contributions), min(1.0, tel.total_contributions / 800)),
        ("📦", "Total Commits", str(tel.total_commits), min(1.0, tel.total_commits / 750)),
        ("🔥", "Active Days", f"{tel.active_days}d", min(1.0, tel.active_days / 150)),
        ("🚀", "Peak Single Day", str(tel.peak_count), min(1.0, tel.peak_count / 150)),
        ("⛓️", "Longest Streak", f"{tel.longest_streak}d", min(1.0, tel.longest_streak / 21)),
        ("⭐", "Flagship Stars", str(tel.flagship_stars), min(1.0, tel.flagship_stars / 20)),
    ]

    row_svg = []
    for idx, (icon, label, val, ratio) in enumerate(rows):
        y = 66 + idx * 27
        bar_w = max(14.0, ratio * 155.0)
        beg = 0.12 + idx * 0.08
        row_svg.append(
            f'<g opacity="0" transform="translate(-30,0)">'
            f'<animate attributeName="opacity" from="0" to="1" begin="{beg:.2f}s" dur="0.4s" fill="freeze"/>'
            f'<animateTransform attributeName="transform" type="translate" from="-30 0" to="0 0" begin="{beg:.2f}s" dur="0.45s" fill="freeze" calcMode="spline" keySplines="0.2 0.8 0.2 1"/>'
            f'<text x="22" y="{y}" font-size="12">{icon}</text>'
            f'<text x="42" y="{y}" font-family="-apple-system,BlinkMacSystemFont,\'Segoe UI\',sans-serif" font-size="12.5" font-weight="600" fill="{p.text}">{esc(label)}</text>'
            f'<rect x="178" y="{y-10}" width="155" height="8" rx="4" fill="{p.track}"/>'
            f'<rect x="178" y="{y-10}" width="0" height="8" rx="4" fill="url(#barG_{m})">'
            f'<animate attributeName="width" from="0" to="{bar_w:.1f}" begin="{beg+0.15:.2f}s" dur="0.85s" fill="freeze" calcMode="spline" keySplines="0.2 0.8 0.2 1"/>'
            f'</rect>'
            f'<text x="342" y="{y}" font-family="Consolas,monospace" font-size="12" font-weight="700" fill="{p.cyan}">{esc(val)}</text>'
            f'</g>'
        )

    return f"""<svg width="{w}" height="{h}" viewBox="0 0 {w} {h}" xmlns="http://www.w3.org/2000/svg" role="img">
  <defs>
    <linearGradient id="sBg_{m}" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="{p.surface}"/>
      <stop offset="100%" stop-color="{p.bg_a}"/>
    </linearGradient>
    <linearGradient id="barG_{m}" x1="0" y1="0" x2="1" y2="0">
      <stop offset="0%" stop-color="{p.cyan}"/>
      <stop offset="100%" stop-color="{p.mint}"/>
    </linearGradient>
    <linearGradient id="ringG_{m}" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="{p.cyan}"/>
      <stop offset="100%" stop-color="{p.mint}"/>
    </linearGradient>
  </defs>
  <rect x="0.5" y="0.5" width="{w-1}" height="{h-1}" rx="14" fill="url(#sBg_{m})" stroke="{p.border_accent}" stroke-opacity="0.45"/>
  <text x="22" y="34" font-family="Consolas,monospace" font-size="14" font-weight="800" fill="{p.cyan}" letter-spacing="0.6">LIVE GITHUB TELEMETRY</text>
  {"".join(row_svg)}
  <!-- Circular Grade Gauge -->
  <g transform="translate(422,118) rotate(-90)">
    <circle r="38" fill="none" stroke="{p.track}" stroke-width="8"/>
    <circle r="38" fill="none" stroke="url(#ringG_{m})" stroke-width="8" stroke-linecap="round"
      stroke-dasharray="238.76 238.76" stroke-dashoffset="238.76">
      <animate attributeName="stroke-dashoffset" from="238.76" to="{ring_offset:.1f}" begin="0.5s" dur="1.3s" fill="freeze" calcMode="spline" keySplines="0.2 0.8 0.2 1"/>
    </circle>
  </g>
  <text x="422" y="125" text-anchor="middle" font-family="-apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif" font-size="22" font-weight="800" fill="{p.text}" opacity="0">
    <animate attributeName="opacity" from="0" to="1" begin="1.5s" dur="0.4s" fill="freeze"/>
    {esc(grade)}
  </text>
  <text x="422" y="142" text-anchor="middle" font-family="Consolas,monospace" font-size="8.5" letter-spacing="1.4" fill="{p.text_dim}">SIGNAL</text>
</svg>"""


def render_langs(p: Palette, tel: Telemetry) -> str:
    m = p.mode
    w, h = 480, 236
    langs = tel.languages[:5]
    max_pct = max((l.pct for l in langs), default=100.0) or 100.0

    rows_svg = []
    for idx, lang in enumerate(langs):
        y = 70 + idx * 33
        beg = 0.14 + idx * 0.09
        # Scale bar relative to 100% with clean visual floor
        bar_w = max(14.0, (lang.pct / max_pct) * 240.0)
        rows_svg.append(
            f'<g opacity="0">'
            f'<animate attributeName="opacity" from="0" to="1" begin="{beg:.2f}s" dur="0.35s" fill="freeze"/>'
            f'<circle cx="28" cy="{y-4}" r="4.5" fill="{esc(lang.color)}"/>'
            f'<text x="42" y="{y}" font-family="-apple-system,BlinkMacSystemFont,\'Segoe UI\',sans-serif" font-size="12.5" font-weight="600" fill="{p.text}">{esc(lang.name)}</text>'
            f'<rect x="148" y="{y-9}" width="245" height="9" rx="4.5" fill="{p.track}"/>'
            f'<rect x="148" y="{y-9}" width="0" height="9" rx="4.5" fill="{esc(lang.color)}">'
            f'<animate attributeName="width" from="0" to="{bar_w:.1f}" begin="{beg+0.15:.2f}s" dur="0.85s" fill="freeze" calcMode="spline" keySplines="0.2 0.8 0.2 1"/>'
            f'</rect>'
            f'<text x="456" y="{y}" text-anchor="end" font-family="Consolas,monospace" font-size="12" font-weight="700" fill="{p.cyan}">{lang.pct:.1f}%</text>'
            f'</g>'
        )

    return f"""<svg width="{w}" height="{h}" viewBox="0 0 {w} {h}" xmlns="http://www.w3.org/2000/svg" role="img">
  <defs>
    <linearGradient id="lBg_{m}" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="{p.surface}"/>
      <stop offset="100%" stop-color="{p.bg_a}"/>
    </linearGradient>
  </defs>
  <rect x="0.5" y="0.5" width="{w-1}" height="{h-1}" rx="14" fill="url(#lBg_{m})" stroke="{p.border_accent}" stroke-opacity="0.45"/>
  <text x="22" y="34" font-family="Consolas,monospace" font-size="14" font-weight="800" fill="{p.cyan}" letter-spacing="0.6">SOURCE CODE STACK</text>
  <text x="458" y="34" text-anchor="end" font-family="Consolas,monospace" font-size="10" fill="{p.text_dim}">NON-IPYNB BYTES</text>
  {"".join(rows_svg)}
</svg>"""


def render_trophies(p: Palette, tel: Telemetry) -> str:
    m = p.mode
    w, h = 990, 200
    its_commits = tel.repo_commits.get(
        "Coder-Aayush26/Intelligent-Transportation-System-Project",
        DEFAULT_REPO_COMMITS["Coder-Aayush26/Intelligent-Transportation-System-Project"],
    )
    cards = [
        ("99.99%", "Neral-AI", "Recall · Atomic SHAP", p.cyan),
        ("<3m", "TensorRank", "100K CPU Offline", p.mint),
        (str(its_commits), "ITS Mobility", "Gemini + VAPID Push", p.cyan),
        ("YC RFS", "Self-Maint API", "AST → Auto PR Agent", p.rose),
        ("4x", "Hackathons", "Adobe·India·Tata·Odoo", p.mint),
        (str(tel.total_contributions), "12M Signal", f"{tel.active_days} Active Days", p.cyan),
    ]

    cells = []
    for idx, (badge, title, sub, col) in enumerate(cards):
        tx = 16 + idx * 162
        beg = 0.12 + idx * 0.09
        shine_beg = 1.0 + idx * 0.35
        cells.append(
            f'<g opacity="0" transform="translate({tx},32) scale(0.86)">'
            f'<animate attributeName="opacity" from="0" to="1" begin="{beg:.2f}s" dur="0.4s" fill="freeze"/>'
            f'<animateTransform attributeName="transform" type="translate" from="{tx} 32" to="{tx} 16" begin="{beg:.2f}s" dur="0.45s" fill="freeze" additive="replace" calcMode="spline" keySplines="0.25 0.9 0.4 1"/>'
            f'<animateTransform attributeName="transform" type="scale" from="0.86" to="1" begin="{beg:.2f}s" dur="0.45s" fill="freeze" additive="sum" calcMode="spline" keySplines="0.25 0.9 0.4 1"/>'
            f'<clipPath id="tClip_{m}_{idx}"><rect x="0" y="0" width="148" height="168" rx="14"/></clipPath>'
            f'<rect x="0" y="0" width="148" height="168" rx="14" fill="url(#tBg_{m})" stroke="{col}" stroke-opacity="0.6"/>'
            f'<g clip-path="url(#tClip_{m}_{idx})">'
            f'<circle cx="74" cy="58" r="31" fill="none" stroke="{col}" stroke-width="2.5" opacity="0.6">'
            f'<animate attributeName="r" values="31;34;31" dur="2.5s" begin="{beg+0.5:.2f}s" repeatCount="indefinite"/>'
            f'</circle>'
            f'<text x="74" y="64" text-anchor="middle" font-family="Consolas,monospace" font-size="14.5" font-weight="800" fill="{col}">{esc(badge)}</text>'
            f'<text x="74" y="118" text-anchor="middle" font-family="-apple-system,BlinkMacSystemFont,\'Segoe UI\',sans-serif" font-size="13" font-weight="700" fill="{p.text}">{esc(title)}</text>'
            f'<text x="74" y="138" text-anchor="middle" font-family="Consolas,monospace" font-size="10" fill="{p.text_sub}">{esc(sub)}</text>'
            f'<rect x="-148" y="0" width="70" height="168" fill="url(#tShine_{m})" transform="skewX(-20)">'
            f'<animateTransform attributeName="transform" type="translate" values="0 0;355 0" dur="3.6s" begin="{shine_beg:.2f}s" repeatCount="indefinite" additive="sum"/>'
            f'</rect>'
            f'</g>'
            f'</g>'
        )

    return f"""<svg width="{w}" height="{h}" viewBox="0 0 {w} {h}" xmlns="http://www.w3.org/2000/svg" role="img">
  <defs>
    <linearGradient id="tBg_{m}" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="{p.surface}"/>
      <stop offset="100%" stop-color="{p.bg_a}"/>
    </linearGradient>
    <linearGradient id="tShine_{m}" x1="0" y1="0" x2="1" y2="0">
      <stop offset="0%" stop-color="#ffffff" stop-opacity="0"/>
      <stop offset="50%" stop-color="#ffffff" stop-opacity="0.22"/>
      <stop offset="100%" stop-color="#ffffff" stop-opacity="0"/>
    </linearGradient>
  </defs>
  {"".join(cells)}
</svg>"""


def _iso_voxel(
    cx: float,
    cy: float,
    hw: float,
    hh: float,
    height: float,
    top_c: str,
    left_c: str,
    right_c: str,
    stroke_c: str = "",
    delay: float = 0.0,
) -> str:
    """Render a 3-face isometric voxel prism centered at ground (cx, cy)."""
    yt = cy - height
    top_pts = f"{cx:.1f},{yt - hh:.1f} {cx + hw:.1f},{yt:.1f} {cx:.1f},{yt + hh:.1f} {cx - hw:.1f},{yt:.1f}"
    left_pts = f"{cx - hw:.1f},{yt:.1f} {cx:.1f},{yt + hh:.1f} {cx:.1f},{cy + hh:.1f} {cx - hw:.1f},{cy:.1f}"
    right_pts = f"{cx:.1f},{yt + hh:.1f} {cx + hw:.1f},{yt:.1f} {cx + hw:.1f},{cy:.1f} {cx:.1f},{cy + hh:.1f}"
    st = f' stroke="{stroke_c}" stroke-width="0.45"' if stroke_c else ""
    anim = (
        f'<animate attributeName="opacity" from="0" to="1" begin="{delay:.2f}s" dur="0.32s" fill="freeze"/>'
        if delay > 0
        else ""
    )
    op = ' opacity="0"' if delay > 0 else ""
    return (
        f'<g{op}>{anim}'
        f'<polygon points="{left_pts}" fill="{left_c}"{st}/>'
        f'<polygon points="{right_pts}" fill="{right_c}"{st}/>'
        f'<polygon points="{top_pts}" fill="{top_c}"{st}/>'
        f'</g>'
    )


def render_skyline(p: Palette, tel: Telemetry) -> str:
    """Render a 52-week 3D isometric contribution voxel skyline + rhythm HUD."""
    m = p.mode
    w, h = 990, 382

    weeks = tel.calendar_weeks[-52:]
    total_days = sum(len(wk) for wk in weeks) or 365
    active_avg = tel.total_contributions / max(1, tel.active_days)
    try:
        peak_short = datetime.strptime(tel.peak_date[:10], "%Y-%m-%d").strftime("%b %d, %Y")
    except ValueError:
        peak_short = tel.peak_date

    day_names = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"]
    wd = tel.weekday_totals[:7] if len(tel.weekday_totals) == 7 else [0] * 7
    max_wd = max(wd) or 1
    top_day_idx = max(range(7), key=lambda i: wd[i])
    weekend_sum = wd[0] + wd[6]
    total_wd_sum = sum(wd) or 1
    we_pct = round((weekend_sum / total_wd_sum) * 100)
    wd_pct = 100 - we_pct

    # Left HUD 2x2 KPI tiles
    kpis = [
        (22, 68, "12M TOTAL", str(tel.total_contributions), f"{tel.total_commits} commits · {tel.total_prs} PRs", p.text),
        (190, 68, "PEAK DAY", str(tel.peak_count), peak_short, p.rose),
        (22, 126, "ACTIVE AVG", f"{active_avg:.1f}/d", f"{tel.active_days} / {total_days} active days", p.cyan),
        (190, 126, "STREAK", f"{tel.longest_streak}d", f"best · {tel.current_streak}d active", p.mint),
    ]
    kpi_svg = []
    for kx, ky, klabel, kval, ksub, kcol in kpis:
        kpi_svg.append(
            f'<rect x="{kx}" y="{ky}" width="158" height="50" rx="8" fill="{p.surface_alt}" stroke="{p.border}"/>'
            f'<text x="{kx + 11}" y="{ky + 16}" font-family="Consolas,monospace" font-size="9.5" font-weight="700" fill="{p.text_dim}">{esc(klabel)}</text>'
            f'<text x="{kx + 146}" y="{ky + 26}" text-anchor="end" font-family="-apple-system,BlinkMacSystemFont,\'Segoe UI\',sans-serif" font-size="18" font-weight="800" fill="{kcol}">{esc(kval)}</text>'
            f'<text x="{kx + 11}" y="{ky + 41}" font-family="Consolas,monospace" font-size="9.5" fill="{p.text_sub}">{esc(ksub)}</text>'
        )

    # Weekday rhythm bars
    rhythm_svg = []
    for idx, dname in enumerate(day_names):
        ry = 216 + idx * 18.5
        cnt = wd[idx]
        bw = max(6.0, (cnt / max_wd) * 242.0)
        is_top = idx == top_day_idx
        bar_col = p.mint if is_top else p.cyan
        beg = 0.15 + idx * 0.06
        rhythm_svg.append(
            f'<text x="22" y="{ry}" font-family="Consolas,monospace" font-size="10.5" font-weight="{"700" if is_top else "400"}" fill="{p.text if is_top else p.text_sub}">{dname}</text>'
            f'<rect x="58" y="{ry - 8}" width="248" height="7" rx="3.5" fill="{p.track}"/>'
            f'<rect x="58" y="{ry - 8}" width="0" height="7" rx="3.5" fill="{bar_col}">'
            f'<animate attributeName="width" from="0" to="{bw:.1f}" begin="{beg:.2f}s" dur="0.7s" fill="freeze" calcMode="spline" keySplines="0.2 0.8 0.2 1"/>'
            f'</rect>'
            f'<text x="348" y="{ry}" text-anchor="end" font-family="Consolas,monospace" font-size="10.5" font-weight="700" fill="{bar_col if is_top else p.text_dim}">{cnt}</text>'
        )

    # 3D Isometric Voxel Skyline on right canvas
    ox, oy = 472.0, 92.0
    dx, dy = 8.9, 4.1
    hw, hh = 7.7, 3.55
    n_weeks = len(weeks)

    # Plinth base wafer slab beneath the 52x7 grid
    pad = 1.15
    c00 = (ox - (0 - (-pad)) * dx, oy + (0 - pad) * dy + 5)
    c10 = (ox + ((n_weeks - 1 + pad) - (-pad)) * dx, oy + ((n_weeks - 1 + pad) - pad) * dy + 5)
    c11 = (ox + ((n_weeks - 1 + pad) - (6 + pad)) * dx, oy + ((n_weeks - 1 + pad) + (6 + pad)) * dy + 5)
    c01 = (ox + ((-pad) - (6 + pad)) * dx, oy + ((-pad) + (6 + pad)) * dy + 5)
    plinth_top = f"{c00[0]:.1f},{c00[1]:.1f} {c10[0]:.1f},{c10[1]:.1f} {c11[0]:.1f},{c11[1]:.1f} {c01[0]:.1f},{c01[1]:.1f}"
    plinth_l = f"{c01[0]:.1f},{c01[1]:.1f} {c11[0]:.1f},{c11[1]:.1f} {c11[0]:.1f},{c11[1] + 7:.1f} {c01[0]:.1f},{c01[1] + 7:.1f}"
    plinth_r = f"{c11[0]:.1f},{c11[1]:.1f} {c10[0]:.1f},{c10[1]:.1f} {c10[0]:.1f},{c10[1] + 7:.1f} {c11[0]:.1f},{c11[1] + 7:.1f}"

    if m == "dark":
        plinth_colors = ("#0d121b", "#090c12", "#06080d")
        tiers = [
            ("#151c28", "#101620", "#0b0f17", "#1e293b"),  # 0
            ("#155e75", "#0e4b60", "#083344", "#22d3ee"),  # 1-2
            ("#22d3ee", "#0891b2", "#0e7490", "#67e8f9"),  # 3-6
            ("#34d399", "#10b981", "#047857", "#6ee7b7"),  # 7-18
            ("#fb7185", "#e11d48", "#9f1239", "#fda4af"),  # 19+
        ]
    else:
        plinth_colors = ("#e2e8f0", "#cbd5e1", "#94a3b8")
        tiers = [
            ("#e2e8f0", "#cbd5e1", "#94a3b8", "#cbd5e1"),  # 0
            ("#7dd3fc", "#38bdf8", "#0284c7", "#0284c7"),  # 1-2
            ("#22d3ee", "#06b6d4", "#0891b2", "#0e7490"),  # 3-6
            ("#34d399", "#10b981", "#059669", "#047857"),  # 7-18
            ("#fb7185", "#e11d48", "#be123c", "#9f1239"),  # 19+
        ]

    # Collect cells in strict back-to-front isometric painter's order (col + row ascending)
    cells: list[tuple[int, int, int, str]] = []
    peak_coords: tuple[float, float, int, str] = (0.0, 0.0, 0, "")
    for col, wk in enumerate(weeks):
        for row, (cnt, dstr) in enumerate(wk):
            cells.append((col + row, col, row, f"{cnt}|{dstr}"))

    cells.sort(key=lambda item: (item[0], item[1]))

    voxels_svg = []
    for _, col, row, payload in cells:
        cnt_str, dstr = payload.split("|", 1)
        cnt = int(cnt_str)
        cx = ox + (col - row) * dx
        cy = oy + (col + row) * dy
        if cnt == 0:
            vh = 2.2
            t_col, l_col, r_col, st_col = tiers[0]
        else:
            vh = 5.5 + min(74.0, (cnt ** 0.5) * 6.7)
            tier_idx = 1 if cnt <= 2 else 2 if cnt <= 6 else 3 if cnt <= 18 else 4
            t_col, l_col, r_col, st_col = tiers[tier_idx]
        if cnt > peak_coords[2]:
            peak_coords = (cx, cy - vh - hh, cnt, dstr)
        voxels_svg.append(
            _iso_voxel(cx, cy, hw, hh, vh, t_col, l_col, r_col, stroke_c=st_col, delay=0.04 + col * 0.015)
        )

    # Pulsing beacon above highest peak tower
    px, py_roof, p_cnt, p_date = peak_coords
    beacon_svg = ""
    if p_cnt > 0:
        b_y = max(38.0, py_roof - 22.0)
        tag_x = min(870.0, px + 26.0)
        tag_y = max(36.0, b_y - 4.0)
        try:
            p_short = datetime.strptime(p_date[:10], "%Y-%m-%d").strftime("%b %d")
        except ValueError:
            p_short = p_date
        beacon_svg = f"""
  <line x1="{px:.1f}" y1="{py_roof - 2:.1f}" x2="{px:.1f}" y2="{b_y + 7:.1f}" stroke="{p.rose}" stroke-width="1" stroke-dasharray="2 2"/>
  <polygon points="{px:.1f},{b_y - 6:.1f} {px + 5:.1f},{b_y:.1f} {px:.1f},{b_y + 6:.1f} {px - 5:.1f},{b_y:.1f}" fill="{p.rose}">
    <animate attributeName="opacity" values="1;0.35;1" dur="1.8s" repeatCount="indefinite"/>
  </polygon>
  <line x1="{px + 6:.1f}" y1="{b_y:.1f}" x2="{tag_x - 4:.1f}" y2="{tag_y:.1f}" stroke="{p.rose}" stroke-width="1" opacity="0.75"/>
  <rect x="{tag_x - 4:.1f}" y="{tag_y - 13:.1f}" width="118" height="20" rx="5" fill="{p.surface_alt}" stroke="{p.rose}" stroke-opacity="0.8"/>
  <text x="{tag_x + 55:.1f}" y="{tag_y + 0.5:.1f}" text-anchor="middle" font-family="Consolas,monospace" font-size="9.5" font-weight="700" fill="{p.rose}">PEAK: {p_cnt} · {esc(p_short)}</text>"""

    # Legend strip (bottom right)
    leg_labels = [("0", tiers[0][0]), ("1–2", tiers[1][0]), ("3–6", tiers[2][0]), ("7–18", tiers[3][0]), ("19+", tiers[4][0])]
    leg_svg = []
    for idx, (ltxt, lcol) in enumerate(leg_labels):
        lx = 716 + idx * 52
        leg_svg.append(
            f'<rect x="{lx}" y="348" width="9" height="9" rx="2" fill="{lcol}"/>'
            f'<text x="{lx + 13}" y="356" font-family="Consolas,monospace" font-size="9.5" fill="{p.text_dim}">{ltxt}</text>'
        )

    return f"""<svg width="{w}" height="{h}" viewBox="0 0 {w} {h}" xmlns="http://www.w3.org/2000/svg" role="img">
  <defs>
    <linearGradient id="skyBg_{m}" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="{p.surface}"/>
      <stop offset="100%" stop-color="{p.bg_a}"/>
    </linearGradient>
  </defs>
  <rect x="0.5" y="0.5" width="{w-1}" height="{h-1}" rx="14" fill="url(#skyBg_{m})" stroke="{p.border_accent}" stroke-opacity="0.45"/>
  {_dither_corner(922, 16, p.cyan, flip_x=True)}

  <!-- Left HUD -->
  <text x="22" y="34" font-family="Consolas,monospace" font-size="14" font-weight="800" fill="{p.cyan}" letter-spacing="0.6">3D CONTRIBUTION SKYLINE</text>
  <text x="22" y="51" font-family="Consolas,monospace" font-size="10" fill="{p.text_dim}">52-WEEK ISOMETRIC TOPOLOGY · LIVE GRAPHQL</text>

  {"".join(kpi_svg)}

  <text x="22" y="198" font-family="Consolas,monospace" font-size="10.5" font-weight="700" fill="{p.cyan}" letter-spacing="0.8">WEEKLY COMMIT RHYTHM</text>
  {"".join(rhythm_svg)}

  <line x1="22" y1="342" x2="348" y2="342" stroke="{p.border}"/>
  <text x="22" y="361" font-family="Consolas,monospace" font-size="10" fill="{p.text_sub}">WEEKDAY <tspan fill="{p.text}" font-weight="700">{wd_pct}%</tspan> · WEEKEND <tspan fill="{p.text}" font-weight="700">{we_pct}%</tspan> · TOP: <tspan fill="{p.mint}" font-weight="700">{day_names[top_day_idx].upper()}</tspan></text>

  <!-- Vertical divider -->
  <line x1="368" y1="22" x2="368" y2="362" stroke="{p.border}"/>

  <!-- Isometric Base Wafer Plinth -->
  <polygon points="{plinth_l}" fill="{plinth_colors[1]}"/>
  <polygon points="{plinth_r}" fill="{plinth_colors[2]}"/>
  <polygon points="{plinth_top}" fill="{plinth_colors[0]}" stroke="{p.border_accent}" stroke-opacity="0.25"/>

  <!-- 3D Voxel Towers -->
  {"".join(voxels_svg)}
  {beacon_svg}

  <!-- Legend -->
  <text x="668" y="356" font-family="Consolas,monospace" font-size="9.5" fill="{p.text_dim}">SCALE:</text>
  {"".join(leg_svg)}
</svg>"""


def _star_tag(stars: int) -> str:
    return f" · `{stars}★`" if stars > 0 else ""


def render_flagship_table(tel: Telemetry) -> str:
    neral_stars = tel.repo_stars.get("AdityaJaiswal440/Neral-AI-Platform", DEFAULT_REPO_STARS["AdityaJaiswal440/Neral-AI-Platform"])
    tr_stars = tel.repo_stars.get("AdityaJaiswal440/TensorRank-IndiaRuns", DEFAULT_REPO_STARS["AdityaJaiswal440/TensorRank-IndiaRuns"])
    its_stars = tel.repo_stars.get(
        "Coder-Aayush26/Intelligent-Transportation-System-Project",
        DEFAULT_REPO_STARS["Coder-Aayush26/Intelligent-Transportation-System-Project"],
    )
    self_stars = tel.repo_stars.get("AdityaJaiswal440/Self-Maintaining-APIs", DEFAULT_REPO_STARS["AdityaJaiswal440/Self-Maintaining-APIs"])
    its_commits = tel.repo_commits.get(
        "Coder-Aayush26/Intelligent-Transportation-System-Project",
        DEFAULT_REPO_COMMITS["Coder-Aayush26/Intelligent-Transportation-System-Project"],
    )
    return "\n".join(
        [
            "| System | Role | Architecture &amp; Stack | Verified Impact |",
            "|---|---|---|---|",
            f"| **[Neral-AI-Platform](https://github.com/AdityaJaiswal440/Neral-AI-Platform)** | Lead Architect{_star_tag(neral_stars)} | Closes `ColumnTransformer` **Index Displacement** via **Atomic SHAP Alignment** (`get_feature_names_out()` bijection), cost-sensitive XGBoost (`spw=10`), Fail-Closed FastAPI + Streamlit Docker gateway | **99.99% Recall / 96.4% F1** (Aviation) · **84.3% Recall / 0.89 PR-AUC** (E-comm) · [Live App](https://neral-ai.streamlit.app) |",
            f"| **[TensorRank-IndiaRuns](https://github.com/AdityaJaiswal440/TensorRank-IndiaRuns)** | Core Author{_star_tag(tr_stars)} | `rank_bm25` + `all-MiniLM-L6-v2` + HyDE + **RRF (`k=60`)**, **36-rule structural fraud detector**, entity-grounded procedural justifications | Ranks **100,000 candidates** in **&lt;3 min**, CPU-only, `--network none`, **&lt;4–9 GB RAM** |",
            f"| **[Intelligent-Transportation-System-Project](https://github.com/Coder-Aayush26/Intelligent-Transportation-System-Project)** | Major Contributor (**{its_commits} commits**){_star_tag(its_stars)} | Stage-1 **Gemini Vision + Pillow** screening, **6-factor confidence engine**, **100m Haversine clustering**, proximity radar, consensus resolution, **VAPID Web Push** | Full-stack FastAPI + MongoDB + React 19 GIS platform with **11 test suites** &amp; **2 km** spatial push |",
            f"| **[Self-Maintaining-APIs](https://github.com/AdityaJaiswal440/Self-Maintaining-APIs)** | Deployment Fork{_star_tag(self_stars)} | 4-stage YC RFS **API Change Agent** (`Changelog → AST Scan → Minimal Diff → Auto PR`) via Groq/Gemini/Anthropic + SSE; Vercel/Render CORS &amp; routing | End-to-end Stripe `Charge → PaymentIntent` migration with zero-key mock + live PR mode |",
        ]
    )


def render_recent_shipped(tel: Telemetry) -> str:
    feed_rows = [
        "| Date | System | Commit | Change |",
        "| :--- | :--- | :---: | :--- |",
    ]
    for c in tel.recent_commits:
        feed_rows.append(
            f"| `{c.date}` | **[{c.repo}](https://github.com/{c.full_repo})** | "
            f"[`{c.sha}`](https://github.com/{c.full_repo}/commit/{c.sha}) | {truncate(c.message, 64)} |"
        )
    return "\n".join(feed_rows)


def render_readme(tel: Telemetry) -> str:
    flagship_md = render_flagship_table(tel)
    feed_md = render_recent_shipped(tel)

    return f"""<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="./assets/banner.svg?v=1">
  <source media="(prefers-color-scheme: light)" srcset="./assets/banner-light.svg?v=1">
  <img src="./assets/banner.svg?v=1" alt="Aditya Jaiswal — 1-Bit AI Systems Banner" width="100%">
</picture>

<br/>

<a href="https://www.linkedin.com/in/19adityajaiswal/"><img src="https://img.shields.io/badge/LinkedIn-connect-22d3ee?style=for-the-badge&logo=linkedin&logoColor=22d3ee&labelColor=0b0f17" alt="LinkedIn"/></a>
<a href="https://neral-ai.streamlit.app"><img src="https://img.shields.io/badge/Neral_AI-live_demo-34d399?style=for-the-badge&logo=streamlit&logoColor=34d399&labelColor=0b0f17" alt="Neral AI Live"/></a>
<a href="https://x.com/adiflowss"><img src="https://img.shields.io/badge/X-@adiflowss-e2e8f0?style=for-the-badge&logo=x&logoColor=f8fafc&labelColor=0b0f17" alt="X"/></a>
<a href="mailto:jaiswalaadi193919@gmail.com"><img src="https://img.shields.io/badge/Email-ping_me-fb7185?style=for-the-badge&logo=gmail&logoColor=fb7185&labelColor=0b0f17" alt="Email"/></a>
<img src="https://komarev.com/ghpvc/?username=AdityaJaiswal440&style=for-the-badge&color=22d3ee&labelColor=0b0f17" alt="Profile views"/>

</div>

<br/>

<div align="center">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="./assets/field-unit.svg?v=1">
  <source media="(prefers-color-scheme: light)" srcset="./assets/field-unit-light.svg?v=1">
  <img src="./assets/field-unit.svg?v=1" alt="Aditya Jaiswal — AJ-440 Neural Field Unit" width="660">
</picture>
</div>

<br/>

## `> whoami`

```yaml
name: Aditya Jaiswal
handle: "@AdityaJaiswal440"
education: B.Tech in AI & Data Science
university: Gati Shakti Vishwavidyalaya (GSV), Vadodara (Aug 2024 – Jun 2028)
focus:
  - Transformers, RAG, Gen-AI, LLMs, LangChain & Agentic Frameworks
  - Explainable AI & Atomic SHAP Alignment
  - Autonomous Code Remediation & Production MLOps
hackathons:
  - Adobe India Hackathon
  - IndiaRuns Hackathon (Redrob Track 01)
  - Tata Innovent
  - Odoo Hackathon
philosophy: >
  I often do talk to myself.
  Rhetoric interpretation of the world is the biggest lie.
off_the_clock: Vocalist, guitarist, song-writer, composer and biggest enthusiast of music.
```

---

<div align="center">

### `> telemetry.live`

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="./assets/stats.svg?v=1">
  <source media="(prefers-color-scheme: light)" srcset="./assets/stats-light.svg?v=1">
  <img src="./assets/stats.svg?v=1" alt="GitHub Live Telemetry" width="49%">
</picture>
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="./assets/langs.svg?v=1">
  <source media="(prefers-color-scheme: light)" srcset="./assets/langs-light.svg?v=1">
  <img src="./assets/langs.svg?v=1" alt="Source Code Stack" width="49%">
</picture>

<br/>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="./assets/skyline.svg?v=1">
  <source media="(prefers-color-scheme: light)" srcset="./assets/skyline-light.svg?v=1">
  <img src="./assets/skyline.svg?v=1" alt="3D Isometric 52-Week Contribution Skyline" width="100%">
</picture>

<sub>Auto-synced every 12h via GitHub Actions directly from GitHub GraphQL (no rate-limited third-party Vercel widgets).</sub>

### `> engineering.trophies`

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="./assets/trophies.svg?v=1">
  <source media="(prefers-color-scheme: light)" srcset="./assets/trophies-light.svg?v=1">
  <img src="./assets/trophies.svg?v=1" alt="Engineering Milestones" width="100%">
</picture>

</div>

<br/>

## `> flagship.systems`

<!-- FLAGSHIP_SYSTEMS_START -->
{flagship_md}
<!-- FLAGSHIP_SYSTEMS_END -->

<br/>

### `> recently.shipped` *(Auto-Updated)*

<!-- RECENT_SHIPPED_START -->
{feed_md}
<!-- RECENT_SHIPPED_END -->

<br/>

## `> tech.stack`

<div align="center">

**AI · ML · Retrieval**
![Python](https://img.shields.io/badge/Python-0b0f17?style=for-the-badge&logo=python&logoColor=22d3ee)
![PyTorch](https://img.shields.io/badge/PyTorch-0b0f17?style=for-the-badge&logo=pytorch&logoColor=fb7185)
![XGBoost](https://img.shields.io/badge/XGBoost-0b0f17?style=for-the-badge&logo=xgboost&logoColor=34d399)
![scikit-learn](https://img.shields.io/badge/scikit--learn-0b0f17?style=for-the-badge&logo=scikitlearn&logoColor=22d3ee)
![SHAP](https://img.shields.io/badge/SHAP-0b0f17?style=for-the-badge&logoColor=f8fafc)
![HuggingFace](https://img.shields.io/badge/HuggingFace-0b0f17?style=for-the-badge&logo=huggingface&logoColor=22d3ee)
![Gemini](https://img.shields.io/badge/Gemini_Vision-0b0f17?style=for-the-badge&logo=googlegemini&logoColor=34d399)

**Systems · APIs · Infra**
![FastAPI](https://img.shields.io/badge/FastAPI-0b0f17?style=for-the-badge&logo=fastapi&logoColor=34d399)
![Docker](https://img.shields.io/badge/Docker-0b0f17?style=for-the-badge&logo=docker&logoColor=22d3ee)
![MongoDB](https://img.shields.io/badge/MongoDB-0b0f17?style=for-the-badge&logo=mongodb&logoColor=34d399)
![React](https://img.shields.io/badge/React_19-0b0f17?style=for-the-badge&logo=react&logoColor=22d3ee)
![Streamlit](https://img.shields.io/badge/Streamlit-0b0f17?style=for-the-badge&logo=streamlit&logoColor=fb7185)
![Linux](https://img.shields.io/badge/Linux-0b0f17?style=for-the-badge&logo=linux&logoColor=f8fafc)
![Git](https://img.shields.io/badge/Git-0b0f17?style=for-the-badge&logo=git&logoColor=fb7185)

</div>

<br/>

<div align="center">

### `> contribution.grid`

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/AdityaJaiswal440/AdityaJaiswal440/output/github-contribution-grid-snake-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/AdityaJaiswal440/AdityaJaiswal440/output/github-contribution-grid-snake.svg">
  <img src="https://raw.githubusercontent.com/AdityaJaiswal440/AdityaJaiswal440/output/github-contribution-grid-snake-dark.svg" alt="Contribution snake animation" width="100%">
</picture>

</div>

<br/>

<div align="center">
<sub><code>// ship deterministic systems. debug chord progressions.</code></sub>
</div>
"""


def _replace_marker_block(text: str, start_marker: str, end_marker: str, body: str) -> tuple[str, bool]:
    """Replace content between HTML comment markers while preserving surrounding edits."""
    pattern = re.compile(rf"({re.escape(start_marker)}\n).*?(\n{re.escape(end_marker)})", re.DOTALL)
    updated, count = pattern.subn(lambda m: f"{m.group(1)}{body}{m.group(2)}", text, count=1)
    return updated, count > 0


def update_readme(readme_path: Path, tel: Telemetry, full_readme: bool = False) -> None:
    if full_readme or not readme_path.exists():
        readme_path.write_text(render_readme(tel), encoding="utf-8")
        return

    current = readme_path.read_text(encoding="utf-8")
    updated, has_recent = _replace_marker_block(
        current, "<!-- RECENT_SHIPPED_START -->", "<!-- RECENT_SHIPPED_END -->", render_recent_shipped(tel)
    )
    if not has_recent:
        readme_path.write_text(render_readme(tel), encoding="utf-8")
        return

    updated, _ = _replace_marker_block(
        updated, "<!-- FLAGSHIP_SYSTEMS_START -->", "<!-- FLAGSHIP_SYSTEMS_END -->", render_flagship_table(tel)
    )
    readme_path.write_text(updated, encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="Build profile SVGs and update README.md telemetry blocks.")
    parser.add_argument("--full-readme", action="store_true", help="Regenerate the entire README.md template.")
    args = parser.parse_args()

    root = Path(__file__).resolve().parent.parent
    assets_src = root / "assets_src"
    assets_out = root / "assets"
    assets_out.mkdir(parents=True, exist_ok=True)

    temp_dir = Path(os.environ.get("TEMP", "/tmp"))
    stats_cache = temp_dir / "aditya_gh_stats.json"
    commits_cache = temp_dir / "flagship_commits.json"
    if os.getenv("GITHUB_TOKEN") and os.getenv("FORCE_LIVE_GH") == "1":
        stats_cache = None
        commits_cache = None

    tel = fetch_telemetry(stats_cache=stats_cache, commits_cache=commits_cache)

    b64_banner = _b64_png(assets_src / "banner_cyan.png")

    outputs = {
        "banner.svg": render_banner(DARK, tel, b64_banner),
        "banner-light.svg": render_banner(LIGHT, tel, b64_banner),
        "field-unit.svg": render_field_unit(DARK, tel),
        "field-unit-light.svg": render_field_unit(LIGHT, tel),
        "stats.svg": render_stats(DARK, tel),
        "stats-light.svg": render_stats(LIGHT, tel),
        "langs.svg": render_langs(DARK, tel),
        "langs-light.svg": render_langs(LIGHT, tel),
        "skyline.svg": render_skyline(DARK, tel),
        "skyline-light.svg": render_skyline(LIGHT, tel),
        "trophies.svg": render_trophies(DARK, tel),
        "trophies-light.svg": render_trophies(LIGHT, tel),
    }

    for fname, svg_text in outputs.items():
        ET.fromstring(svg_text)
        out_path = assets_out / fname
        out_path.write_text(svg_text, encoding="utf-8")
        print(f"Wrote {fname} ({len(svg_text):,} bytes)")

    update_readme(root / "README.md", tel, full_readme=args.full_readme)
    print("Updated README.md" if not args.full_readme else "Wrote full README.md")


if __name__ == "__main__":
    main()
