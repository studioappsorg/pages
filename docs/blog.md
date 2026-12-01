# Blogs (0.17)

A blog is a collection of posts (0.6). 0.17 adds the pages and sections that show posts the way blogs need.

## The blog page type

**Page settings → Blog** turns a page into a blog page:

- **Posts from:** a collection (usually *Blog*).
- **Only this category**, **only this tag** (optional): for a page that shows one subject.
- **Category and tag pages:** when it's on, publishing also makes a page for every category and tag
  (`/blog/category/cosmobiology/`, `/blog/tag/midpoints/`). Each is the same page showing only those
  posts. The category and tags shown on a post link to them.

Post sections on a blog page show its posts unless they choose a collection or filter of their own.

## The Posts section

A repeating section, designed like every other section:

| Field | Purpose |
|---|---|
| Heading, intro | Above the posts ("Latest"). On a category or tag page the heading becomes its name. |
| Posts from | A collection; empty means the blog page's. |
| Only this category, only this tag | Filters of its own. |
| Posts at a time | How many show at once, for example 10. |
| Page links | Numbered, Previous/Next, or none. |
| Read more | The button's label on each post; empty for none. |
| Button to more posts | An optional link below the posts ("All posts"). |

Each post shows its image, title, date, author, preview text and the Read more button. Blog collections
get an **Author** field.

Layouts:

- **Cards:** 2, 3 or 4 across.
- **Alternating:** image left, then right, and so on.
- **Featured:** the newest post large, then cards.
- **List:** compact, with a small image.

Layouts made in the section builder can use a post list as well (its fields are offered like a list's).

Several Posts sections can be on one page: "Latest" with 3 posts and no page links, then "Cosmobiology"
filtered to that category, then the main list with 10 at a time and page links.

## Paging in the browser

- **At publish,** each collection's posts are written to one index, `/_ps/posts/<collection>.json`: title,
  date, author, image, preview, address, category, tags and any other short fields, but no bodies. It's
  about 300 bytes a post.
- **Page 1 is ordinary HTML,** so it shows at once, works without JavaScript and is read by search
  engines.
- **The page links are handled in the browser.** The index is loaded once per visit, kept in memory and
  in sessionStorage (with the publish version, so new posts appear after the next publish), then filtered
  and cut into pages for each section.
- **Same design on every page:** the section's repeated part is sent with it as a template, and a small
  renderer fills it in, so page 2 looks exactly like page 1 in any layout, including builder layouts.
- **Each section pages on its own.** The address keeps the page (`?page=2`, or `?page-2=3` for a second
  section), so the back button and shared links work.
- **Accessible:** "Page 2 of 4" is announced, and focus moves to the first post.
- **Without JavaScript,** visitors see the first page. Every post is still reachable through its own page,
  the sitemap, RSS and the category pages.

## As built

- **New blogs** (Collections → Blog) get a blog page with a Posts section, nine at a time, numbered page
  links, and category and tag pages on. Existing blogs keep their Collection list section: add a Posts
  section and set Page settings → Blog to switch.
- **Page parameters are named after each list's heading** (`?all-posts=2`, `?midpoints=3`) rather than
  numbered, so links keep working when sections move.
- **On a category or tag page,** every list that doesn't choose its own posts shows only that
  category's. The first of them takes its name as its heading.
- **The page links are an element,** `{{> pager pager}}`, named for screen readers after their list
  ("Pages of All posts"). After a page change, focus goes to the first post's title, and "Page 2 of 4"
  is announced.
- **The browser's renderer covers** values, `if`, `unless`, `each` and `else`. Elements inside a post's
  template (an icon, say) aren't redrawn on later pages. A test renders every built-in layout both
  ways and checks they match.
- **In the section builder,** a Posts list offers each post's fields (title, preview text, image, date,
  author, category, links), with paging wired up, and *Page links* as an element.
- **The index** is `_ps/posts/<collection>.json`. Its `version` is a hash of the posts, so sessionStorage
  and caches refresh after each publish that changes them.

## Later

- Skipping posts that a section higher on the page already shows.
- Comments.
- Related posts on a post's own page.
