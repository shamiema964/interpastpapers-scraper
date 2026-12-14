import io, json, re, time, random, datetime, urllib.request, urllib.parse
from pathlib import Path
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import Select

BASE = Path(__file__).parent
DOWNLOADS = BASE / "Downloads"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")
MIN_PDF_BYTES = 30 * 1024          # anything smaller than this is not a full paper

SYNONYMS = {
    "english": ["english", "englsih"],
    "maths": ["math", "maths", "mathematics"],
    "math": ["math", "maths", "mathematics"],
    "computer science": ["computer science", "computer", "cs"],
    "islamiat": ["islamiat", "islamic studies", "islamiyat"],
    "pak studies": ["pak studies", "pakistan studies", "pak study"],
    "biology": ["biology", "bio"],
    "chemistry": ["chemistry", "chem"],
    "physics": ["physics", "phy"],
}
CLASS_TOKENS = {
    "1": ["1st year", "first year", "part 1", "part i", "11th", "xi", "class 11", "fsc 1", "inter part 1"],
    "2": ["2nd year", "second year", "part 2", "part ii", "12th", "xii", "class 12", "fsc 2", "inter part 2"],
}

def norm(s):
    return " " + re.sub(r"[^a-z0-9]+", " ", (s or "").lower()).strip() + " "

def has(text, tok):
    return norm(tok) in text

def score(text, q):
    t = norm(text)
    s = 0
    subs = SYNONYMS.get(q["subject"].lower(), [q["subject"].lower()])
    if any(has(t, x) for x in subs): s += 3
    if str(q["year"]) in t: s += 3
    if any(has(t, x) for x in CLASS_TOKENS[q["cls"]]): s += 2
    if q["board"].lower() in t: s += 1
    return s

BOARD_ALIASES = {
    "lahore": ["lahore", "lhr"],
    "faisalabad": ["faisalabad", "fsd"],
    "gujranwala": ["gujranwala", "guranwala", "grw", "guj"],
    "rawalpindi": ["rawalpindi", "rwp"],
    "multan": ["multan", "mtn"],
    "sargodha": ["sargodha", "sgd"],
    "bahawalpur": ["bahawalpur", "bahawlpur", "bwp"],
    "dg khan": ["dg khan", "d g khan", "dgk"],
    "sahiwal": ["sahiwal", "swl"],
}
EDU_BOARD = {"dg khan": "Bise D G Khan", "bahawalpur": "Bise Bahawlpur", "gujranwala": "Bise Gujranwala"}
EDU_SUBJECT = {"maths": "Mathematics", "math": "Mathematics", "pak studies": "Pakistan Studies",
               "islamiat": "Islamiat Compulsory", "urdu": "Urdu"}
CLASS_NAME = {"1": "1st Year", "2": "2nd Year"}

def make_driver():
    errors = []
    try:
        o = webdriver.ChromeOptions()          # headful: browser window is visible
        o.add_argument("--start-maximized"); o.add_argument("--disable-blink-features=AutomationControlled"); o.add_experimental_option("excludeSwitches", ["enable-automation"]); o.page_load_strategy = "eager"
        return webdriver.Chrome(options=o)
    except Exception as e:
        errors.append("Chrome: " + str(e).splitlines()[0][:150])
    try:
        from selenium.webdriver.chrome.service import Service
        from webdriver_manager.chrome import ChromeDriverManager
        o = webdriver.ChromeOptions(); o.add_argument("--start-maximized"); o.add_argument("--disable-blink-features=AutomationControlled"); o.add_experimental_option("excludeSwitches", ["enable-automation"]); o.page_load_strategy = "eager"
        return webdriver.Chrome(service=Service(ChromeDriverManager().install()), options=o)
    except Exception as e:
        errors.append("webdriver-manager: " + str(e).splitlines()[0][:150])
    try:
        o = webdriver.EdgeOptions(); o.add_argument("--start-maximized"); o.add_argument("--disable-blink-features=AutomationControlled"); o.add_experimental_option("excludeSwitches", ["enable-automation"]); o.page_load_strategy = "eager"
        return webdriver.Edge(options=o)
    except Exception as e:
        errors.append("Edge: " + str(e).splitlines()[0][:150])
    raise RuntimeError(" | ".join(errors))

NET_FAIL = False        # set when a page could not be opened even after retries

def session_dead(e):
    m = str(e).lower()
    return any(x in m for x in ("invalid session id", "no such window", "target window already closed", "web view not found"))

def revive(driver, log):
    """Chrome was closed or crashed: open a fresh window inside the same driver object."""
    log("    Chrome window was closed -> opening a new one")
    try:
        driver.quit()
    except Exception:
        pass
    o = webdriver.ChromeOptions()
    o.add_argument("--start-maximized")
    o.page_load_strategy = "eager"
    webdriver.Chrome.__init__(driver, options=o)
    time.sleep(2)

def safe_get(driver, url, tries=6):
    """Open a page; if the connection is reset / fails, wait and try again (up to 4 times)."""
    global NET_FAIL
    for i in range(tries):
        try:
            driver.get(url)
            return
        except Exception as e:
            if session_dead(e):
                raise
            if i == tries - 1:
                NET_FAIL = True
                raise
            print(f"    connection problem ({str(e).splitlines()[0][:60]}), retrying {i + 2}/{tries}...")
            time.sleep(8 * (i + 1))

# ============================================================ HUMAN MODE
HUMAN_ONLY = True            # True: results come ONLY from clicking / typing / choosing like a person
ALLOW_URL_FALLBACK = False   # True: if the human way finds nothing, also try typed page addresses (old way)

def pause(a=0.7, b=1.8):
    time.sleep(random.uniform(a, b))

NEW_TAB = False

def human_click(driver, el):
    """Scroll the element into view, move the mouse onto it, wait a moment, click.
    If the link opens in a NEW TAB, switch to that tab (like a person would)."""
    global NEW_TAB
    from selenium.webdriver.common.action_chains import ActionChains
    before = list(driver.window_handles)
    try:
        driver.execute_script("arguments[0].scrollIntoView({block:'center'})", el)
        pause(0.4, 0.9)
        ActionChains(driver).move_to_element(el).pause(random.uniform(0.2, 0.6)).click().perform()
    except Exception:
        driver.execute_script("arguments[0].click()", el)       # an ad on top may block the mouse
    pause(0.8, 1.6)
    new = [h for h in driver.window_handles if h not in before]
    NEW_TAB = bool(new)
    if new:
        driver.switch_to.window(new[-1])
        pause(1.2, 2.2)

def go_back(driver):
    """Back button, or close the new tab if the last click opened one."""
    global NEW_TAB
    if NEW_TAB:
        try:
            if len(driver.window_handles) > 1:
                driver.close()
        except Exception:
            pass
        try:
            driver.switch_to.window(driver.window_handles[0])
        except Exception:
            pass
        NEW_TAB = False
    else:
        driver.back()
    pause(1.2, 2.2)

def close_extra_tabs(driver):
    global NEW_TAB
    try:
        hs = driver.window_handles
        for h in hs[1:]:
            driver.switch_to.window(h)
            driver.close()
        driver.switch_to.window(hs[0])
    except Exception:
        pass
    NEW_TAB = False

def human_type(driver, el, text):
    """Click the box and type letter by letter with small random gaps."""
    human_click(driver, el)
    try:
        el.clear()
    except Exception:
        pass
    for ch in text:
        el.send_keys(ch)
        time.sleep(random.uniform(0.04, 0.15))
    pause(0.4, 0.9)

def find_anchor(driver, pred):
    """First visible link whose (normalized text, lower-case decoded href) satisfies pred."""
    for a in driver.find_elements(By.TAG_NAME, "a"):
        try:
            if not a.is_displayed():
                continue
            href = a.get_attribute("href") or ""
            text = (a.text or a.get_attribute("title") or "").strip()
        except Exception:
            continue
        if href.startswith("http") and not blocked(href) and pred(norm(text), urllib.parse.unquote(href).lower()):
            return a
    return None

def click_anchor(driver, pred, label, log):
    a = find_anchor(driver, pred)
    if a is None:
        log(f"    could not find link: {label}")
        return False
    log(f"    click: {label}")
    human_click(driver, a)
    return True

BLOCKED = ("whatsapp.com", "wa.me", "facebook.com", "instagram.com", "youtube.com", "youtu.be",
           "twitter.com", "x.com", "tiktok.com", "play.google.com", "apps.apple.com", "t.me", "linkedin.com")

def blocked(href):
    host = urllib.parse.urlparse(href).netloc.lower()
    return any(host == b or host.endswith("." + b) for b in BLOCKED)

def same_site(a, b):
    ha = urllib.parse.urlparse(a).netloc.lower().replace("www.", "")
    hb = urllib.parse.urlparse(b).netloc.lower().replace("www.", "")
    return ha == hb or ha.endswith("." + hb) or hb.endswith("." + ha)

def is_pdf(href):
    return urllib.parse.urlparse(href).path.lower().endswith(".pdf")

def collect_links(driver):
    out = []
    for a in driver.find_elements(By.TAG_NAME, "a"):
        try:
            href = a.get_attribute("href")
            text = (a.text or a.get_attribute("title") or "").strip()
        except Exception:
            continue
        if href and href.startswith("http") and not blocked(href):
            out.append((href, text))
    for el in driver.find_elements(By.CSS_SELECTOR, "iframe[src],embed[src]"):
        try:
            src = el.get_attribute("src")
            if src and is_pdf(src): out.append((src, "embedded pdf"))
        except Exception:
            pass
    return out


JS_LINKS = ("return Array.from(document.querySelectorAll('a[href]')).map(a => "
            "[a.href, (a.innerText || a.textContent || a.title || '').replace(/\\s+/g,' ').trim()]);")
JS_MORE = """
const ok = e => e.offsetParent !== null && (e.innerText||'').trim().length < 30 &&
  /^(load|show|view|see)\\s+more/i.test((e.innerText||'').trim()) &&
  (e.tagName !== 'A' || !e.getAttribute('href') || /^(#|javascript)/i.test(e.getAttribute('href')));
const els = Array.from(document.querySelectorAll('button,a,div,span')).filter(ok);
if (els.length) { els[0].scrollIntoView({block:'center'}); els[0].click(); return true; }
return false;
"""

def harvest_links(driver, max_rounds=60):
    """Scroll the page step by step and collect links at EVERY step.
    Lists that load lazily / on scroll / via a 'Load more' button (like ilmkidunya) are
    only fully visible after scrolling, so one jump to the bottom misses most links."""
    seen, still, last_h = {}, 0, -1
    for _ in range(max_rounds):
        try:
            before = len(seen)
            for href, text in driver.execute_script(JS_LINKS):
                if href.startswith("http") and not blocked(href):
                    if href not in seen or len(text) > len(seen[href]):
                        seen[href] = text
            clicked = driver.execute_script(JS_MORE)
            driver.execute_script("window.scrollBy(0, Math.max(500, window.innerHeight * 0.7))")
            time.sleep(random.uniform(1.2, 1.8) if clicked else random.uniform(0.4, 0.9))
            h = driver.execute_script("return document.body.scrollHeight")
            bottom = driver.execute_script("return window.innerHeight + window.scrollY >= document.body.scrollHeight - 5")
        except Exception:
            break
        grew = (len(seen) > before) or (h != last_h) or clicked
        last_h = h
        still = 0 if grew else still + 1
        if bottom and still >= 3:
            break
    return list(seen.items())

def subject_ok(t, q):
    subs = SYNONYMS.get(q["subject"].lower(), [q["subject"].lower()])
    return any(has(t, x) for x in subs)

def board_ok(t, q):
    return any(has(t, a) for a in BOARD_ALIASES.get(q["board"].lower(), [q["board"].lower()]))

def class_ok(t, q):
    return any(has(t, x) for x in CLASS_TOKENS[q["cls"]])

def pdf_ok(href, text, page_ctx, parent_text, q):
    """Strict check: subject + board + class must match, and the YEAR must be in the link's own
    text/url (or the link it came from), not in the page title."""
    own = norm(urllib.parse.unquote(href) + " " + text + " " + parent_text)
    everything = own + norm(page_ctx)
    return (str(q["year"]) in own and subject_ok(everything, q)
            and board_ok(everything, q) and class_ok(everything, q))

def gather(driver, url, q, depth, visited, found, parent_text, log, load=True):
    if url in visited or len(visited) > 25:
        return
    visited.add(url)
    if load:
        log(f"    -> opening: {url[:90]}")
        safe_get(driver, url)
        time.sleep(2)
    page_ctx = driver.title + " " + urllib.parse.unquote(driver.current_url)
    links = collect_links(driver)
    log(f"    page has {len(links)} links, {sum(1 for h, _ in links if is_pdf(h))} pdf links")
    for href, text in links:
        if is_pdf(href) and pdf_ok(href, text, page_ctx, parent_text, q):
            found.append((score(href + " " + text + " " + page_ctx, q), href, text))
    if depth > 0:
        pages = []
        for href, text in links:
            if not is_pdf(href) and same_site(href, url):
                s = score(urllib.parse.unquote(href) + " " + text, q)
                if board_ok(norm(href + " " + text), q): s += 2
                if s >= 5: pages.append((s, href, text))
        pages.sort(reverse=True)
        for s, href, text in pages[:4]:
            gather(driver, href, q, depth - 1, visited, found, text, log)

def download_pdf(href, dest, referer):
    req = urllib.request.Request(href.replace(" ", "%20"), headers={"User-Agent": UA, "Referer": referer})
    with urllib.request.urlopen(req, timeout=60) as r:
        data = r.read()
    if not data.startswith(b"%PDF"):
        raise ValueError("file is not a PDF")
    if len(data) < MIN_PDF_BYTES:
        raise ValueError(f"file too small ({len(data)//1024} KB) - not a full paper")
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(data)

def session_of(text):
    return "Supplementary" if re.search(r"suppl|supply", text.lower()) else "Annual"

def start_url(src, q):
    tpl = src.get("search_url") or src["url"]
    b = q["board"].lower()
    return (tpl.replace("{query}", urllib.parse.quote_plus(f"{q['subject']} {q['cls']=='2' and '2nd year' or '1st year'} {q['board']} {q['year']}"))
               .replace("{board_name}", urllib.parse.quote_plus(EDU_BOARD.get(b, "Bise " + q["board"])))
               .replace("{class_name}", urllib.parse.quote_plus(CLASS_NAME[q["cls"]]))
               .replace("{subject_name}", urllib.parse.quote_plus(EDU_SUBJECT.get(q["subject"].lower(), q["subject"]))))


# ---------------------------------------------------------------- ilmkidunya
IKD = "https://www.ilmkidunya.com/past_papers/"
IKD_SLUG = {"lahore": "lahore", "gujranwala": "gujranwala", "multan": "multan", "faisalabad": "faisalabad",
            "sahiwal": "sahiwal", "sargodha": "sargodha", "rawalpindi": "rawalpindi",
            "bahawalpur": "bahawalpur", "dg khan": "dg-khan"}
IKD_CACHE = {}                                   # each subject is scanned only once
MEDIUM_PRI = {"both": 0, "english": 1, "": 2, "urdu": 3}

def ikd_group(t):
    if re.search(r"\bgroup (ii|2|2nd|second)\b|\b(second|2nd) group\b", t): return "II"
    if re.search(r"\bgroup (i|1|1st|first)\b|\b(first|1st) group\b", t): return "I"
    return ""

def ikd_parse(href, text=""):
    """ilmkidunya titles differ every year (Past Paper / Past Papers, Part II / Part 1 /
    Class 11th, Group II / Group 2, year before or after Board) - so parse both URL and link text."""
    path = urllib.parse.unquote(urllib.parse.urlparse(href).path.lower())
    m = re.search(r"/(past-papers?-[^/]+?)-(\d+)\.aspx$", path)
    if m:
        slug = m.group(1).replace("-", " ")
    elif "/past_papers/" in path and path.endswith(".aspx") and re.search(r"past papers?\b", (text or "").lower()):
        slug = path.rsplit("/", 1)[-1].replace(".aspx", "").replace("-", " ")      # if URL differs, use the link text
    else:
        return None
    t = norm(slug + " " + re.sub(r"\s+", " ", text or ""))
    ym = re.search(r"(?<!\d)((?:19|20)\d{2})(?!\d)", slug) or re.search(r"(?<!\d)((?:19|20)\d{2})(?!\d)", t)
    if not ym:
        return None
    kind = "objective" if " objective " in t else ("subjective" if " subjective " in t else "paper")
    medium = "both" if " both medium " in t else "english" if " english medium " in t else "urdu" if " urdu medium " in t else ""
    return {"year": int(ym.group(1)), "slug": t, "kind": kind, "group": ikd_group(t), "medium": medium}

def ikd_match(info, q, any_year=False):
    t = info["slug"]
    return ((any_year or info["year"] == q["year"]) and subject_ok(t, q) and board_ok(t, q) and class_ok(t, q))

def ikd_state(q):
    return IKD_CACHE.setdefault((q["board"].lower(), q["cls"], q["subject"].lower()),
                                {"papers": {}, "tried": set(), "extra": {}, "stage": 0})

def ikd_scan(driver, url, q, st, log, load=True):
    st["tried"].add(url)
    if load:
        log(f"    -> opening: {url[:90]}")
        safe_get(driver, url)
        time.sleep(2)
    cl = "12th" if q["cls"] == "2" else "11th"
    for retry in range(3):                                # site error (HTTP 500 / unreachable): wait and reload
        try:
            txt = (driver.execute_script("return (document.body.innerText||'').slice(0,300)") or "").lower()
        except Exception:
            txt = ""
        if load and ("http error" in txt or "isn\u2019t working" in txt or "can\u2019t be reached" in txt or "isn't working" in txt or not txt.strip()):
            log(f"    site error page, waiting and reloading ({retry + 1}/3)")
            time.sleep(6)
            safe_get(driver, url)
            time.sleep(2)
        else:
            break
    for _ in range(20):                                   # wait until the page really has its links
        try:
            if driver.execute_script("return document.querySelectorAll('a[href]').length") > 30: break
        except Exception:
            pass
        time.sleep(0.75)
    links = harvest_links(driver)
    if len(links) < 10:
        try:
            body = driver.execute_script("return (document.body.innerText||'').replace(/\\s+/g,' ').slice(0,160)")
            log(f"    WARNING: page looks empty/blocked. Title: {driver.title[:60]!r} | Text: {body!r}")
            log("    -> look at the Chrome window: a captcha / 'verify you are human' / error page?")
        except Exception:
            pass
    dbg = st.setdefault("dbg", [])
    n_paper, n_match = 0, 0
    for href, text in links:
        info = ikd_parse(href, text)
        if info:
            n_paper += 1
            dbg.append(f"{info['year']} | {href} | {text[:100]}")
            if ikd_match(info, q, any_year=True):
                n_match += 1
                st["papers"].setdefault(href, info)
                st.setdefault("pclass", {}).setdefault(href, st.get("cur_class"))
            continue
        h = urllib.parse.unquote(href).lower()
        if "/past_papers/" in h and h.endswith(".aspx") and "/past-paper" not in h and href not in st["tried"]:
            t = norm(h)
            is_subj = subject_ok(t, q) and board_ok(t, q)
            marker = (cl in h) or (("part2" if q["cls"] == "2" else "part1") in h)
            is_cls = (f"{cl}-past-papers" in h) and board_ok(t, q)
            if is_subj or is_cls:
                st["extra"][href] = 2 if (is_subj and marker) else 1
    log(f"    page has {len(links)} links, {n_paper} paper links, {n_match} match {q['subject']}")
    return links

# ---------------------------------------------------- ilmkidunya: search form (like a human)
def choose_option(opts, preds):
    """opts = [(value, text)]. preds = functions tried in order (best first). Returns (value, text) or None."""
    for p in preds:
        for val, text in opts:
            if val and not norm(text).strip().startswith("select") and p(norm(text)):
                return val, text
    return None

def find_select(driver, names, idx):
    for n in names:
        els = driver.find_elements(By.CSS_SELECTOR, f"select[name='{n}'], select[id='{n}']")
        if els:
            return els[0]
    sels = driver.find_elements(By.CSS_SELECTOR, "select.form-select")
    return sels[idx] if len(sels) > idx else None

def pick(driver, names, idx, preds, log, label, wait=10, finder=None):
    """Choose an option in a <select> by its visible text. Waits because Class/Subject lists may load after the previous choice."""
    end, opts = time.time() + wait, []
    finder = finder or (lambda: find_select(driver, names, idx))
    while time.time() < end:
        el = finder()
        if el is not None:
            opts = [(o.get_attribute("value"), (o.text or "").strip()) for o in Select(el).options]
            got = choose_option(opts, preds)
            if got:
                try:
                    from selenium.webdriver.common.action_chains import ActionChains
                    ActionChains(driver).move_to_element(finder()).perform()
                except Exception:
                    pass
                pause(0.5, 1.2)
                Select(finder()).select_by_value(got[0])
                log(f"    {label}: {got[1]}")
                time.sleep(1.2)
                return got
        time.sleep(0.6)
    log(f"    {label}: no match. Options on page: {[t for _, t in opts][:30]}")
    return None

def ikd_search(driver, q, st, log, want_class=None):
    """Open ilmkidunya past papers page, choose Board, Class, Subject in the search bar and press search."""
    log("    -> search form: ilmkidunya.com/past_papers")
    safe_get(driver, "https://www.ilmkidunya.com/")
    time.sleep(2)
    safe_get(driver, IKD)
    time.sleep(2.5)
    b = q["board"].lower()
    cls = pick(driver, ["boardId", "boardDropdown"], 0,
               [lambda t: board_ok(t, q) and " board " in t, lambda t: board_ok(t, q)], log, "Board")
    if not cls: return
    # The Subject list depends on the Class, so try EVERY class that matches until the subject appears
    cel = None
    for attempt in range(2):
        for _ in range(16):
            c0 = find_select(driver, ["classId", "classDropdown"], 1)
            if c0 is not None:
                o0 = Select(c0).options
                if len(o0) > 1 and "loading" not in (o0[0].text or "").lower(): break
            time.sleep(0.5)
        else:
            log("    class list still loading, choosing the board again")
            bel = find_select(driver, ["boardId", "boardDropdown"], 0)
            Select(bel).select_by_index(0)
            time.sleep(0.8)
            Select(find_select(driver, ["boardId", "boardDropdown"], 0)).select_by_value(cls[0])
            driver.execute_script("arguments[0].dispatchEvent(new Event('change',{bubbles:true}))", find_select(driver, ["boardId", "boardDropdown"], 0))
            continue
        break
    for _ in range(40):
        cel = find_select(driver, ["classId", "classDropdown"], 1)
        if cel is not None:
            o = Select(cel).options
            if len(o) > 1 and "loading" not in (o[0].text or "").lower(): break
        time.sleep(0.5)
    if cel is None: return
    copts = [(o.get_attribute("value"), (o.text or "").strip()) for o in Select(cel).options]
    log(f"    class options: {[t for _, t in copts]}")
    cands = [(v, t) for v, t in copts if v and class_ok(norm(t), q)]
    cands.sort(key=lambda x: 0 if re.search(r"fsc|f\.sc|inter", x[1].lower()) else 1)
    st["cand_vals"] = [v for v, _ in cands]
    done = st.setdefault("done_classes", set())
    cands = [c for c in cands if c[0] == want_class] if want_class else [c for c in cands if c[0] not in done]
    sj = None
    cls_val = None
    for v, t in cands:
        done.add(v)
        Select(find_select(driver, ["classId", "classDropdown"], 1)).select_by_value(v)
        log(f"    Class: {t}")
        time.sleep(2)
        sj = pick(driver, ["subjectId", "subjectDropdown"], 2,
                  [lambda t: subject_ok(t, q) and class_ok(t, q), lambda t: subject_ok(t, q)], log, "Subject", wait=6)
        if sj:
            cls_val = v
            st["cur_class"] = v
            break
    if not sj: return
    # press the search button like a person (mouse move + click)
    for css in (".banner-form button", ".banner-form a.btn", ".banner-form input[type=submit]",
                ".banner-form .search-btn", "button[type=submit]", ".banner-form a"):
        try:
            els = [e for e in driver.find_elements(By.CSS_SELECTOR, css) if e.is_displayed()]
        except Exception:
            continue
        if els:
            human_click(driver, els[0])
            for _ in range(24):
                time.sleep(0.5)
                if "search_papers" in driver.current_url.lower(): break
            if "search_papers" in driver.current_url.lower(): break
    if "search_papers" not in driver.current_url.lower():
        if HUMAN_ONLY:
            log("    search button did not open the results page (typed addresses are switched off: HUMAN_ONLY)")
            return
        vals = []                                                # old way: same address the site builds itself
        for names, i in ((["boardId", "boardDropdown"], 0), (["classId", "classDropdown"], 1), (["subjectId", "subjectDropdown"], 2)):
            el = find_select(driver, names, i)
            vals.append(Select(el).first_selected_option.get_attribute("value") if el is not None else "0")
        safe_get(driver, f"{IKD}search_papers.aspx?boardid={vals[0]}&classId={vals[1]}&subjectid={vals[2]}")
        time.sleep(2)
    st["results_url"] = driver.current_url
    st.setdefault("res_by_class", {})[cls_val] = driver.current_url
    log(f"    results page: {driver.current_url[:100]}")
    links = ikd_scan(driver, driver.current_url, q, st, log, load=False)
    pages = [h for h, _ in links if "search_papers" in h.lower() and h not in st["tried"]]
    for h in pages[:6]:                                         # result pages 2, 3, ... (click the page number)
        if HUMAN_ONLY:
            want = urllib.parse.unquote(h).lower()
            a = find_anchor(driver, lambda t, hh: hh == want)
            if a is None: continue
            log(f"    click: result page link {a.text.strip()[:10]!r}")
            human_click(driver, a)
            ikd_scan(driver, driver.current_url, q, st, log, load=False)
            go_back(driver)
        else:
            ikd_scan(driver, h, q, st, log)

def ikd_ensure_results(driver, q, st, log, href=None):
    """Be on the search results page (search again like a person if the browser went elsewhere)."""
    need = st.get("pclass", {}).get(href) if href else None
    want = st.get("res_by_class", {}).get(need) if need else st.get("results_url")
    if want and driver.current_url == want:
        return True
    ikd_search(driver, q, st, log, want_class=need)
    want = st.get("res_by_class", {}).get(need) if need else st.get("results_url")
    return bool(want) and driver.current_url == want

def ikd_complete(found):
    groups = {}
    for href, info in found.items():
        slot = groups.setdefault(info["group"], {})
        cur = slot.get(info["kind"])
        pri = MEDIUM_PRI.get(info["medium"], 2)
        if cur is None or pri < cur[0]:
            slot[info["kind"]] = (pri, href)
    groups = {g: {k: v[1] for k, v in kinds.items()} for g, kinds in groups.items()}
    return {g: k for g, k in groups.items() if ("paper" in k) or ("objective" in k and "subjective" in k)}, groups

def ikd_images(driver, url, human=False):
    if human:                                              # click the paper link on the results page
        want = urllib.parse.unquote(url).lower()
        a = find_anchor(driver, lambda t, hh: hh == want)
        if a is None:
            raise RuntimeError("paper link is not visible on the results page")
        human_click(driver, a)
        pause(1.5, 2.5)
        for _ in range(4):                                 # scroll down a little, like reading
            driver.execute_script("window.scrollBy(0, 500)")
            pause(0.4, 0.9)
    else:
        safe_get(driver, url)
        time.sleep(2)
    srcs = []
    for sel in ("img[alt='Paper Image']", "img[src*='pastpapers.ilmkidunya.com']", "img[src*='past_papers/Images']"):
        for el in driver.find_elements(By.CSS_SELECTOR, sel):
            srcs.append(el.get_attribute("src"))
        if srcs:
            break
    out = []
    for x in srcs:
        if x and x not in out:
            out.append(x)
    return out

def fetch_bytes(url, referer):
    safe = urllib.parse.quote(url, safe=":/%?&=()+,;@!$'*~#[]")
    req = urllib.request.Request(safe, headers={"User-Agent": UA, "Referer": referer})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read()

def images_to_pdf(blobs, dest):
    from PIL import Image
    imgs = [Image.open(io.BytesIO(b)).convert("RGB") for b in blobs]
    dest.parent.mkdir(parents=True, exist_ok=True)
    imgs[0].save(dest, "PDF", save_all=True, append_images=imgs[1:], resolution=150.0)

def ikd_fetch(driver, q, log, mode="url"):
    """mode 'human' = use the site's search form only. mode 'url' = old way (listing pages)."""
    slug = IKD_SLUG.get(q["board"].lower())
    if not slug:
        return [], "this board is not supported on ilmkidunya"
    cl = "12th" if q["cls"] == "2" else "11th"
    st = ikd_state(q)
    year_found = lambda: {h: i for h, i in st["papers"].items() if i["year"] == q["year"]}

    if mode == "human":                                      # STEP 1: the site's own search form
        close_extra_tabs(driver)
        if not st.get("results_url") and st.get("search_tries", 0) < 3:
            st["search_tries"] = st.get("search_tries", 0) + 1
            try:
                ikd_search(driver, q, st, log)
            except Exception as e:
                log(f"    search form error: {str(e).splitlines()[0][:120]}")
        for _ in range(3):                                   # year missing? try the other matching class (e.g. 12th after FSc Part 2)
            if ikd_complete(year_found())[0]:
                break
            left = [v for v in st.get("cand_vals", []) if v not in st.get("done_classes", set())]
            if not left or st.get("search_tries", 0) >= 8:
                break
            st["search_tries"] = st.get("search_tries", 0) + 1
            try:
                ikd_search(driver, q, st, log)
            except Exception as e:
                log(f"    search form error: {str(e).splitlines()[0][:120]}")
                break
    else:                                                    # STEP 2: old way, direct pages
        if st["stage"] == 0:                                 # class + board listing pages
            for u in (f"{IKD}{slug}{cl}-past-papers.aspx", f"{IKD}{slug}-board-past-papers.aspx"):
                ikd_scan(driver, u, q, st, log)
            st["stage"] = 1
        if not ikd_complete(year_found())[0] and st["stage"] == 1:   # subject-listing pages
            n = 0
            for href, _ in sorted(st["extra"].items(), key=lambda x: -x[1]):
                if href in st["tried"]: continue
                ikd_scan(driver, href, q, st, log)
                n += 1
                if n >= 6: break
            st["stage"] = 2

    found = year_found()
    complete, groups = ikd_complete(found)
    if not found:
        yrs = sorted({i["year"] for i in st["papers"].values()})
        log(f"    years found on ilmkidunya for this subject: {yrs if yrs else 'none'}")
        try:
            if mode != "url": raise RuntimeError("debug file only after the last step")
            DOWNLOADS.mkdir(exist_ok=True)
            (DOWNLOADS / "debug_ilmkidunya.txt").write_text("\n".join(st.get("dbg", [])), encoding="utf-8")
            log("    debug list saved: Downloads/debug_ilmkidunya.txt")
        except Exception:
            pass
        return [], f"not found on ilmkidunya: {q['year']}"
    for g, kinds in groups.items():
        if g not in complete:
            miss = [k for k in ("objective", "subjective") if k not in kinds]
            log(f"    Group {g or '-'}: incomplete paper (missing: {', '.join(miss)})")
    if not complete:
        return [], "full paper not found (objective or subjective part is missing)"
    paths = []
    for g, kinds in sorted(complete.items()):
        blobs, sess = [], "Annual"
        for kind in ("objective", "subjective", "paper"):
            if kind not in kinds: continue
            if re.search(r"suppl|supply", kinds[kind].lower()): sess = "Supplementary"
            if HUMAN_ONLY and not ikd_ensure_results(driver, q, st, log, kinds[kind]):
                raise RuntimeError("could not get back to the results page")
            srcs = ikd_images(driver, kinds[kind], human=HUMAN_ONLY)
            if not srcs:
                raise RuntimeError(f"no paper image found on the {kind} page")
            for u in srcs:
                b = fetch_bytes(u, driver.current_url)
                if len(b) < 15 * 1024:
                    raise RuntimeError("image too small - not a full paper")
                blobs.append(b)
            if HUMAN_ONLY:                                 # go back to the list, like the Back button
                go_back(driver)
        if q["session"] != "Any" and sess != q["session"]:
            continue
        fname = f"{q['board']}_Part{q['cls']}_{q['subject'].replace(' ', '')}_{q['year']}" + (f"_Group{g}" if g else "") + ".pdf"
        dest = DOWNLOADS / str(q["year"]) / sess / fname
        images_to_pdf(blobs, dest)
        paths.append(dest)
    if not paths:
        return [], "no paper found for this session"
    return paths, None

# ---------------------------------------------- other websites: search like a human first
SEARCH_BOX_CSS = ("input[type=search]", "input[name='s']", "input[name='q']", "input[name='search']",
                  "input[placeholder*='earch' i]", "input[type=text]")
SUBMIT_CSS = ("button[type=submit]", "input[type=submit]", "form button", "form .btn")

def find_select_like(driver, key):
    for e in driver.find_elements(By.CSS_SELECTOR, f"select[name*='{key}' i], select[id*='{key}' i]"):
        try:
            if e.is_displayed(): return e
        except Exception:
            pass
    return None

def human_search(driver, src, q, log, qtext=None):
    """Open the site and use its own search: dropdowns (board / class / subject) if it has them,
    otherwise the search box (type + Enter). Returns True if a search was submitted."""
    log(f"    -> human-like search on {src['url'][:60]}")
    safe_get(driver, src["url"])
    time.sleep(2.5)
    done = False
    # 1) dropdown form
    if find_select_like(driver, "board") and find_select_like(driver, "subject"):
        got = pick(driver, [], 0, [lambda t: board_ok(t, q)], log, "Board", wait=6, finder=lambda: find_select_like(driver, "board"))
        if find_select_like(driver, "class"):
            pick(driver, [], 0, [lambda t: class_ok(t, q)], log, "Class", wait=6, finder=lambda: find_select_like(driver, "class"))
        sj = pick(driver, [], 0, [lambda t: subject_ok(t, q)], log, "Subject", wait=6, finder=lambda: find_select_like(driver, "subject"))
        if got and sj:
            for css in SUBMIT_CSS:
                els = [e for e in driver.find_elements(By.CSS_SELECTOR, css) if e.is_displayed()]
                if els:
                    human_click(driver, els[0])
                    done = True
                    break
    # 2) search box (many sites hide it behind a magnifier icon: click the icon, then look again)
    if not done:
        from selenium.webdriver.common.keys import Keys
        query = qtext or f"{q['subject']} {'2nd year' if q['cls'] == '2' else '1st year'} {q['board']} {q['year']}"
        def visible_box():
            for css in ([src["search_box"]] if src.get("search_box") else []) + list(SEARCH_BOX_CSS):
                for e in driver.find_elements(By.CSS_SELECTOR, css):
                    try:
                        if e.is_displayed() and e.is_enabled(): return e
                    except Exception:
                        pass
            return None
        box = visible_box()
        if box is None:
            for css in ("[class*='search' i] a", "a[class*='search' i]", "button[class*='search' i]", "[aria-label*='search' i]",
                        "[class*='search' i][role='button']", "[class*='search-icon' i]", "[class*='search-toggle' i]", "i[class*='search' i]"):
                for e in driver.find_elements(By.CSS_SELECTOR, css)[:4]:
                    try:
                        if e.is_displayed():
                            human_click(driver, e)
                            box = visible_box()
                            if box is not None: break
                    except Exception:
                        pass
                if box is not None: break
        if box is not None:
            human_type(driver, box, query)
            box.send_keys(Keys.ENTER)
            log(f"    typed in search box: {query}")
            done = True
    if not done:
        try:
            ins = [(e.get_attribute("name") or e.get_attribute("id") or e.get_attribute("type") or "?") for e in driver.find_elements(By.CSS_SELECTOR, "input,select")]
            log(f"    no search form / search box found. Page has inputs/selects: {ins[:25]}")
        except Exception:
            log("    no search form / search box found on this site")
        return False
    time.sleep(3)
    log(f"    results page: {driver.current_url[:100]}")
    return True

# ------------------------------------------------------------------ Ustad360 (exact page structure)
USTAD_CODE = {"lahore": "lhr", "faisalabad": "fsd", "gujranwala": "guj", "rawalpindi": "rwp", "multan": "mtn",
              "sargodha": "sgd", "bahawalpur": "bwp", "dg khan": "dgk", "sahiwal": "swl"}
JS_ROWS = """
const out = [];
for (const a of document.querySelectorAll('a[href]')) {
  let el = a, row = '';
  for (let i = 0; i < 5 && el.parentElement; i++) {
    el = el.parentElement;
    const t = (el.innerText || '').replace(/\\s+/g, ' ').trim();
    if (/\\.pdf/i.test(t) && t.length < 220) { row = t; break; }
  }
  out.push([a.href, (a.innerText || '').replace(/\\s+/g, ' ').trim(), row]);
}
return out;
"""
JS_OPEN_YEAR = """
const year = arguments[0];
const re = new RegExp('past\\\\s*papers?\\\\s*' + year + '\\\\s*$', 'i');
let best = null;
for (const e of document.querySelectorAll('button, h2, h3, h4, h5, div, span, a, summary')) {
  const t = (e.innerText || '').replace(/\\s+/g, ' ').trim();
  if (t.length < 90 && re.test(t)) { if (!best || t.length <= best.t.length) best = {e: e, t: t}; }
}
if (!best) return false;
best.e.scrollIntoView({block: 'center'});
best.e.click();
return true;
"""

def ustad_open_subject_page(driver, q, log):
    cl = "12th" if q["cls"] == "2" else "11th"
    subs = SYNONYMS.get(q["subject"].lower(), [q["subject"].lower()])
    slugs = []
    for x in [q["subject"].lower()] + subs:
        sl = re.sub(r"[^a-z0-9]+", "-", x).strip("-")
        if sl and sl not in slugs: slugs.append(sl)
    for sl in slugs:                                       # 1) the page address pattern seen on the site
        url = f"https://ustad360.com/{cl}-class-{sl}-past-papers-pdf-for-punjab-boards/"
        log(f"    -> opening: {url[:90]}")
        safe_get(driver, url)
        time.sleep(2.5)
        txt = (driver.execute_script("return (document.body.innerText||'').toLowerCase()") or "")
        if "past papers" in txt and "page not found" not in txt and "404" not in driver.title:
            return True
    cat = f"https://ustad360.com/past-papers/punjab/{'2nd' if q['cls'] == '2' else '1st'}-year/"   # 2) the class page
    log(f"    -> opening: {cat}")
    safe_get(driver, cat)
    time.sleep(2.5)
    for href, text in driver.execute_script(JS_LINKS):
        t = norm(urllib.parse.unquote(href) + " " + text)
        if subject_ok(t, q) and f" {cl} " in t and " past papers " in t and href.rstrip("/") != cat.rstrip("/"):
            log(f"    -> opening: {href[:90]}")
            safe_get(driver, href)
            time.sleep(2.5)
            return True
    return False

def ustad_pick_row(driver, q, log):
    """On the subject page: open the year box, find the row 'Physics-12-LHR-24.pdf', take its Download link."""
    code = USTAD_CODE.get(q["board"].lower())
    if not code:
        log("    Ustad360: board not supported")
        return None
    opened = driver.execute_script(JS_OPEN_YEAR, str(q["year"]))
    log(f"    year box {q['year']}: {'opened' if opened else 'not found on page'}")
    pause(1.0, 1.8)
    yy = str(q["year"])[-2:]
    cands = []
    for href, text, row in driver.execute_script(JS_ROWS):
        nr = norm(row)
        if row and f" {code} " in nr and (f" {yy} " in nr or f" {q['year']} " in nr) and href.startswith("http"):
            pri = 0 if "download" in text.lower() else (1 if href.lower().split("?")[0].endswith(".pdf") else 2)
            cands.append((pri, href, row))
    cands.sort()
    log(f"    rows for {code.upper()} {yy}: {len(cands)}")
    for pri, href, row in cands[:4]:
        log(f"      - {row[:60]} -> {href[:80]}")
        dest = DOWNLOADS / str(q["year"]) / "Annual" / f"{q['board']}_Part{q['cls']}_{q['subject'].replace(' ', '')}_{q['year']}.pdf"
        try:
            download_pdf(href, dest, driver.current_url)
            return [dest]
        except Exception as e:
            log(f"    pdf reject: {e}")
    return None

def ustad_fetch(driver, q, log):
    """URL way (only used when ALLOW_URL_FALLBACK = True)."""
    if not ustad_open_subject_page(driver, q, log):
        log("    Ustad360: subject page not found")
        return None
    return ustad_pick_row(driver, q, log)

def ustad_human(driver, q, log):
    """Home page -> menu 'Past Papers' -> Punjab class page -> subject page -> year box -> Download."""
    cl = "12th" if q["cls"] == "2" else "11th"
    yr = "2nd year" if q["cls"] == "2" else "1st year"
    def class_link(t, h):
        x = t + " " + norm(h)
        return " punjab " in x and (f" {yr} " in x) and " past " in x
    def subject_link(t, h):
        x = norm(t + " " + h)
        return subject_ok(x, q) and f" {cl} " in x and " past papers " in x
    log("    -> human way on https://ustad360.com/")
    safe_get(driver, "https://ustad360.com/")
    pause(2, 3)
    reached = False
    if click_anchor(driver, lambda t, h: t.strip() == "past papers", "menu: Past Papers", log):
        if click_anchor(driver, class_link, f"Punjab {yr} past papers", log):
            reached = click_anchor(driver, subject_link, f"{cl} class {q['subject']} page", log)
    if not reached:                                        # use the site's own search box
        log("    menu way did not reach the subject page, using the search box")
        safe_get(driver, "https://ustad360.com/")
        pause(2, 3)
        if human_search(driver, {"url": "https://ustad360.com/"}, q, log, qtext=f"{cl} class {q['subject']} past papers"):
            reached = click_anchor(driver, subject_link, f"{cl} class {q['subject']} page", log)
    if not reached:
        log("    Ustad360: subject page not reached")
        return None
    pause(1.5, 2.5)
    return ustad_pick_row(driver, q, log)

def log_results_preview(driver, log, n=12, strict=False):
    """Write the first result links (text + url) to the log, so we can see what the site returned.
    strict=True: only links that look like a real paper (a year, .pdf or 'download')."""
    pattern = "/(19|20)\\d\\d|\\.pdf|download/i" if strict else "/(19|20)\\d\\d|paper|past/i"
    try:
        items = driver.execute_script(
            "return Array.from(document.querySelectorAll('a[href]')).map(a=>[(a.innerText||a.textContent||'').replace(/\\s+/g,' ').trim(), a.href])"
            ".filter(x=>x[0].length>12 && (" + pattern + ").test(x[0]+' '+x[1])).slice(0,%d)" % n)
        log(f"    result page has {len(items)} paper-like links (first {n}):")
        for t, h in items:
            log(f"      - {t[:70]} -> {h[:90]}")
    except Exception:
        pass

def try_other(driver, src, q, log, mode):
    """Ustad360 / Eduvision etc. mode 'human' = search like a human, mode 'url' = direct URL way."""
    close_extra_tabs(driver)
    found, visited = [], set()
    if mode == "url" and "ustad360" in src.get("url", ""):
        return ustad_fetch(driver, q, log)
    if mode == "human":
        if "ustad360" in src.get("url", ""):
            return ustad_human(driver, q, log)
        if human_search(driver, src, q, log):
            log_results_preview(driver, log)
            if "eduvision" in src.get("url", ""):            # click the matching result card
                card = lambda t, h: subject_ok(t, q) and class_ok(t, q) and board_ok(t, q) and "index.php" not in h
                if click_anchor(driver, card, "result card", log):
                    pause(1.5, 2.5)
                    log(f"    now on: {driver.current_url[:100]}  | title: {driver.title[:50]!r}")
                    harvest_links(driver, max_rounds=12)
                    log_results_preview(driver, log, strict=True)
            gather(driver, driver.current_url, q, 1, visited, found, "", log, load=False)
    else:
        gather(driver, start_url(src, q), q, 2, visited, found, "", log)
    found.sort(reverse=True)
    if not found:
        log("    no paper link for this year on this source")
    tried = set()
    for s, href, text in found[:5]:
        if href in tried: continue
        tried.add(href)
        sess = session_of(href + " " + text)
        if q["session"] != "Any" and sess != q["session"]:
            continue
        fname = f"{q['board']}_Part{q['cls']}_{q['subject'].replace(' ', '')}_{q['year']}.pdf"
        dest = DOWNLOADS / str(q["year"]) / sess / fname
        try:
            download_pdf(href, dest, driver.current_url)
            return [dest]
        except Exception as e:
            log(f"    pdf reject: {e}")
    return None

STEP_ORDER = ("human",) + (("url",) if (ALLOW_URL_FALLBACK or not HUMAN_ONLY) else ())   # human first; typed addresses only if allowed

def fetch_paper(driver, sources, q, log):
    """STEP 1: search like a human on EVERY site (next site if not found).
       STEP 2: only if no site gave the paper, the old direct-URL way on every site."""
    global NET_FAIL
    titles = {"url": "old way (direct pages / URLs)", "human": "human-like search"}
    for n, mode in enumerate(STEP_ORDER, 1):
        log(f"  STEP {n}: {titles[mode]} on every site")
        for round_no in (1, 2):
            NET_FAIL = False
            for src in sources:
                log(f"  Source try: {src['name']}")
                try:
                    if src.get("type") == "ilmkidunya":
                        paths, err = ikd_fetch(driver, q, log, mode)
                        if err: log(f"    {err}")
                    else:
                        paths = try_other(driver, src, q, log, mode)
                    if paths:
                        return paths, src["name"], None
                except Exception as e:
                    log(f"    source error: {str(e).splitlines()[0][:120]}")
                    if session_dead(e):
                        try:
                            revive(driver, log)
                        except Exception as e2:
                            log(f"    could not reopen Chrome: {str(e2).splitlines()[0][:100]}")
                log(f"  not found on {src['name']} -> trying next source")
            if round_no == 1 and NET_FAIL:                  # a site reset the connection: wait, then go through the sites once more
                log("  network problem seen, waiting 15 sec and trying this step once more")
                time.sleep(15)
            else:
                break
    return None, None, "ERROR: full paper not found on any source"

def run_job(params, log, add_result):
    sources = json.loads((BASE / "sources.json").read_text(encoding="utf-8"))
    IKD_CACHE.clear()
    driver = make_driver()
    try:
        for year in range(params["year_from"], params["year_to"] + 1):
            for subject in params["subjects"]:
                if year > datetime.date.today().year:          # future year: no papers exist yet
                    log(f"\n[{subject} {year}] skipped: {year} has not come yet")
                    add_result({"subject": subject, "year": year, "ok": False,
                                "error": f"{year} has not come yet - no papers"})
                    continue
                q = {"subject": subject, "year": year, "cls": params["cls"],
                     "board": params["board"], "session": params["session"]}
                log(f"\n[{subject} {year}] searching...")
                paths, src, err = fetch_paper(driver, sources, q, log)
                if paths:
                    for path in paths:
                        rel = path.relative_to(DOWNLOADS).as_posix()
                        gm = re.search(r"_Group([IV]+)\.pdf$", path.name)
                        log(f"  OK  {rel}  ({src})")
                        add_result({"subject": subject, "year": year, "group": gm.group(1) if gm else "",
                                    "ok": True, "file": rel, "source": src})
                else:
                    log(f"  {err}: {subject} {year}")
                    add_result({"subject": subject, "year": year, "ok": False, "error": err})
    finally:
        driver.quit()
        log("\nJob finished.")