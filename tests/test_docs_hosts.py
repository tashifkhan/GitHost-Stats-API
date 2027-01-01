"""The docs offer only the hosts that this deployment accepts."""

import pytest
from docs_playground import needs_node, play

from core.config import settings
from routes import docs
from routes.docs_shared import render_landing, render_llms, render_playground


@pytest.fixture
def configure(monkeypatch):
    def apply(instances, allow_custom):
        monkeypatch.setattr(settings, "instances_raw", instances)
        monkeypatch.setattr(settings, "allow_custom_base", allow_custom)
        site = docs.build_site()
        return site, render_landing(site), render_playground(site), render_llms(site)

    return apply


def test_custom_hosts_enabled(configure):
    site, landing, playground, llms = configure("codeberg=https://codeberg.org", True)
    assert "data-custom-host" in playground.split("<script>")[0] and 'id="pg-baseurl"' in playground
    assert "?base_url=https://git.example.com" in landing
    assert "?base_url=https://git.example.com" in llms
    assert site.sample_path("/{username}") == "/earl-warren?host=codeberg"


def test_custom_hosts_disabled(configure):
    site, landing, playground, llms = configure("codeberg=https://codeberg.org", False)
    assert "custom" not in playground.split("<script>")[0] and 'id="pg-baseurl"' not in playground
    for page in (landing, llms):
        assert "https://git.example.com" not in page
        assert "returns 403" in page
        assert "your own" not in page
    assert 70 <= len(site.description) <= 160


def test_samples_use_a_registered_host(configure):
    site, landing, playground, llms = configure("work=https://git.work.example", False)
    assert site.sample_path("/{username}") == "/your-username?host=work"
    for page in (landing, playground, llms):
        assert "host=git.taf.sh" not in page and "host=taf" not in page
    assert "/f/work/{username}/stats/svg" in llms
    assert '<option value="work">' in playground


def test_empty_registry(configure):
    assert configure("", True)[0].sample_query == "base_url=https://codeberg.org"
    site, landing, _, llms = configure("", False)
    assert site.sample_query == ""
    assert "Keys: none." in llms and "/f/" not in landing


def test_llms_explains_how_to_choose_a_host(configure):
    llms = configure("taf=https://git.taf.sh", True)[3]
    assert "A path with only a username returns 400." in llms
    assert "`?host=taf`" in llms and "- `taf`: https://git.taf.sh" in llms


@needs_node
def test_a_host_named_custom_is_not_the_address_option(configure):
    playground = configure("custom=https://git.custom.example", True)[2]
    registered = play(playground, "one_request", host={"key": "custom"})
    assert registered == {"sent": ["/bob?host=custom"], "addressHidden": True}
    other = play(playground, "one_request", host={"custom": True})
    assert other == {"sent": ["/bob?base_url=https%3A%2F%2Fgit.example.org"], "addressHidden": False}
