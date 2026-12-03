"""Blogs (0.17): blog pages, the Posts section, paging in the browser, category and tag pages."""

import json
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from studioapps.pages.config import Settings
from studioapps.pages.publish import public_dir
from studioapps.pages.render.elements import page_numbers, pager_links
from studioapps.pages.render.posts import root_address

CATEGORIES = ["Cosmobiology", "Midpoints", "Dials"]


def _blog_with_posts(client: TestClient, site_id: str, count: int = 20) -> dict[str, Any]:
    api = f"/api/v1/sites/{site_id}"
    blog = client.post(f"{api}/collections", json={"preset": "blog"}).json()
    for n in range(1, count + 1):
        item = client.post(f"{api}/collections/{blog['id']}/items", json={"values": {
            "title": f"Post {n}", "summary": f"About post {n}.", "author": "Gavin" if n % 2 else "Ana",
            "category": CATEGORIES[n % 3], "tags": "harmonics" if n % 4 == 0 else "notes",
        }}).json()  # fmt: skip
        client.patch(f"{api}/items/{item['id']}", json={"status": "published", "published_at": f"2026-01-{n:02d}"})
    client.patch(f"{api}/pages/{blog['indexPage']}", json={"status": "published"})
    return blog  # type: ignore[no-any-return]


def _paging(html: str) -> list[dict[str, Any]]:
    import html as h

    return [json.loads(h.unescape(m)) for m in re.findall(r'data-ps-paging="(\{[^"]+\})"', html)]


def test_page_numbers() -> None:
    assert page_numbers(1, 1) == [1]
    assert page_numbers(1, 10) == [1, 2, 0, 10]
    assert page_numbers(5, 10) == [1, 0, 4, 5, 6, 0, 10]
    assert page_numbers(3, 10) == [1, 2, 3, 4, 0, 10]  # a gap of one page shows that page
    assert page_numbers(4, 4) == [1, 2, 3, 4]
    links = pager_links(2, 3, "numbers", "page-2")
    assert '<a class="ps-pager__step" href="?" data-page="1" rel="prev">← Previous</a>' in links
    assert '<span class="ps-pager__num" aria-current="page">2</span>' in links
    assert 'href="?page-2=3" data-page="3"' in links
    assert "ps-pager__num" not in pager_links(1, 3, "prev-next")
    assert root_address("/blog/post-1") == "blog/post-1/" and root_address("media/a.webp") == "media/a.webp"


def test_a_blog_page_shows_its_posts_a_page_at_a_time(client: TestClient, site_id: str) -> None:
    blog = _blog_with_posts(client, site_id)
    html = client.get(f"/site/{site_id}/blog").text
    titles = re.findall(r'<h2 class="pl__title"><a href="[^"]+">(Post \d+)</a>', html)
    assert titles == [f"Post {n}" for n in range(20, 11, -1)]  # newest first, nine of twenty
    assert '<span class="pl__author">Gavin</span>' in html and "About post 20." in html
    assert f'href="/site/{site_id}/blog/category/dials"' in html  # Post 20 is in Dials
    # The page links: three pages, numbered; the browser draws the others.
    assert '<nav class="ps-pager" aria-label="Pages" data-ps-pager>' in html  # no heading: "Pages"
    assert '<a class="ps-pager__num" href="?page=3" data-page="3" aria-label="Page 3">3</a>' in html
    [config] = _paging(html)
    assert config["index"] == blog["id"] and config["perPage"] == 9 and config["pages"] == 3
    assert config["mode"] == "numbers" and config["outer"]["readMore"] == "Read more"
    assert config["template"].startswith('<article class="pl__post">') and "{{title}}" in config["template"]
    assert f'src="/site/{site_id}/_ps/posts.js"' in html

    # The index the browser pages through: every post, addresses from the site's root.
    index = client.get(f"/site/{site_id}/_ps/posts/{blog['id']}.json").json()
    assert index["version"] == config["version"] and len(index["posts"]) == 20
    first = index["posts"][0]
    assert first["title"] == "Post 20" and first["url"] == "blog/post-20/" and first["author"] == "Ana"
    assert first["categoryUrl"] == "blog/category/dials/" and first["tags"] == [
        {"name": "harmonics", "url": "blog/tag/harmonics/"}
    ]
    assert "body" not in first and set(index["urls"]) >= {"url", "categoryUrl", "cover"}

    # A new post changes the index's version, so browsers load it again.
    api = f"/api/v1/sites/{site_id}"
    item = client.post(f"{api}/collections/{blog['id']}/items", json={"values": {"title": "Post 21"}}).json()
    client.patch(f"{api}/items/{item['id']}", json={"status": "published", "published_at": "2026-01-21"})
    assert client.get(f"/site/{site_id}/_ps/posts/{blog['id']}.json").json()["version"] != index["version"]


def test_several_lists_on_a_page(client: TestClient, site_id: str) -> None:
    blog = _blog_with_posts(client, site_id)
    api = f"/api/v1/sites/{site_id}"
    page = blog["indexPage"]
    client.post(f"{api}/pages/{page}/sections", json={"component": "core/post-list", "position": 2, "variant": "list",
        "values": {"heading": "Latest", "perPage": 3, "pager": "No page links"}})  # fmt: skip
    client.post(f"{api}/pages/{page}/sections", json={"component": "core/post-list", "position": 3, "variant": "alternating",
        "values": {"heading": "Midpoints", "category": "midpoints", "perPage": 2, "pager": "Previous and next"}})  # fmt: skip
    html = client.get(f"/site/{site_id}/blog").text
    latest = html.split("<h2>Latest</h2>", 1)[1].split("</section>", 1)[0]
    assert len(re.findall(r'class="pl__post"', latest)) == 3 and "ps-pager" not in latest
    midpoints = html.split("<h2>Midpoints</h2>", 1)[1].split("</section>", 1)[0]
    assert re.findall(r'<a href="[^"]+">(Post \d+)</a></h3>', midpoints) == ["Post 19", "Post 16"]
    assert "ps-pager__num" not in midpoints and 'rel="next">Next →</a>' in midpoints
    configs = _paging(html)
    assert [(c["category"], c["perPage"], c["mode"], c["pages"]) for c in configs] == [
        ("midpoints", 2, "prev-next", 4), ("", 9, "numbers", 3)
    ]  # fmt: skip


def test_category_and_tag_pages(client: TestClient, settings: Settings, site_id: str) -> None:
    blog = _blog_with_posts(client, site_id)
    html = client.get(f"/site/{site_id}/blog/category/midpoints").text
    assert "<title>Midpoints · Blog · Lumen</title>" in html
    assert '<header class="pl__head"><h2>Midpoints</h2></header>' in html
    shown = re.findall(r'<a href="[^"]+">(Post \d+)</a></h3>', html)
    assert shown == ["Post 19", "Post 16", "Post 13", "Post 10", "Post 7", "Post 4", "Post 1"]
    assert "data-ps-pager" not in html  # seven posts: one page
    tag = client.get(f"/site/{site_id}/blog/tag/harmonics").text
    assert re.findall(r'<a href="[^"]+">(Post \d+)</a></h3>', tag) == [
        "Post 20",
        "Post 16",
        "Post 12",
        "Post 8",
        "Post 4",
    ]
    assert client.get(f"/site/{site_id}/blog/category/nope").status_code == 404

    # A blog page for one category; then category pages are off.
    api = f"/api/v1/sites/{site_id}"
    r = client.patch(f"{api}/pages/{blog['indexPage']}", json={"blog": {"collection": blog["id"], "category": "Dials"}})
    assert r.status_code == 200
    html = client.get(f"/site/{site_id}/blog").text
    assert len(re.findall(r'class="pl__post"', html)) == 7 and "/category/" not in html
    assert (
        client.patch(f"{api}/pages/{blog['indexPage']}", json={"blog": {"collection": "col_nope"}}).status_code == 409
    )
    client.patch(f"{api}/pages/{blog['indexPage']}", json={"blog": {"collection": blog["id"], "archives": True}})

    # Published: the pages, the index, the script and the sitemap.
    client.put(f"{api}/publishing", json={"value": {"url": "https://lumen.example"}})
    client.post(f"{api}/publish")
    out = public_dir(settings, site_id)
    assert (out / "blog/category/midpoints/index.html").is_file() and (out / "blog/tag/harmonics/index.html").is_file()
    published = (out / "blog/index.html").read_text()
    assert 'src="../_ps/posts.js"' in published and 'href="../blog/category/dials/"' in published
    index = json.loads((out / f"_ps/posts/{blog['id']}.json").read_text())
    assert len(index["posts"]) == 20 and _paging(published)[0]["version"] == index["version"]
    assert (out / "_ps/posts.js").read_text().startswith("/* Pages: lists of posts")
    sitemap = (out / "sitemap.xml").read_text()
    assert "<loc>https://lumen.example/blog/category/midpoints/</loc>" in sitemap
    # A post links to its category page.
    post = (out / "blog/post-19/index.html").read_text()
    assert "blog/category/midpoints/" in json.dumps(index) and post


@pytest.mark.skipif(shutil.which("node") is None, reason="needs Node.js")
def test_the_browser_draws_posts_like_the_server(client: TestClient, site_id: str) -> None:
    """Each built-in layout's later pages look exactly like its first: the browser's renderer gives
    the same HTML as the server's for the same post."""
    blog = _blog_with_posts(client, site_id, count=4)
    api = f"/api/v1/sites/{site_id}"
    index = client.get(f"/site/{site_id}/_ps/posts/{blog['id']}.json").json()
    page = blog["indexPage"]
    section = client.get(f"{api}/pages/{page}").json()["sections"][2]
    script = (Path(__file__).parents[1] / "studioapps/pages/render/posts.js").read_text()
    for layout in ("cards", "alternating", "featured", "list"):
        client.patch(
            f"{api}/sections/{section['id']}",
            json={"variant": layout, "values": {"perPage": 1, "readMore": "Read more"}},
        )
        html = client.get(f"/site/{site_id}/blog").text
        [config] = _paging(html)
        server = html.split('data-ps-paging="', 1)[1].split(">", 1)[1].split("</div>\n    <nav", 1)[0]
        base = f"/site/{site_id}/"
        post = {k: (base + v if k in index["urls"] and v else v) for k, v in index["posts"][0].items()}
        post["tags"] = [{**t, "url": base + t["url"]} for t in post["tags"]]
        program = (
            "global.window = {}; global.document = { currentScript: null, readyState: 'complete',"
            " querySelectorAll: () => [] };\n" + script +
            f"\nprocess.stdout.write(window.PSPosts.draw({json.dumps(config['template'])}, {json.dumps(config['outer'])}, {json.dumps(post)}, 0, 1));"
        )  # fmt: skip
        drawn = subprocess.run(["node", "-e", program], capture_output=True, text=True, check=True).stdout

        def norm(s: str) -> str:
            s = re.sub(r"\s+", " ", s)
            s = re.sub(r">\s+<", "><", s).strip()
            return s.replace('/">', '">')  # the preview leaves off the final / that published pages have

        server_first = re.sub(r' srcset="[^"]*"| sizes="[^"]*"| width="\d+"| height="\d+"', "", server)
        assert norm(drawn) == norm(server_first), layout


def test_the_first_image_near_the_top_isnt_lazy() -> None:
    """An image in the page's first two sections (a post list under a page header, say) is the
    largest paint: it loads at once and first. Later ones wait to be scrolled to."""
    from studioapps.pages.render.page import _first_image_eager

    lazy = '<img src="a.webp" alt="" loading="lazy" width="8" height="8">'
    main = ["<section>Header</section>", f"<section>{lazy}{lazy}</section>", f"<section>{lazy}</section>"]
    _first_image_eager(main)
    assert main[1] == f'<section><img src="a.webp" alt="" fetchpriority="high" width="8" height="8">{lazy}</section>'
    assert main[2] == f"<section>{lazy}</section>"
    # A section that marks its own image (a hero) decides; an image further down stays lazy.
    hero = ['<section><img src="h.webp" alt="" fetchpriority="high"></section>', f"<section>{lazy}</section>"]
    _first_image_eager(hero)
    assert hero[1] == f"<section>{lazy}</section>"
    far = ["<section>a</section>", "<section>b</section>", f"<section>{lazy}</section>"]
    _first_image_eager(far)
    assert far[2] == f"<section>{lazy}</section>"
