#!/usr/bin/env python3
"""Checks for the website. Standard library only; needs no keys.

  check_site.py files               checks site/ before anything is published
  check_site.py live <base url>     compares the live website with site/
  check_site.py production <sha>    reads `wrangler pages deployment list --json` on stdin
"""
import html.parser
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

SITE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "site")
OWN_HOSTS = {"departd.app", "www.departd.app"}
REQUIRED = ["index.html", "privacy.html", "terms.html", "support.html", "robots.txt", "sitemap.xml", "_headers"]
ALLOWED_TYPES = {".html", ".css", ".js", ".txt", ".xml", ".png", ".jpg", ".jpeg", ".webp", ".svg", ".ico", ".woff2"}
ALLOWED_NAMES = {"_headers", "_redirects"}
TEXT_TYPES = {".html", ".css", ".js", ".txt", ".xml", ".svg"}
MAX_FILE = 2 * 1024 * 1024
MAX_TOTAL = 20 * 1024 * 1024
PLACEHOLDER = re.compile(r"\[[A-Z][A-Z0-9 ,'/_-]{2,}\]|\b(?:TODO|TBD|FIXME)\b|(?i:lorem ipsum)")
KEY_LIKE = re.compile(
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----|\bsk-[A-Za-z0-9_-]{20,}|\bsk_(?:live|test)_[A-Za-z0-9]{16,}"
    r"|\bgh[pousr]_[A-Za-z0-9]{30,}|\bgithub_pat_[A-Za-z0-9_]{30,}|\bAKIA[0-9A-Z]{16}\b|\bAIza[0-9A-Za-z_-]{35}"
    r"|\bcf(?:ut|at|k)_[A-Za-z0-9]{30,}|\bxox[abprs]-[A-Za-z0-9-]{10,}|\beyJ[A-Za-z0-9_-]{20,}\.eyJ[A-Za-z0-9_-]{20,}"
    r"|(?i:\b(?:api[_-]?key|secret|token|password)\b\s*[:=]\s*['\"][A-Za-z0-9_+/=-]{16,}['\"])"
)

fails = []


def check(ok, message):
    if not ok:
        fails.append(message)
        print("FAIL " + message)
    return ok


def site_files():
    found = []
    for root, dirs, files in os.walk(SITE):
        for name in dirs + files:
            path = os.path.join(root, name)
            check(not os.path.islink(path), "link instead of a real file: " + os.path.relpath(path, SITE))
        for name in files:
            found.append(os.path.relpath(os.path.join(root, name), SITE).replace(os.sep, "/"))
    return sorted(found)


def read(rel):
    with open(os.path.join(SITE, rel), "rb") as handle:
        return handle.read()


# ---------------------------------------------------------------- files

class Links(html.parser.HTMLParser):
    def __init__(self):
        super().__init__()
        self.links, self.ids = [], set()

    def handle_starttag(self, tag, attrs):
        for name, value in attrs:
            if value is None:
                continue
            if name == "id":
                self.ids.add(value)
            elif name in ("href", "src", "poster"):
                self.links.append(value)
            elif name == "srcset":
                self.links.extend(part.split()[0] for part in value.split(",") if part.strip())
            elif name == "content" and value.startswith("http"):
                self.links.append(value)


def local_target(link, source):
    """(file in site/, fragment) for a link to this website, or None for a link elsewhere."""
    url = urllib.parse.urlsplit(link)
    if url.scheme in ("mailto", "tel", "data"):
        return None
    if url.netloc and url.netloc not in OWN_HOSTS:
        return None
    path = urllib.parse.unquote(url.path)
    if not path:
        path = "/" + source if not url.netloc else "/"
    elif not path.startswith("/"):
        path = urllib.parse.urljoin("/" + source, path)
    rel = path.lstrip("/")
    if rel == "" or rel.endswith("/"):
        rel += "index.html"
    elif not os.path.splitext(rel)[1]:
        rel += ".html"
    return rel, url.fragment


def check_files():
    files = site_files()
    for name in REQUIRED:
        check(name in files, "missing file: " + name)
    total = 0
    for rel in files:
        name = os.path.basename(rel)
        ext = os.path.splitext(name)[1].lower()
        ok_type = name in ALLOWED_NAMES or (ext in ALLOWED_TYPES and not name.startswith((".", "_")))
        check(ok_type and not rel.startswith("functions/"), "file that does not belong on the website: " + rel)
        data = read(rel)
        total += len(data)
        check(len(data) <= MAX_FILE, "file over 2 MB: " + rel)
        if ext in TEXT_TYPES or name in ALLOWED_NAMES:
            text = data.decode("utf-8", "replace")
            for match in PLACEHOLDER.finditer(text):
                check(False, "unfinished text in %s: %s" % (rel, match.group()))
            if KEY_LIKE.search(text):
                check(False, "something that looks like a key or password in " + rel)  # never printed
    check(total <= MAX_TOTAL, "the website is over 20 MB")

    pages = {}
    for rel in files:
        if rel.endswith(".html"):
            pages[rel] = Links()
            pages[rel].feed(read(rel).decode("utf-8"))
    links = [(rel, link) for rel, page in pages.items() for link in page.links]
    for rel in files:
        if rel.endswith(".css"):
            links += [(rel, m) for m in re.findall(r"url\(\s*['\"]?([^'\")]+)", read(rel).decode("utf-8"))]
    if "sitemap.xml" in files:
        links += [("sitemap.xml", m) for m in re.findall(r"<loc>([^<]+)</loc>", read("sitemap.xml").decode("utf-8"))]
    for source, link in links:
        target = local_target(link.strip(), source)
        if target is None:
            continue
        rel, fragment = target
        if check(rel in files, "broken link in %s: %s" % (source, link)) and fragment and rel in pages:
            check(fragment in pages[rel].ids, "link to a missing section in %s: %s" % (source, link))
    print("%d files, %d links looked at" % (len(files), len(links)))


# ---------------------------------------------------------------- live

def _decode_email(hex_text):
    raw = bytes.fromhex(hex_text)
    return bytes(b ^ raw[0] for b in raw[1:]).decode("utf-8", "replace")


def undo_cloudflare(body):
    """Reverse what Cloudflare may add to a page on the way out: e-mail hiding and the analytics script."""
    text = body.decode("utf-8", "replace")
    text = re.sub(r"<(a|span)\b[^>]*\bdata-cfemail=\"([0-9a-f]+)\"[^>]*>.*?</\1>",
                  lambda m: _decode_email(m.group(2)), text, flags=re.S)
    text = re.sub(r"/cdn-cgi/l/email-protection#([0-9a-f]+)",
                  lambda m: "mailto:" + _decode_email(m.group(1)), text)
    text = re.sub(r"<script\b[^>]*/cdn-cgi/scripts/[^>]*email-decode[^>]*></script>", "", text)
    text = re.sub(r"\s?<script\b[^>]*static\.cloudflareinsights\.com[^>]*></script>", "", text)
    text = text.replace("<!--email_off-->", "").replace("<!--/email_off-->", "")
    return text.encode("utf-8")


def same_page(live, local):
    squeeze = lambda b: re.sub(rb"\s+", b" ", b).strip()
    return squeeze(undo_cloudflare(live)) == squeeze(undo_cloudflare(local))


def fetch(url):
    request = urllib.request.Request(url, headers={
        "User-Agent": "Mozilla/5.0 (compatible; website-publish-check)", "Cache-Control": "no-cache"})
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return response.status, {k.lower(): v for k, v in response.headers.items()}, response.read()
    except urllib.error.HTTPError as error:
        return error.code, {}, b""
    except (urllib.error.URLError, OSError):
        return 0, {}, b""


def live_problems(base):
    problems = []
    # Stylesheet and script are asked for at the same versioned address the pages use.
    versions = dict(re.findall(r'"/?(assets/[\w./-]+\.(?:css|js))(\?v=[\w.-]+)"', read("index.html").decode("utf-8")))
    stamp = "?check=%d" % int(time.time())
    for rel in site_files():
        if rel in ALLOWED_NAMES:  # read by Cloudflare, never served
            continue
        if rel == "index.html":
            path = "/"
        elif rel.endswith(".html"):
            path = "/" + rel[:-5]
        else:
            path = "/" + rel + versions.get(rel, stamp)
        status, _, body = fetch(base + path)
        same = same_page(body, read(rel)) if rel.endswith(".html") else body == read(rel)
        if status != 200 or not same:
            problems.append("%s: answer %s, %s" % (path, status, "same" if same else "differs from the file"))
    status, headers, _ = fetch(base + "/")
    if "default-src 'self'" not in headers.get("content-security-policy", ""):
        problems.append("security header Content-Security-Policy missing")
    if headers.get("x-frame-options", "").upper() != "DENY":
        problems.append("security header X-Frame-Options missing")
    if headers.get("x-content-type-options", "").lower() != "nosniff":
        problems.append("security header X-Content-Type-Options missing")
    return problems


def check_live(base):
    for attempt in range(1, 11):
        problems = live_problems(base.rstrip("/"))
        if not problems:
            print("The live website matches the files.")
            return
        print("try %d of 10: %d difference(s)" % (attempt, len(problems)))
        if attempt < 10:
            time.sleep(30)
    for problem in problems:
        check(False, problem)


# ---------------------------------------------------------------- production

def check_production(sha):
    text = sys.stdin.read()  # holds account details: never print it
    try:
        newest = json.loads(text[re.search(r"^\[", text, re.M).start():])[0]  # skips any notice above the list
        source, environment = newest["Source"], newest["Environment"]
    except (ValueError, KeyError, IndexError, TypeError, AttributeError):
        check(False, "could not read Cloudflare's list of published versions")
        return
    if check(environment == "Production" and len(source) >= 7 and sha.startswith(source),
             "Cloudflare's newest production version is not this one. Check PRODUCTION_BRANCH."):
        print("Cloudflare shows this version in production.")


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    if mode == "files":
        check_files()
    elif mode == "live" and len(sys.argv) == 3:
        check_live(sys.argv[2])
    elif mode == "production" and len(sys.argv) == 3:
        check_production(sys.argv[2])
    else:
        sys.exit(__doc__)
    print("RESULT: " + ("%d problem(s)" % len(fails) if fails else "all good"))
    sys.exit(1 if fails else 0)
