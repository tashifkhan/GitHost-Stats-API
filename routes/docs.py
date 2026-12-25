"""Docs page settings for the GitHost service.

Only values that differ per service belong here. Rendering and routes live in
``routes/docs_shared.py``, which is byte-identical in every stats API repository.
"""

from html import escape

from core.config import settings
from routes.docs_shared import (
    Endpoint,
    Limits,
    Param,
    Section,
    Site,
    build_docs_router,
    heatmap_params,
    origin_from_env,
    svg_params,
)
from services.registry import parse_instances
from services.stats_svg import SVG_CACHE_SECONDS

DEEP = Param("deep", "boolean", "Pass `true` to rebuild the full history from commits.")

_BRANCH = (
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round"'
    ' aria-hidden="true"><circle cx="6" cy="6" r="2.6"/><circle cx="6" cy="18" r="2.6"/>'
    '<circle cx="18" cy="7" r="2.6"/><path d="M6 8.6v6.8"/><path d="M17.9 9.6C17.4 13.5 13 14.6 8.6 15"/></svg>'
)
_FAVICON = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">'
    '<rect width="24" height="24" rx="5" fill="#fb923c"/>'
    '<g fill="none" stroke="#050506" stroke-width="2.2" stroke-linecap="round">'
    '<circle cx="7.2" cy="7.2" r="2.1"/><circle cx="7.2" cy="17" r="2.1"/>'
    '<circle cx="17" cy="8.2" r="2.1"/><path d="M7.2 9.3v5.6"/>'
    '<path d="M16.9 10.3c-.5 3.3-4.2 4.3-7.9 4.7"/></g></svg>'
)


def _hosts_html() -> str:
    rows = "".join(
        f'<tr><td><code>{escape(t.key)}</code></td><td><a class="link" href="{escape(t.base_url)}">{escape(t.base_url)}</a></td>'
        f"<td>{'token configured' if t.token else 'anonymous'}</td></tr>"
        for t in parse_instances().values()
    )
    custom = (
        "<p>For any other server, pass its address as <code class=\"ic\">base_url</code>, for example "
        '<code class="ic">?base_url=https://git.example.com</code>. The service accepts HTTPS only, refuses private '
        "addresses and checks every redirect again.</p>"
        if settings.allow_custom_base
        else "<p>This deployment accepts only the hosts in the table.</p>"
    )
    return (
        "<p>Every request must name a host. Use a key or hostname from this table as <code class=\"ic\">host</code>. "
        "A request without a host returns an error.</p>"
        '<table class="ptable"><thead><tr><th scope="col">Key</th><th scope="col">Address</th>'
        f'<th scope="col">Access</th></tr></thead><tbody>{rows}</tbody></table>'
        f"{custom}"
        "<p>In a README, put a host key in the path instead, as in <code class=\"ic\">/f/codeberg/{username}/stats/svg</code>. "
        "Add <code class=\"ic\">emails</code> with a comma-separated list to count commits made with other addresses.</p>"
    )


_DEEP_HTML = (
    "<p>The heatmap a Forgejo or Gitea server returns covers about 371 days. Pass "
    '<code class="ic">deep=true</code> to rebuild the full history from the commits in each repository.</p>'
    "<p>A long history can take several requests. The service saves its position and continues on the next call, and it skips "
    'repositories that have not changed. In the response, <code class="ic">source</code> is <code class="ic">native</code> or '
    '<code class="ic">synthesized</code>, and <code class="ic">complete</code> says whether the scan has finished.</p>'
)


def _playground_fields() -> str:
    options = "".join(
        f'<option value="{escape(t.key)}">{escape(t.key)}: {escape(t.base_url.removeprefix("https://"))}</option>'
        for t in parse_instances().values()
    )
    return (
        '<div class="pg-targets">'
        '<div class="pg-target"><label for="pg-host">Host</label><select id="pg-host">'
        f'<option value="" disabled selected>Select a host</option>{options}<option value="custom">Other address</option></select></div>'
        '<div class="pg-target" id="pg-bu-wrap" hidden><label for="pg-baseurl">Address</label>'
        '<input id="pg-baseurl" type="text" placeholder="https://git.example.com"/></div>'
        '<div class="pg-target"><label for="pg-emails">Extra commit emails</label>'
        '<input id="pg-emails" type="text" placeholder="you@example.com"/></div></div>'
    )


# Real responses from 26 December 2026, with long lists cut short.
EXAMPLES = {
    "/{username}": {
        "status": "success",
        "message": "retrieved",
        "platform": "forgejo",
        "username": "taf",
        "cached": False,
        "data": {
            "totalSolved": 0,
            "totalActiveDays": 88,
            "totalRepos": 0,
            "totalStars": 0,
            "totalForks": 0,
            "followers": 0,
        },
        "instance": "taf",
        "software": {"name": "Forgejo", "version": "17.0.2+gitea-1.22.0"},
    },
    "/{username}/profile": {
        "status": "success",
        "message": "retrieved",
        "platform": "forgejo",
        "username": "taf",
        "cached": False,
        "data": {
            "displayName": "Tashif Ahmad Khan",
            "username": "taf",
            "avatar": "https://git.taf.sh/avatars/2583f80accd5e48c93b601e6f88b75fd305e63f9eb6cbda1e9c076ad0c03206a",
            "country": "Delhi",
            "countryFlag": None,
            "institution": None,
            "company": None,
            "bio": None,
            "websites": ["https://taf.sh"],
            "social": {"github": None, "twitter": None, "linkedin": None},
            "verified": False,
        },
        "instance": "taf",
        "software": {"name": "Forgejo", "version": "17.0.2+gitea-1.22.0"},
    },
    "/{username}/stats": {
        "status": "success",
        "message": "retrieved",
        "platform": "forgejo",
        "username": "earl-warren",
        "cached": False,
        "data": {
            "totalSolved": 0,
            "totalQuestions": None,
            "acceptanceRate": None,
            "byDifficulty": {"easy": 0, "medium": 0, "hard": 0},
            "topicAnalysis": [
                {"topic": "Go", "count": 16097806},
                {"topic": "go-html-template", "count": 2108280},
                {"topic": "Roff", "count": 846907},
            ],
        },
        "instance": "codeberg",
        "software": {"name": "Forgejo", "version": "17.0.0-179-813be22+gitea-1.22.0"},
    },
    "/{username}/heatmap": {
        "status": "success",
        "message": "retrieved",
        "platform": "forgejo",
        "username": "taf",
        "cached": False,
        "data": {
            "totalSubmissions": 2121,
            "totalActiveDays": 88,
            "currentStreak": 5,
            "longestStreak": 26,
            "maxDailySubmissions": 339,
            "firstActiveDate": "2026-08-21",
            "lastActiveDate": "2026-12-24",
            "dailyContributions": [{"date": "2026-08-21", "count": 6, "level": 3}],
            "yearlyContributions": [{"year": 2026, "totalSubmissions": 2121, "activeDays": 88}],
            "availableYears": [2026],
            "view": "all",
            "year": None,
            "startDate": "2026-08-21",
            "endDate": "2026-12-25",
            "source": "native",
            "complete": True,
        },
        "instance": "taf",
        "software": {"name": "Forgejo", "version": "17.0.2+gitea-1.22.0"},
    },
    "/{username}/badges": {
        "status": "success",
        "message": "retrieved",
        "platform": "forgejo",
        "username": "taf",
        "cached": False,
        "data": {
            "count": 2,
            "active": {"id": "week-streak", "name": "Week Streak", "icon": None, "level": "26 day best streak"},
            "list": [
                {"id": "week-streak", "name": "Week Streak", "icon": None, "level": "26 day best streak"},
                {"id": "showing-up", "name": "Showing Up", "icon": None, "level": "88 active days"},
            ],
        },
        "instance": "taf",
        "software": {"name": "Forgejo", "version": "17.0.2+gitea-1.22.0"},
    },
    "/{username}/repos": {
        "status": "success",
        "message": "retrieved",
        "platform": "forgejo",
        "username": "earl-warren",
        "cached": False,
        "data": {
            "count": 25,
            "totalStars": 2,
            "totalForks": 1,
            "repos": [
                {
                    "id": 77983,
                    "name": "website",
                    "fullName": "earl-warren/website",
                    "description": None,
                    "htmlUrl": "https://codeberg.org/earl-warren/website",
                    "stars": 0,
                    "forks": 0,
                    "watchers": 1,
                    "openIssues": 0,
                    "language": "Astro",
                    "isFork": True,
                    "isMirror": False,
                    "isPrivate": False,
                    "createdAt": "2022-11-29T02:15:46+00:00",
                    "updatedAt": "2025-12-17T11:32:29+00:00",
                    "pushedAt": "2025-12-17T11:32:29+00:00",
                    "contributors": [
                        {
                            "login": "oliverpool",
                            "name": "oliverpool",
                            "avatar_url": "https://codeberg.org/avatars/85a61c808f10b51542b6639704b97f26",
                            "html_url": "https://codeberg.org/oliverpool",
                            "contributions": 23,
                        },
                        {
                            "login": "dachary",
                            "name": "dachary",
                            "avatar_url": "https://codeberg.org/avatars/24b333a5fb0069e51e43b853f4a6309d76b65768d20279a97b160eb4d2454585",
                            "html_url": "https://codeberg.org/dachary",
                            "contributions": 12,
                        },
                    ],
                    "contributors_complete": True,
                },
            ],
        },
        "instance": "codeberg",
        "software": {"name": "Forgejo", "version": "17.0.0-179-813be22+gitea-1.22.0"},
    },
    "/{username}/orgs": {
        "status": "success",
        "message": "retrieved",
        "platform": "forgejo",
        "username": "taf",
        "cached": False,
        "data": {"count": 0, "orgs": [], "restricted": True},
        "instance": "taf",
        "software": {"name": "Forgejo", "version": "17.0.2+gitea-1.22.0"},
    },
}

SITE = Site(
    key="githost",
    name="GitHost",
    accent="#fb923c",
    origin=origin_from_env(),
    repo="tashifkhan/GitHost-Stats-API",
    param="username",
    handle="username",
    sample="taf",
    sample_query="host=git.taf.sh",
    title="GitHost Stats API: Forgejo, Gitea and Codeberg stats",
    description=(
        "REST API for user stats on Forgejo, Gitea, Codeberg or any Gitea-compatible host. Get "
        "commits, languages, repos and heatmaps as JSON, or an SVG README card."
    ),
    lede=(
        "Look up a user on Codeberg, gitea.com or your own Forgejo or Gitea server. You get commits, "
        "languages, repositories, contributors, organizations and a contribution heatmap."
    ),
    about=(
        "The service calls the public Gitea-compatible API of the host you name. A server that runs "
        "Forgejo or Gitea and answers over HTTPS works without any setup."
    ),
    quickstart="/{username}/profile",
    platform_owner="Forgejo, Gitea or Codeberg",
    card_shows="total commits, stars, current and longest streak, and top languages",
    exclude_what="languages",
    examples_date="26 December 2026",
    limits=Limits(
        ip_requests=settings.rate_limit_ip_requests,
        handle_requests=settings.rate_limit_handle_requests,
        window_seconds=settings.rate_limit_window_seconds,
        unknown_ttl=settings.invalid_user_cache_ttl_seconds,
        unknown_ip_requests=settings.invalid_rate_limit_ip_requests,
        unknown_handle_requests=settings.invalid_rate_limit_handle_requests,
        unknown_window_seconds=settings.invalid_rate_limit_window_seconds,
        backoff_base=settings.rate_limit_backoff_base_seconds,
        backoff_max=settings.rate_limit_backoff_max_seconds,
        store_ttl=settings.cache_ttl_seconds,
        svg_store_ttl=SVG_CACHE_SECONDS,
    ),
    envelope_note=(
        "`instance` is the host key or hostname, and `software` names the server and its version. "
        "`platform` is `forgejo` or `gitea`."
    ),
    sections=(
        Section("hosts", "Choose a host", "Choose a Forgejo, Gitea or Codeberg host", _hosts_html(), after="quickstart"),
        Section("full-history", "Full history", "Get more than a year of history", _DEEP_HTML, after="endpoints"),
    ),
    playground_fields=_playground_fields(),
    analytics=False,
    logo_html=_BRANCH,
    favicon_svg=_FAVICON,
    endpoints=(
        Endpoint(
            "/{username}",
            "Summary",
            (
                "Commits, as `totalSolved`, active days, repositories, stars, forks and followers in "
                "one response."
            ),
            query=(DEEP,),
            example=EXAMPLES["/{username}"],
        ),
        Endpoint(
            "/{username}/profile",
            "Profile",
            "Display name, avatar, location, bio and websites.",
            example=EXAMPLES["/{username}/profile"],
        ),
        Endpoint(
            "/{username}/stats",
            "Commits and languages",
            "Total commits and bytes per language across the user's repositories.",
            query=(Param("exclude", "string", "Comma-separated languages to leave out."), DEEP),
            example=EXAMPLES["/{username}/stats"],
        ),
        Endpoint(
            "/{username}/stats/svg",
            "SVG stats card",
            "Commits, stars, streaks and top languages drawn as an image for a README.",
            query=(*svg_params("languages"), DEEP),
        ),
        Endpoint(
            "/{username}/heatmap",
            "Contribution heatmap",
            (
                "Contributions per day with a level from 0 to 4, streaks, active days and yearly "
                "totals."
            ),
            query=(*heatmap_params(), DEEP),
            example=EXAMPLES["/{username}/heatmap"],
        ),
        Endpoint(
            "/{username}/badges",
            "Achievements",
            "Achievements this service works out from streaks, stars and repositories.",
            query=(DEEP,),
            example=EXAMPLES["/{username}/badges"],
        ),
        Endpoint(
            "/{username}/repos",
            "Repositories",
            (
                "Repositories with stars, forks, language and the top ten contributors, including "
                "co-authors."
            ),
            example=EXAMPLES["/{username}/repos"],
        ),
        Endpoint(
            "/{username}/orgs",
            "Organizations",
            (
                "Organizations the user belongs to. `restricted` is true when the host hides them "
                "without a token."
            ),
            example=EXAMPLES["/{username}/orgs"],
        ),
    ),
)

router = build_docs_router(SITE)
