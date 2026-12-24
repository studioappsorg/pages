"""Show advanced tools (0.40): off on a new site, on where they're in use, and as each person chooses."""

from conftest import sign_in_as
from fastapi.testclient import TestClient

from studioapps.pages.config import Settings


def shown(client: TestClient, site_id: str) -> bool:
    return bool(client.get(f"/api/v1/sites/{site_id}/tools").json()["advanced"])


def test_off_until_the_site_uses_one(client: TestClient, site_id: str) -> None:
    assert shown(client, site_id) is False
    r = client.post(f"/api/v1/sites/{site_id}/redirects", json={"from": "/old", "to": "/"})
    assert r.is_success, r.text
    assert shown(client, site_id) is True


def test_each_person_chooses_for_themselves(client: TestClient, settings: Settings, site_id: str) -> None:
    assert client.put("/api/v1/me/tools", json={"advanced": True}).json() == {"advanced": True}
    assert shown(client, site_id) is True
    sign_in_as(client, settings, "editor", site_id)
    assert shown(client, site_id) is False
    # Their choice wins over what the site uses.
    assert client.put("/api/v1/me/tools", json={"advanced": False}).is_success
    client.post(f"/api/v1/sites/{site_id}/redirects", json={"from": "/old", "to": "/"})
    assert shown(client, site_id) is False


def test_only_on_your_own_sites(client: TestClient, settings: Settings, site_id: str) -> None:
    sign_in_as(client, settings, None)
    assert client.get(f"/api/v1/sites/{site_id}/tools").status_code == 404
