import csv
import json
import os
import random
import re
import shutil
import sys
import time
from urllib.parse import urlparse

from playwright.async_api import Frame, Page
from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeoutError

from lists.accept_words import COOKIE_CONSENT_PHRASES
from lists.dictWords import reject_words, second_step


# Global variables
debug = False


def rename_video(page: Page, site: str, mode: str):
    """
    Move and rename a recorded video file produced by Playwright.

    Parameters:
    - page: Playwright Page object which may contain a video recording.
    - site: Short site identifier used to name the file.
    - mode: Mode string (e.g. 'accept', 'reject', 'block') used in the file path/name.

    """
    video = page.video
    if video:
        video_path = video.path()
        timestamp = time.time()
        new_file_name = ""
        if debug:
            new_file_name = f"{mode}-{site}-{timestamp}.webm"
        else:
            # According to the requirements from the assignment
            new_file_name = f"{site}.webm"
        new_path = os.path.join(f"crawl_data_{mode}/", new_file_name)
        shutil.move(video_path, new_path)
        print(f"[DEBUG] Video renamed as: {new_path}")


def make_screenshot(page: Page, file_name: str, mode: str, timing: str):
    """
    Save a screenshot of the current page to disk.

    Parameters:
    - page: Playwright Page object to screenshot.
    - file_name: Base name for the screenshot file.
    - mode: Mode string used in the output directory (e.g. 'accept', 'reject', 'block').
    - timing: Descriptor inserted into the filename to indicate when the screenshot was taken.
    
    """
    try:
        page.screenshot(
            path=f"crawl_data_{mode}/{file_name}_{timing}_consent.png", full_page=True
        )
    # might fail because the page is too large:
    # Cairo based implementations (Linux and Windows) have hard limit of 32767 (see https://github.com/microsoft/playwright/issues/16727).
    except:
        print("[INFO]: Page is too large. Taking partial picture... ")
        try:
            page.screenshot(path=f"images/{mode}/{timing}/small/{file_name}.png")
        except:
            print("[INFO]: Page scheenshot failed")

        pass


# Extract the domains to block
def extract_tracker_domains(file_path: str) -> set:
    """
    Load tracker service definitions from a JSON file and extract a set of domains.

    Parameters:
    - file_path: Path to the JSON file containing tracker definitions (lists/services.json).

    Returns:
    - A set of domain strings aggregated from selected categories in the file.
    """
    with open(file_path, "r", encoding="utf-8") as file:
        data = json.load(file)

    categories = [
        "Advertising",
        "Analytics",
        "Social",
        "FingerprintingInvasive",
        "FingerprintingGeneral",
    ]
    domains = set()
    for category in categories:
        for entity in data["categories"][category]:
            for _, company_data in entity.items():
                for _, domain_list in company_data.items():
                    if isinstance(domain_list, list):
                        domains.update(domain_list)
    return domains


# Block requests from tracker domains
def block_trackers(page: Page):
    """
    Install a Playwright route on the page that aborts requests to known tracker domains.

    Parameters:
    - page: Playwright Page object to attach the route to.

    Behavior:
    - Loads tracker domains via extract_tracker_domains.
    - Intercepts all requests ("**/*") and aborts those whose hostname or parent domain
      matches an entry in the blocklist.
    - Logs an informational message when blocking is enabled and logs each blocked request
      with a counter and the request URL.
    """
    domains = extract_tracker_domains("lists/services.json")
    # Use a mutable container so nested handler can increment the counter.
    blocked_count = [0]

    def should_block(url: str) -> bool:
        """Return True if the given URL belongs to a blocked tracker domain."""
        parsed = urlparse(url)
        hostname = parsed.hostname or ""

        # Walk up the domain (subdomain.parent.tld -> parent.tld -> tld)
        parts = hostname.split(".")
        for i in range(len(parts)):
            potential_domain = ".".join(parts[i:])
            if potential_domain in domains:
                return True
        return False

    def handle_route(route):
        """
        Route handler called by Playwright for each request. Aborts matched tracker requests
        and lets others continue.
        """
        url = route.request.url
        if should_block(url):
            blocked_count[0] += 1

            hostname = urlparse(url).hostname or "unknown"
            print(f"[BLOCK] Request #{blocked_count[0]} blocked: {hostname} | {url}")
            route.abort("blockedbyClient")
        else:
            route.continue_()

    page.route("**/*", handle_route)
    print(f"[INFO] Tracker blocking enabled. Loaded {len(domains)} tracker domains.")


# Scroll to the bottom of the page in a more natural/human-like manner
def scroll_to_bottom_random(
    page: Page, scroll_time: float
):  
    """
    Gradually scroll down the page in randomized steps to simulate human behavior.

    Parameters:
    - page: Playwright Page object to interact with.
    - scroll_time: Maximum time in seconds to attempt scrolling before timing out.
    """
    at_bottom = False
    start_time = time.time()
    elapsed_time = 0.0

    while not at_bottom and not elapsed_time > scroll_time:
        page.evaluate("window.scrollBy(0,%d)" % (10 + int(800 * random.random())))

        at_bottom = page.evaluate(
            "((window.scrollY + window.innerHeight ) + 1 > document.body.scrollHeight )"
        )

        time.sleep(0.1 + random.random())
        # Timer to check if scrolling to bottom takes too long
        current_time = time.time()
        elapsed_time = current_time - start_time
        if elapsed_time > scroll_time:
            print("Bottom not reached, this page might be infinite, so timing out")


# Scroll to the bottom of the page in one go
def scroll_once(page: Page):
    """
    Jump-scroll directly to the bottom of the page.
    """
    page.evaluate("window.scrollTo(0, document.body.scrollHeight);")


def handle_cookies(site: str, page: Page, reject: bool = False, time_out: int = 1000):
    """
    Orchestrate cookie consent handling for a page.

    Parameters:
    - site: Identifier for logging purposes.
    - page: Playwright Page object to operate on.
    - reject: If True, attempt to reject cookies; otherwise attempt to accept.
    - time_out: Timeout in milliseconds passed to Playwright's inner_text calls.
    """
    seen_buttons = set()
    print(
        f"[INFO] Starting cookie handler for site: {site} | Mode: {'REJECT' if reject else 'ACCEPT'}"
    )

    _handle_cookies_recursive(site, page, reject, time_out, seen_buttons, depth=0)

    print(f"[INFO] Cookie handling completed for {site}")


def _handle_cookies_recursive(
    site: str, page: Page, reject: bool, time_out: int, seen_buttons: set, depth: int
):
    """
    Recursively scan frames for cookie consent buttons and click them.

    Parameters:
    - site: Identifier for logging.
    - page: Playwright Page or Frame.page used to access frames
    - reject: Whether to perform rejection flow (may trigger a second step)
    - time_out: Timeout for Playwright inner_text
    - seen_buttons: Set used to avoid clicking the same button repeatedly
    - depth: Current recursion depth; prevents infinite recursion
    """
    # To prevent the crawler from taking way too long, we quit after 3 layers of accept buttons
    if depth >= 3:
        print(f"[WARN] Max recursion depth reached on {site}. Stopping cookie handler.")
        return

    page.wait_for_timeout(5000)
    items = reject_words + second_step if reject else COOKIE_CONSENT_PHRASES

    print(f"[DEBUG] Scanning page depth={depth} | total_frames={len(page.frames)}")

    for frame in page.frames:
        if frame.is_detached():
            print(f"[DEBUG] Skipping detached frame: {frame.url}")
            continue

        _process_frame(site, frame, items, reject, time_out, seen_buttons, depth)


def _process_frame(
    site: str,
    frame: Frame,
    items: list[str],
    reject: bool,
    time_out: int,
    seen_buttons: set,
    depth: int,
):
    """
    Inspect a single frame for buttons that match consent phrases and click them.

    Parameters:
    - site: Identifier for logging
    - frame: Playwright Frame to inspect
    - items: List of keywords/phrases used to match consent buttons
    - reject: Whether the handler is operating in reject mode
    - time_out: Timeout in milliseconds for inner_text operations
    - seen_buttons: Set tracking already-clicked buttons to avoid duplicates
    - depth: Current recursion depth passed to deeper calls when needed
    """

    try:
        buttons = frame.get_by_role("button")
        button_elements = buttons.all()

        if not button_elements:
            print(f"[DEBUG] No buttons found in frame: {frame.url}")
            return

        for button in button_elements:
            try:
                text = button.inner_text(timeout=time_out).strip().lower()

                # Skip very long or empty button text
                if not text or len(text) > 20:
                    continue

                clean_text = re.sub(r"[^\w\s]", "", text)
                button_id = (frame.url, clean_text)

                # To prevent clicking the same button multiple times, we keep track of which buttons we saw.
                if button_id in seen_buttons:
                    continue

                if any(word in clean_text for word in items):
                    print(
                        f"[INFO] Clicking cookie button on {site}: '{text}' in frame {frame.url}"
                    )
                    seen_buttons.add(button_id)
                    button.click(force=True)

                    if reject:
                        _handle_cookies_recursive(
                            site, frame.page, reject, time_out, seen_buttons, depth + 1
                        )

            except Exception as e:
                print(f"[WARN] Error processing button in frame {frame.url}: {e}")
                continue

    except Exception as e:
        print(f"[WARN] Frame processing error on {frame.url}: {e}")

def crawl_websites(sites: list, mode: str, scroll_time: float) -> None:
    """
    Main crawling loop that visits each site and performs the configured actions

    Parameters:
    - sites: List of site hostnames (without scheme) to visit
    - mode: One of 'accept', 'reject', or 'block' to control cookie handling and tracker blocking
    - scroll_time: Time budget (seconds) for scrolling operations

    For each site the function:
    - creates a new browser context with HAR and video recording enabled
    - optionally installs tracker blocking
    - navigates to the site
    - takes pre/post screenshots
    - handles cookie consents
    - attempts to scroll and
    - closes the context and renames the recorded video
    """
    with sync_playwright() as p:
        browser = p.firefox.launch(headless=(not debug))
        for site in sites:
            # record videos and HARs
            context = browser.new_context(
                record_video_dir=f"crawl_data_{mode}/",
                record_har_path=f"crawl_data_{mode}/{site}.har",
            )
            page = context.new_page()

            # block trackers
            if mode == "block":
                block_trackers(page)

            try:
                page.goto(f"https://{site}")
            except PlaywrightTimeoutError as e:
                print("[WARN]", e, "Closing context and continuing\n")
                context.close()
                continue

            # wait 10s + take screenshot
            page.wait_for_timeout(10000)
            make_screenshot(page, site, mode, "pre")

            handle_cookies(site, page, (mode == "reject"))

            # sleep for 5s + take screenshot
            page.wait_for_timeout(5000)
            make_screenshot(page, site, mode, "post")


            print("[INFO] Attempting to scroll to bottom")
            scroll_to_bottom_random(page, scroll_time=scroll_time)

            # wait 5s
            page.wait_for_timeout(5000)

            # close page/context
            print("[INFO] Closing the context")
            context.close()

            # Images can only be renamed afterwards
            rename_video(page, site, mode)
            # Sleep to give time to save the video properly.
            time.sleep(3)


def extract_sites(filepath: str) -> list:
    """
    Read a CSV file and extract the first column as a list of site hostnames

    Parameters:
    - filepath: Path to the CSV file. The first line is treated as a header and skipped

    Returns:
    - A list of site strings.
    """
    sites = []
    with open(filepath, mode="r", encoding="utf-8") as file:
        csv_reader = csv.reader(file)
        header = next(csv_reader)  # skip header row
        for row in csv_reader:
            sites.append(row[0])
    return sites


def handle_input(args: list):
    """
    Parse CLI-like arguments to determine mode and input filename

    Parameters:
    - args: List of arguments (typically sys.argv[1:])

    Returns:
    - mode: One of 'accept', 'reject', 'block' or None
    - filename: The path to CSV file or None
    - help_flag: True if help was requested
    """
    mode, filename = None, None
    if len(args) > 4 or "-h" in args:
        return mode, filename, ("-h" in args)

    for i in range(len(args) - 1):
        if args[i] == "-m":
            mode = args[i + 1] if args[i + 1] in ["accept", "reject", "block"] else None
        if args[i] == "-l":
            filename = args[i + 1]

    return mode, filename, False


def main(*args, **kwargs):
    """
    Entry point for the script. Parses arguments, validates input, reads the site list
    and starts the crawling process
    """
    args = sys.argv[1:]
    mode, filename, help_info = handle_input(args)
    if help_info:
        print(
            "-m flag sets the mode with the following accepted modes: \n\t- accept: accepts all cookies\n\t- reject: rejects all cookies\n\t- block: blocks all requests from and responses to a specified list of tracking sites.\n-l Specifies a CSV file to read a list of sites from. This csv file should have the FIRST column to be the websites\n-h flag gives this help menu"
        )
    if not mode or not filename:
        print("Usage: python <filename>.py -m <mode> -l <list_of_websites>.csv")
        return
    sites = extract_sites(filename)

    # crawl
    crawl_websites(sites, mode, 50.0)

if __name__ == "__main__":
    main()
