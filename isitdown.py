
import requests
import concurrent.futures
import random
import logging
import time
import pandas as pd
import dns.resolver
from colorama import Fore, Style
import threading
import sys
import re
from datetime import datetime
from requests.adapters import HTTPAdapter
from requests.exceptions import SSLError
from urllib3.util.retry import Retry

# ----------------- Configuration -----------------

EXPIRATION_DATE = datetime(2027, 12, 1) #Expiration date for the script (YYYY, MM, DD)

logging.basicConfig(
    filename="website_status.log",
    level=logging.INFO,
    format="%(asctime)s - %(message)s"
)

USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/119.0.0.0 Safari/537.36",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/118.0.0.0 Safari/537.36",
    "Mozilla/5.0 (iPhone; CPU iPhone OS 17_2 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.2 Mobile/15E148 Safari/604.1",
    "Mozilla/5.0 (iPad; CPU OS 16_4 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16_4 Mobile/15E148 Safari/604.1"
]

ALLOWED_IPS = [
    "xxx.xx.xxx.xxx", #Add the allowed IPs here
    "xxx.xx.xxx.x",
]

MAX_WORKERS = 10

# Network timeouts
DNS_TIMEOUT = 2
DNS_LIFETIME = 4

HTTP_CONNECT_TIMEOUT = 5
HTTP_READ_TIMEOUT = 8

# Thread-local HTTP sessions
thread_local = threading.local()

# Global counters
total_up = 0
total_down = 0
total_blocked = 0
total_ssl_errors = 0
total_other_errors = 0

results = []
worker_errors = []

results_lock = threading.Lock()
counter_lock = threading.Lock()
print_lock = threading.Lock()
request_lock = threading.Lock()
worker_error_lock = threading.Lock()

last_request_time = 0
scan_count = 0


# ----------------- HTTP Session -----------------

def get_session():
    """
    Creates one requests.Session per worker thread.
    Disables automatic retries so requests cannot spend
    excessive time retrying an unreachable website.
    """

    if not hasattr(thread_local, "session"):
        session = requests.Session()

        retry_strategy = Retry(
            total=0,
            connect=0,
            read=0,
            redirect=0
        )

        adapter = HTTPAdapter(
            max_retries=retry_strategy,
            pool_connections=20,
            pool_maxsize=20
        )

        session.mount("http://", adapter)
        session.mount("https://", adapter)

        thread_local.session = session

    return thread_local.session


# ----------------- Counter Management -----------------

def reset_counters():
    global total_up
    global total_down
    global total_blocked
    global total_ssl_errors
    global total_other_errors
    global results
    global worker_errors
    global last_request_time

    with counter_lock:
        total_up = 0
        total_down = 0
        total_blocked = 0
        total_ssl_errors = 0
        total_other_errors = 0

    with results_lock:
        results = []

    with worker_error_lock:
        worker_errors = []

    last_request_time = 0


def update_counter(category):
    global total_up
    global total_down
    global total_blocked
    global total_ssl_errors
    global total_other_errors

    with counter_lock:
        if category == "up":
            total_up += 1
        elif category == "down":
            total_down += 1
        elif category == "blocked":
            total_blocked += 1
        elif category == "ssl":
            total_ssl_errors += 1
        elif category == "other":
            total_other_errors += 1


# ----------------- DNS Functions -----------------

def create_dns_resolver():
    """
    Creates a DNS resolver with explicit timeout settings.
    """

    resolver = dns.resolver.Resolver(configure=True)
    resolver.timeout = DNS_TIMEOUT
    resolver.lifetime = DNS_LIFETIME
    resolver.retry_servfail = False
    resolver.use_search_by_default = False

    return resolver


def get_a_record(domain):
    """
    Resolves A records using dnspython instead of
    socket.gethostbyname(), which has no direct timeout.
    """

    try:
        resolver = create_dns_resolver()

        answers = resolver.resolve(
            domain,
            "A",
            lifetime=DNS_LIFETIME
        )

        addresses = sorted(set(
            answer.to_text() for answer in answers
        ))

        return ", ".join(addresses) if addresses else "N/A"

    except Exception as e:
        logging.warning(
            f"DNS A record lookup failed for {domain}: {e}"
        )
        return "N/A"


def get_nameservers(domain):
    """
    Retrieves nameservers with bounded DNS lookup time.
    Retains the original parent-domain fallback behavior.
    """

    resolver = create_dns_resolver()

    try:
        answers = resolver.resolve(
            domain,
            "NS",
            lifetime=DNS_LIFETIME
        )

        return ", ".join(sorted(
            answer.to_text() for answer in answers
        ))

    except Exception as e:
        logging.warning(
            f"DNS NS lookup failed for {domain}: {e}"
        )

        parts = domain.split(".")

        if len(parts) >= 4:
            fallback_domain = ".".join(parts[-3:])

            try:
                answers = resolver.resolve(
                    fallback_domain,
                    "NS",
                    lifetime=DNS_LIFETIME
                )

                return ", ".join(sorted(
                    answer.to_text() for answer in answers
                ))

            except Exception as fallback_error:
                logging.warning(
                    f"Fallback NS lookup failed for "
                    f"{fallback_domain}: {fallback_error}"
                )

        return "N/A"


# ----------------- WordPress Theme Detection -----------------

def get_wp_theme(url):
    """
    Performs WordPress theme detection using bounded HTTP requests.
    Theme detection failure will not stop the website scan.
    """

    session = get_session()

    if not url.startswith(("http://", "https://")):
        url = "https://" + url

    try:
        response = session.get(
            url,
            timeout=(HTTP_CONNECT_TIMEOUT, HTTP_READ_TIMEOUT),
            headers={
                "User-Agent": random.choice(USER_AGENTS)
            }
        )

        response.raise_for_status()

        match = re.search(
            r'/wp-content/themes/([^/]+)/',
            response.text
        )

        if not match:
            return "No WP Theme", "N/A"

        theme_slug = match.group(1)

        base_url = url.rstrip("/")
        theme_url = (
            f"{base_url}/wp-content/themes/"
            f"{theme_slug}/style.css"
        )

        try:
            theme_response = session.get(
                theme_url,
                timeout=(HTTP_CONNECT_TIMEOUT, HTTP_READ_TIMEOUT),
                headers={
                    "User-Agent": random.choice(USER_AGENTS)
                }
            )

            if theme_response.status_code == 200:
                theme_info_match = re.search(
                    r'Theme Name:\s*(.+)',
                    theme_response.text
                )

                if theme_info_match:
                    theme_slug = theme_info_match.group(1).strip()

        except requests.RequestException as e:
            logging.warning(
                f"Theme stylesheet request failed for "
                f"{url}: {e}"
            )

        return theme_slug, theme_url

    except Exception as e:
        logging.warning(
            f"WordPress theme detection failed for {url}: {e}"
        )

        return "Error Detecting", "N/A"


# ----------------- Banner -----------------

print("\n" + "=" * 80)

print(Fore.RED + """
       ██╗███████╗    ██╗████████╗    ██████╗  ██████╗ ██╗    ██╗███╗   ██╗
       ██║██╔════╝    ██║╚══██╔══╝    ██╔══██╗██╔═══██╗██║    ██║████╗  ██║
       ██║███████╗    ██║   ██║       ██║  ██║██║   ██║██║ █╗ ██║██╔██╗ ██║
       ██║╚══███╔╝    ██║   ██║       ██║  ██║██║   ██║██║███╗██║██║╚██╗██║
       ██║███████║    ██║   ██║       ██████╔╝╚██████╔╝╚███╔███╔╝██║ ╚████║
       ╚═╝╚══════╝    ╚═╝   ╚═╝       ╚═════╝  ╚═════╝  ╚══╝╚══╝ ╚═╝  ╚═══╝ v5.4
""" + Style.RESET_ALL)

print(
    Fore.YELLOW +
    "                    Is it Down Website Status Checker Tool" +
    Style.RESET_ALL
)

print(
    Fore.RED +
    "                        Use for official purposes only!" +
    Style.RESET_ALL
)

print("=" * 80)


# ----------------- Get Public IP -----------------

def get_public_ip():

    providers = [
        "https://sbajo.app/",
        "https://ifconfig.me/all.json",
        "https://ipinfo.io/json",
        "https://checkip.amazonaws.com/"
    ]

    for url in providers:

        try:
            response = requests.get(
                url,
                timeout=(3, 5)
            )

            if response.status_code != 200:
                continue

            if "application/json" in response.headers.get(
                "Content-Type", ""
            ):

                data = response.json()

                for key in [
                    "ip",
                    "Your IPv4 (Direct)",
                    "ip_address"
                ]:

                    if key in data:
                        return str(data[key]).strip()

            else:
                ip = response.text.strip()

                if ip:
                    return ip

        except Exception:
            continue

    return "Unknown"


ip_address = get_public_ip()

# ----------------- IP & Expiration Check -----------------

ip_allowed = ip_address in ALLOWED_IPS
current_date = datetime.now()

if not ip_allowed or current_date > EXPIRATION_DATE:

    print("\n" + Fore.RED + "=" * 70 + Style.RESET_ALL)

    if not ip_allowed:

        print(
            f"⛔ {Fore.RED}Access Denied!{Style.RESET_ALL}"
        )

        print(
            f"⚠️  Your current IP {Fore.GREEN}{ip_address}"
            f"{Fore.RED} is NOT allowed.{Style.RESET_ALL}"
        )

        print(
            f"✅ Use the VPN allowed by the "
            f"{Fore.GREEN}GWHS Team.{Style.RESET_ALL}"
        )

    if current_date > EXPIRATION_DATE:

        print(
            f"⛔ This version of the script has "
            f"{Fore.RED}expired on "
            f"{EXPIRATION_DATE.strftime('%Y-%m-%d')}."
            f"{Style.RESET_ALL}"
        )

        print(
            f"⚠️  Please contact {Fore.RED}MiCRO"
            f"{Style.RESET_ALL} to update to the latest version."
        )

    print(Fore.RED + "=" * 70 + Style.RESET_ALL + "\n")

    time.sleep(5)
    sys.exit(1)


color = Fore.GREEN if ip_allowed else Fore.RED

print(
    Fore.YELLOW +
    "                           YOUR IP IS: " +
    color +
    ip_address +
    Style.RESET_ALL
)

print("=" * 80)


# ----------------- Input Delay -----------------

while True:

    try:

        print("")
        print("-" * 70)

        delay_time = float(
            input(
                f"{Fore.GREEN}Enter the delay time in seconds "
                f"{Fore.RED}(ideal range: 0 to 5 seconds)"
                f"{Fore.GREEN}: {Style.RESET_ALL}"
            ).strip()
        )

        if 0 <= delay_time <= 5:
            break

        print(
            f"{Fore.RED}❌ Please enter a value between 0 and 5."
            f"{Style.RESET_ALL}"
        )

    except ValueError:

        print(
            f"{Fore.RED}❌ Invalid input. Enter a number "
            f"between 0 and 5.{Style.RESET_ALL}"
        )


display_info = input(
    f"{Fore.GREEN}What information do you want to display? "
    f"{Fore.RED}(A/NS/Both/None)"
    f"{Fore.GREEN}: {Style.RESET_ALL}"
).strip().lower()

print("")


# ----------------- Website Check Function -----------------

def check_website(url):

    global last_request_time

    # Preserve the original request delay behavior.
    with request_lock:

        elapsed_time = (
            time.perf_counter() - last_request_time
        )

        time.sleep(
            max(0, delay_time - elapsed_time)
        )

        last_request_time = time.perf_counter()

    session = get_session()

    headers = {
        "User-Agent": random.choice(USER_AGENTS)
    }

    url = url.strip()

    if not url.startswith(("http://", "https://")):
        url = "https://" + url

    domain = (
        url.replace("https://", "")
        .replace("http://", "")
        .split("/")[0]
        .split(":")[0]
    )

    # DNS lookups now have explicit timeouts.
    a_record = get_a_record(domain)
    nameservers = get_nameservers(domain)

    # Theme detection also uses bounded HTTP requests.
    wp_theme, wp_theme_url = get_wp_theme(url)

    color = Style.RESET_ALL
    icon = "❌"
    error_cause = ""
    status_msg = "Unknown"
    category = "other"

    try:

        response = session.get(
            url,
            headers=headers,
            timeout=(
                HTTP_CONNECT_TIMEOUT,
                HTTP_READ_TIMEOUT
            )
        )

        if response.status_code == 403:

            status_msg = "BLOCKED (403 Forbidden)"
            error_cause = "403 Forbidden"
            color = Fore.RED
            icon = "🛑"
            category = "blocked"

        elif response.status_code == 500:

            status_msg = "DOWN (500 Internal Server Error)"
            error_cause = "500 Internal Server Error"
            color = Fore.LIGHTBLUE_EX
            category = "down"

        elif response.status_code == 200:

            status_msg = "UP"
            color = Fore.GREEN
            icon = "✅"
            category = "up"

        else:

            status_msg = f"ERROR {response.status_code}"
            error_cause = f"Error {response.status_code}"
            color = Fore.MAGENTA
            category = "other"

    except SSLError:

        status_msg = "SSL Error"
        error_cause = "SSL Certificate Issue"
        color = Fore.YELLOW
        icon = "⚠️"
        category = "ssl"

    except requests.ConnectionError:

        status_msg = "DOWN / Unreachable"
        error_cause = "Unreachable"
        color = Fore.LIGHTBLUE_EX
        category = "down"

    except requests.Timeout:

        status_msg = "Timeout Error"
        error_cause = "Timeout"
        color = Fore.MAGENTA
        category = "other"

    except requests.RequestException as e:

        status_msg = "Request Error"
        error_cause = str(e)
        color = Fore.MAGENTA
        category = "other"

    except Exception as e:

        status_msg = "Request Error"
        error_cause = str(e)
        color = Fore.MAGENTA
        category = "other"

        logging.exception(
            f"Unexpected website-check error for {url}"
        )

    update_counter(category)

    info_map = {
        "a": f"[A Record: {a_record}]",
        "ns": f"[Nameservers: {nameservers}]",
        "both": (
            f"[A Record: {a_record} | "
            f"Nameservers: {nameservers}]"
        ),
        "none": ""
    }

    info = info_map.get(display_info, "")

    # Keep the original v5.3 output format.
    with print_lock:

        print(
            color +
            f"{icon} {url.ljust(45)} --> "
            f"{status_msg}    {info}" +
            Style.RESET_ALL
        )

    logging.info(
        f"{url} - {status_msg} - {info} - WP Theme: {wp_theme}"
    )

    if ip_allowed:

        with results_lock:

            results.append({
                "ID": 0,
                "Domain": url,
                "Status": status_msg,
                "Error Cause": error_cause,
                "A Record": a_record,
                "Nameservers": nameservers,
                "WP Theme": wp_theme,
                "Theme URL": wp_theme_url
            })


# ----------------- Worker Error Handling -----------------

def safe_check_website(url):

    try:
        check_website(url)

    except Exception as e:

        message = f"{url}: {type(e).__name__}: {e}"

        with worker_error_lock:
            worker_errors.append(message)

        logging.exception(
            f"Unexpected worker error for {url}"
        )


# ----------------- Domain Input -----------------

def get_domains():

    while True:

        filename = input(
            f"{Fore.GREEN}Enter the file name "
            f"{Fore.RED}(e.g., domains.txt)"
            f"{Fore.GREEN}: {Style.RESET_ALL}"
        ).strip()

        try:

            with open(
                filename,
                "r",
                encoding="utf-8-sig"
            ) as file:

                websites = [
                    line.strip()
                    for line in file
                    if line.strip()
                ]

                return websites

        except FileNotFoundError:

            print(
                f"{Fore.RED}❌ File not found. Try again."
                f"{Style.RESET_ALL}"
            )

        except Exception as e:

            print(
                f"{Fore.RED}❌ Unable to read file: {e}"
                f"{Style.RESET_ALL}"
            )


# ----------------- Excel Export -----------------

def export_to_excel():

    global scan_count

    if not ip_allowed:

        print(
            f"\n{Fore.RED}⚠️ Export disabled because "
            f"your IP is not allowed.{Style.RESET_ALL}\n"
        )

        return

    with results_lock:

        export_results = [
            row.copy() for row in results
        ]

    # Assign IDs in completion-independent order.
    for index, row in enumerate(export_results, start=1):
        row["ID"] = index

    df = pd.DataFrame(
        export_results,
        columns=[
            "ID",
            "Domain",
            "Status",
            "Error Cause",
            "A Record",
            "Nameservers",
            "WP Theme",
            "Theme URL"
        ]
    )

    with counter_lock:

        summary_df = pd.DataFrame({
            "Category": [
                "Total UP",
                "Total BLOCKED (403)",
                "Total DOWN / Unreachable",
                "Total SSL Errors",
                "Total Other Errors"
            ],
            "Count": [
                total_up,
                total_blocked,
                total_down,
                total_ssl_errors,
                total_other_errors
            ]
        })

    scan_count += 1

    file_name = f"scan_{scan_count}.xlsx"

    with pd.ExcelWriter(
        file_name,
        engine="openpyxl"
    ) as writer:

        df.to_excel(
            writer,
            sheet_name="Website Status",
            index=False
        )

        summary_df.to_excel(
            writer,
            sheet_name="Summary",
            index=False
        )

        for sheet_name in writer.sheets:

            worksheet = writer.sheets[sheet_name]

            for column in worksheet.columns:

                try:

                    max_length = max(
                        (
                            len(str(cell.value))
                            if cell.value else 0
                        )
                        for cell in column
                    ) + 2

                    col_letter = column[0].column_letter

                    worksheet.column_dimensions[
                        col_letter
                    ].width = max_length

                except Exception:
                    pass

    print(
        f"\n✅ {Fore.YELLOW}Results saved to "
        f"{Fore.RED}{file_name}{Style.RESET_ALL}"
    )


# ----------------- Main Loop -----------------

if __name__ == "__main__":

    while True:

        reset_counters()

        websites = get_domains()

        if websites:

            print(
                Fore.LIGHTBLUE_EX +
                f"\n🔍 Checking {len(websites)} websites...\n"
            )

            # Submit every website and collect every worker result.
            with concurrent.futures.ThreadPoolExecutor(
                max_workers=MAX_WORKERS
            ) as executor:

                futures = [
                    executor.submit(
                        safe_check_website,
                        website
                    )
                    for website in websites
                ]

                for future in concurrent.futures.as_completed(
                    futures
                ):

                    # safe_check_website handles exceptions,
                    # but this protects the main loop as well.
                    try:
                        future.result()

                    except Exception as e:

                        with worker_error_lock:
                            worker_errors.append(
                                f"Worker failure: {e}"
                            )

            # ----------------- Final Summary -----------------

            print("\nFinal Summary (this scan only)\n")

            with counter_lock:

                print(
                    Fore.GREEN +
                    f"UP: {total_up}" +
                    Style.RESET_ALL
                )

                print(
                    Fore.RED +
                    f"Blocked (403): {total_blocked}" +
                    Style.RESET_ALL
                )

                print(
                    Fore.LIGHTBLUE_EX +
                    f"Down / Unreachable: {total_down}" +
                    Style.RESET_ALL
                )

                print(
                    Fore.YELLOW +
                    f"SSL Errors: {total_ssl_errors}" +
                    Style.RESET_ALL
                )

                print(
                    Fore.MAGENTA +
                    f"Other Errors: {total_other_errors}" +
                    Style.RESET_ALL
                )

            # Unexpected errors appear only after the summary.
            with worker_error_lock:

                if worker_errors:

                    print(
                        f"\n{Fore.RED}"
                        f"Unexpected worker errors: "
                        f"{len(worker_errors)}"
                        f"{Style.RESET_ALL}"
                    )

                    for error in worker_errors:
                        print(
                            f"{Fore.RED}{error}{Style.RESET_ALL}"
                        )

            # ----------------- Save / Scan Again -----------------

            try:

                save_file = input(
                    f"\n{Fore.YELLOW}Do you want to save "
                    f"the results to an Excel file? "
                    f"{Fore.RED}(yes/y/no)"
                    f"{Fore.YELLOW}: {Style.RESET_ALL}"
                ).strip().lower()

                if save_file in ["yes", "y"]:
                    export_to_excel()

                scan_again = input(
                    f"\n{Fore.CYAN}Do you want to scan again? "
                    f"{Fore.RED}(yes/y/no)"
                    f"{Fore.CYAN}: {Style.RESET_ALL}"
                ).strip().lower()

                if scan_again not in ["yes", "y"]:

                    print(
                        f"\n{Fore.GREEN}✅ Thank you for "
                        f"using the program. Goodbye! "
                        f"{Style.RESET_ALL}\n"
                    )

                    sys.exit(0)

            except KeyboardInterrupt:

                print(
                    f"\n{Fore.RED}⚠ Process interrupted by "
                    f"user. Exiting gracefully..."
                    f"{Style.RESET_ALL}\n"
                )

                sys.exit(1)

            except Exception as e:

                print(
                    f"\n{Fore.RED}❌ An unexpected error "
                    f"occurred: {e}{Style.RESET_ALL}\n"
                )
