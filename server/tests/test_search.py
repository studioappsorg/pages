"""Site search (0.20): the index written at publish, the Search section and its script."""

import json
from typing import Any

from fastapi.testclient import TestClient
from test_blog import _blog_with_posts

from studioapps.pages.config import Settings
from studioapps.pages.publish import public_dir
from studioapps.pages.render.search import entry


def test_a_pages_words_come_from_its_main_content() -> None:
    page = """<!doctype html><html><head><title>About · Lumen</title>
    <meta name="description" content="Who we are."><script>var secret = 1;</script></head>
    <body><header><nav><a href="/">Home menu</a></nav></header>
    <main id="main"><section><h2>Our story</h2><p>We draw <strong>dials</strong>&nbsp;by hand.</p>
    <form><button>Send</button><textarea>typed</textarea></form>
    <span aria-hidden="true">decoration</span><img src="x.png" alt="">After</section></main>
    <footer>Footer words</footer></body></html>"""
    found = entry("/about", page)
    assert found == {"u": "about/", "t": "About", "d": "Who we are.", "x": "Our story We draw dials by hand. After"}
    home = entry("/", "<title>Lumen</title><main><h1>Welcome</h1><p>" + "word " * 100 + "</p></main>")
    assert home is not None and home["u"] == "" and home["t"] == "Lumen"
    assert home["d"].endswith("…") and len(home["d"]) <= 201  # no description: the first words
    assert entry("/empty", "<main></main>") is None


def _search_page(client: TestClient, site_id: str, **values: Any) -> str:
    api = f"/api/v1/sites/{site_id}"
    page = client.post(f"{api}/pages", json={"title": "Search", "slug": "/search"}).json()
    client.post(f"{api}/pages/{page['id']}/sections", json={"component": "core/search", "values": values})
    client.patch(f"{api}/pages/{page['id']}", json={"status": "published"})
    return str(page["id"])


def test_publishing_writes_the_index_for_search_sections(client: TestClient, settings: Settings, site_id: str) -> None:
    api = f"/api/v1/sites/{site_id}"
    out = public_dir(settings, site_id)
    client.post(f"{api}/publish")
    assert not (out / "_ps/search.json").exists()  # no Search section, no index

    _blog_with_posts(client, site_id, count=3)
    _search_page(client, site_id, results=5)
    client.patch(f"{api}/pages/about", json={"seo": {"noindex": True}})
    client.put(f"{api}/publishing", json={"value": {"url": "https://lumen.example"}})
    assert client.post(f"{api}/publish").status_code == 200

    index = json.loads((out / "_ps/search.json").read_text())
    urls = [p["u"] for p in index["pages"]]
    assert "" in urls and "search/" in urls and "blog/post-2/" in urls
    assert "about/" not in urls  # hidden from search engines, hidden from search
    post = next(p for p in index["pages"] if p["u"] == "blog/post-2/")
    assert post["t"] == "Post 2" and "About post 2." in post["x"]

    html = (out / "search/index.html").read_text()
    assert 'src="../_ps/search.js"' in html and (out / "_ps/search.js").read_text().startswith("/* Pages: site search")
    assert 'data-ps-search data-limit="5"' in html
    # Without JavaScript the form asks DuckDuckGo, about this site only.
    assert 'action="https://duckduckgo.com/"' in html and 'name="sites" value="lumen.example"' in html
    assert 'role="search"' in html and '<label class="sr__label" for="q-' in html

    # The page without the section doesn't load the script.
    assert "search.js" not in (out / "index.html").read_text()


def test_the_preview_searches_drafts_too(client: TestClient, site_id: str) -> None:
    page_id = _search_page(client, site_id)
    api = f"/api/v1/sites/{site_id}"
    client.patch(f"{api}/pages/{page_id}", json={"status": "draft"})
    html = client.get(f"/site/{site_id}/search").text
    assert f'src="/site/{site_id}/_ps/search.js"' in html
    assert 'action=""' in html and 'name="sites"' not in html  # no address set: the form stays on the page
    r = client.get(f"/site/{site_id}/_ps/search.json")
    assert r.status_code == 200 and r.headers["cache-control"] == "no-cache"
    assert "search/" in [p["u"] for p in r.json()["pages"]]
    assert client.get(f"/site/{site_id}/_ps/search.js").text.startswith("/* Pages: site search")
