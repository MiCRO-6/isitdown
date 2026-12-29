import requests
import concurrent.futures
import random
import logging
import time
import pandas as pd
import socket
import dns.resolver
from openpyxl import load_workbook
from openpyxl.utils import get_column_letter
from openpyxl.styles import Alignment
from colorama import Fore, Style
import threading
import sys
from requests.exceptions import SSLError
import re
from datetime import datetime  # For expiration check

# ----------------- Configuration -----------------
EXPIRATION_DATE = datetime(2027,12, 1)  # Set the expiration date (YYYY, M, D)

# Configure logging
logging.basicConfig(filename="website_status.log", level=logging.INFO, format="%(asctime)s - %(message)s")

# List of realistic User-Agents to rotate
USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/119.0.0.0 Safari/537.36",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/118.0.0.0 Safari/537.36",
    "Mozilla/5.0 (iPhone; CPU iPhone OS 17_2 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.2 Mobile/15E148 Safari/604.1",
    "Mozilla/5.0 (iPad; CPU OS 16_4 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16_4 Mobile/15E148 Safari/604.1"
]

# Persistent session
session = requests.Session()
adapter = requests.adapters.HTTPAdapter(max_retries=3)
session.mount("https://", adapter)

# Global counters
total_up = 0
total_down = 0
total_blocked = 0
total_ssl_errors = 0
total_other_errors = 0
results = []
results_lock = threading.Lock()
scan_count = 0
last_request_time = 0
request_lock = threading.Lock()

# ----------------- Helpers -----------------
def reset_counters():
    global total_up, total_down, total_blocked, total_ssl_errors, total_other_errors, results, last_request_time
    total_up = total_down = total_blocked = total_ssl_errors = total_other_errors = 0
    results = []
    last_request_time = 0

def get_a_record(domain):
    try:
        return socket.gethostbyname(domain)
    except socket.gaierror:
        return "N/A"

def get_nameservers(domain):
    try:
        answers = dns.resolver.resolve(domain, "NS")
        return ", ".join(sorted([ns.to_text() for ns in answers]))
    except (dns.resolver.NoAnswer, dns.resolver.NXDOMAIN, dns.resolver.Timeout):
        parts = domain.split(".")
        if len(parts) >= 4:
            fallback_domain = ".".join(parts[-3:])
            try:
                answers = dns.resolver.resolve(fallback_domain, "NS")
                return ", ".join(sorted([ns.to_text() for ns in answers]))
            except:
                return "N/A"
        return "N/A"

def get_wp_theme(url):
    if not url.startswith("http"):
        url = "https://" + url
    try:
        response = session.get(url, timeout=10, headers={"User-Agent": random.choice(USER_AGENTS)})
        response.raise_for_status()
        match = re.search(r'/wp-content/themes/([^/]+)/', response.text)
        if match:
            theme_name = match.group(1)
            theme_url = f"{url}/wp-content/themes/{theme_name}/style.css"
            theme_response = session.get(theme_url, timeout=10, headers={"User-Agent": random.choice(USER_AGENTS)})
            if theme_response.status_code == 200:
                theme_info_match = re.search(r'Theme Name:\s*(.+)', theme_response.text)
                if theme_info_match:
                    theme_name = theme_info_match.group(1).strip()
            return f"{theme_name}", theme_url
        else:
            return "No WP Theme", "N/A"
    except:
        return "Error Detecting", "N/A"

# ----------------- Banner -----------------
print("\n" + "="*80)
print(Fore.RED + """
       ██╗███████╗    ██╗████████╗    ██████╗  ██████╗ ██╗    ██╗███╗   ██╗
       ██║██╔════╝    ██║╚══██╔══╝    ██╔══██╗██╔═══██╗██║    ██║████╗  ██║
       ██║███████╗    ██║   ██║       ██║  ██║██║   ██║██║ █╗ ██║██╔██╗ ██║
       ██║╚════██║    ██║   ██║       ██║  ██║██║   ██║██║███╗██║██║╚██╗██║
       ██║███████║    ██║   ██║       ██████╔╝╚██████╔╝╚███╔███╔╝██║ ╚████║
       ╚═╝╚══════╝    ╚═╝   ╚═╝       ╚═════╝  ╚═════╝  ╚══╝╚══╝ ╚═╝  ╚═══╝ v5.3
""" + Style.RESET_ALL)
print(Fore.YELLOW + "                    Is it Down Website Status Checker Tool" + Style.RESET_ALL)
print(Fore.RED + "                        Use for official purposes only!" + Style.RESET_ALL)
print("="*80)

# ----------------- Get IP (Multiple Providers Fallback) -----------------
def get_public_ip():
    providers = [
#       "https://api.ipify.org?format=json",
        "https://sbajo.app/",
        "https://ifconfig.me/all.json",
        "https://ipinfo.io/json",
        "https://checkip.amazonaws.com/"
    ]
    for url in providers:
        try:
            response = requests.get(url, timeout=5)
            if response.status_code != 200:
                continue
            if "application/json" in response.headers.get("Content-Type", ""):
                data = response.json()
                for key in ["ip", "Your IPv4 (Direct)", "ip_address"]:
                    if key in data:
                        return data[key]
            else:
                ip = response.text.strip()
                if ip:
                    return ip
        except Exception:
            continue
    return "Unknown"

ip_address = get_public_ip()

# ----------------- Allowed IPs -----------------
ALLOWED_IPS = [
    "xxx.xx.xxx.xxx", #Add the allowed IPs here
]

ip_allowed = ip_address in ALLOWED_IPS
current_date = datetime.now()

# ----------------- IP & Expiration Check -----------------
if not ip_allowed or current_date > EXPIRATION_DATE:
    print("\n" + Fore.RED + "="*70 + Style.RESET_ALL)
    if not ip_allowed:
        print(f"⛔ {Fore.RED}Access Denied!{Style.RESET_ALL}")
        print(f"⚠️  Your current IP {Fore.GREEN}{ip_address}{Fore.RED} is NOT allowed.{Style.RESET_ALL}")
        print(f"✅ Use the VPN allowed by the {Fore.GREEN}GWHS Team.{Style.RESET_ALL}")
    if current_date > EXPIRATION_DATE:
        print(f"⛔ This version of the script has {Fore.RED}expired on {EXPIRATION_DATE.strftime('%Y-%m-%d')}.{Style.RESET_ALL}")
        print(f"⚠️  Please contact {Fore.RED}MiCRO{Style.RESET_ALL} to update to the latest version.")
    print(Fore.RED + "="*70 + Style.RESET_ALL + "\n")
    time.sleep(5)
    sys.exit(1)

color = Fore.GREEN if ip_allowed else Fore.RED
print(Fore.YELLOW + "                           YOUR IP IS: " + color + ip_address + Style.RESET_ALL)
print("="*80)

# ----------------- Input Delay -----------------
while True:
    try:
        print("")
        print("----------------------------------------------------------------------")
        delay_time = float(input(f"{Fore.GREEN}Enter the delay time in seconds {Fore.RED}(ideal range: 0 to 5 seconds){Fore.GREEN}: {Style.RESET_ALL}").strip())
        if 0 <= delay_time <= 5:
            break
        print(f"{Fore.RED}❌ Please enter a value between 0 and 5.{Style.RESET_ALL}")
    except ValueError:
        print(f"{Fore.RED}❌ Invalid input. Enter a number between 0 and 5.{Style.RESET_ALL}")

display_info = input(f"{Fore.GREEN}What information do you want to display? {Fore.RED}(A/NS/Both/None){Fore.GREEN}: {Style.RESET_ALL}").strip().lower()
print("")

# ----------------- Website Check Functions -----------------
def check_website(url):
    global total_up, total_down, total_blocked, total_ssl_errors, total_other_errors, last_request_time
    with request_lock:
        elapsed_time = time.perf_counter() - last_request_time
        time.sleep(max(0, delay_time - elapsed_time))
        last_request_time = time.perf_counter()

    headers = {"User-Agent": random.choice(USER_AGENTS)}
    if not url.startswith(("http://", "https://")):
        url = "https://" + url

    domain = url.replace("https://", "").replace("http://", "").split("/")[0]
    a_record = get_a_record(domain)
    nameservers = get_nameservers(domain)
    wp_theme, wp_theme_url = get_wp_theme(url)

    color, icon, error_cause, status_msg = Style.RESET_ALL, "❌", "", "Unknown"

    try:
        response = session.get(url, headers=headers, timeout=10)
        if response.status_code == 403:
            status_msg, error_cause, color, icon = "BLOCKED (403 Forbidden)", "403 Forbidden", Fore.RED, "🛑"
            total_blocked += 1
        elif response.status_code == 500:
            status_msg, error_cause, color = "DOWN (500 Internal Server Error)", "500 Internal Server Error", Fore.LIGHTBLUE_EX
            total_down += 1
        elif response.status_code == 200:
            status_msg, color, icon = "UP", Fore.GREEN, "✅"
            total_up += 1
        else:
            status_msg, error_cause, color = f"ERROR {response.status_code}", f"Error {response.status_code}", Fore.MAGENTA
            total_other_errors += 1
    except SSLError:
        status_msg, error_cause, color, icon = "SSL Error", "SSL Certificate Issue", Fore.YELLOW, "⚠️"
        total_ssl_errors += 1
    except requests.ConnectionError:
        status_msg, error_cause, color = "DOWN / Unreachable", "Unreachable", Fore.LIGHTBLUE_EX
        total_down += 1
    except requests.Timeout:
        status_msg, error_cause, color = "Timeout Error", "Timeout", Fore.MAGENTA
        total_other_errors += 1
    except requests.RequestException as e:
        status_msg, error_cause, color = "Request Error", str(e), Fore.MAGENTA
        total_other_errors += 1

    info_map = {
        "a": f"[A Record: {a_record}]",
        "ns": f"[Nameservers: {nameservers}]",
        "both": f"[A Record: {a_record} | Nameservers: {nameservers}]",
        "none": ""
    }

    print(color + f"{icon} {url.ljust(45)} --> {status_msg}    {info_map.get(display_info, '')}" + Style.RESET_ALL)
    logging.info(f"{url} - {status_msg} - {info_map.get(display_info, '')} - WP Theme: {wp_theme}")

    if ip_allowed:
        with results_lock:
            results.append({
                "ID": len(results) + 1,
                "Domain": url,
                "Status": status_msg,
                "Error Cause": error_cause,
                "A Record": a_record,
                "Nameservers": nameservers,
                "WP Theme": wp_theme,
                "Theme URL": wp_theme_url
            })

# ----------------- Domain Input & Excel Export Functions -----------------
def get_domains():
    while True:
        filename = input(f"{Fore.GREEN}Enter the file name {Fore.RED}(e.g., domains.txt){Fore.GREEN}: {Style.RESET_ALL}").strip()
        try:
            with open(filename, "r") as file:
                return [line.strip() for line in file if line.strip()]
        except FileNotFoundError:
            print(f"{Fore.RED}❌ File not found. Try again.{Style.RESET_ALL}")

def export_to_excel():
    global results, total_up, total_down, total_blocked, total_ssl_errors, total_other_errors, scan_count
    if not ip_allowed:
        print(f"\n{Fore.RED}⚠️ Export disabled because your IP is not allowed.{Style.RESET_ALL}\n")
        return

    df = pd.DataFrame(results, columns=["ID", "Domain", "Status", "Error Cause", "A Record", "Nameservers", "WP Theme", "Theme URL"])
    summary_df = pd.DataFrame({
        "Category": ["Total UP", "Total BLOCKED (403)", "Total DOWN / Unreachable", "Total SSL Errors", "Total Other Errors"],
        "Count": [total_up, total_blocked, total_down, total_ssl_errors, total_other_errors]
    })

    scan_count += 1
    file_name = f"scan_{scan_count}.xlsx"

    with pd.ExcelWriter(file_name, engine="openpyxl") as writer:
        df.to_excel(writer, sheet_name="Website Status", index=False)
        summary_df.to_excel(writer, sheet_name="Summary", index=False)
        for sheet_name in writer.sheets:
            worksheet = writer.sheets[sheet_name]
            for col in worksheet.columns:
                try:
                    max_length = max((len(str(cell.value)) if cell.value else 0) for cell in col) + 2
                    col_letter = col[0].column_letter
                    worksheet.column_dimensions[col_letter].width = max_length
                except Exception:
                    pass
    print(f"\n✅ {Fore.YELLOW}Results saved to {Fore.RED}{file_name}{Style.RESET_ALL}")

# ----------------- Main Loop -----------------
if __name__ == "__main__":
    while True:
        reset_counters()
        websites = get_domains()
        if websites:
            print(Fore.LIGHTBLUE_EX + f"\n🔍 Checking {len(websites)} websites...\n")
            with concurrent.futures.ThreadPoolExecutor(max_workers=10) as executor:
                executor.map(check_website, websites)

            print("\nFinal Summary (this scan only)\n")
            print(Fore.GREEN + f"UP: {total_up}" + Style.RESET_ALL)
            print(Fore.RED + f"Blocked (403): {total_blocked}" + Style.RESET_ALL)
            print(Fore.LIGHTBLUE_EX + f"Down / Unreachable: {total_down}" + Style.RESET_ALL)
            print(Fore.YELLOW + f"SSL Errors: {total_ssl_errors}" + Style.RESET_ALL)
            print(Fore.MAGENTA + f"Other Errors: {total_other_errors}" + Fore.RED)

            try:
                save_file = input(f"\n{Fore.YELLOW}Do you want to save the results to an Excel file? {Fore.RED}(yes/y/no){Fore.YELLOW}: {Style.RESET_ALL}").strip().lower()
                if save_file in ["yes", "y"]:
                    export_to_excel()
                scan_again = input(f"\n{Fore.CYAN}Do you want to scan again? {Fore.RED}(yes/y/no){Fore.CYAN}: {Style.RESET_ALL}").strip().lower()
                if scan_again not in ["yes", "y"]:
                    print(f"\n{Fore.GREEN}✅ Thank you for using the program. Goodbye! {Style.RESET_ALL}\n")
                    sys.exit(0)
            except KeyboardInterrupt:
                print(f"\n{Fore.RED}⚠ Process interrupted by user. Exiting gracefully...{Style.RESET_ALL}\n")
                sys.exit(1)
            except Exception as e:
                print(f"\n{Fore.RED}❌ An unexpected error occurred: {e}{Style.RESET_ALL}\n")
