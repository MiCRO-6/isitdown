
# Is It Down?

A Python-based website status checker designed to monitor website availability, DNS records, HTTP responses, and connectivity issues.

The tool checks multiple websites, identifies their availability status, and generates Excel reports containing the scan results.

## Features

- Website availability monitoring
- DNS A record lookup
- Nameserver (NS) lookup
- HTTP response checking
- Detection of blocked websites (403)
- SSL error detection
- WordPress theme detection
- Multithreaded website scanning
- Excel report generation
- Colored console output
- Scan summary and error reporting

## Requirements

- Python 3.9 or later
- pip (Python package installer)

## Installation

### 1. Clone the repository

```bash
git clone https://github.com/MiCRO-6/isitdown.git
```

### 2. Navigate to the project directory

```bash
cd isitdown
```

### 3. Create a virtual environment (Recommended)

**Windows (PowerShell):**

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
```

**Windows (Command Prompt):**

```cmd
python -m venv venv
venv\Scripts\activate
```

**Linux/macOS:**

```bash
python3 -m venv venv
source venv/bin/activate
```

### 4. Install the required dependencies

```bash
pip install -r requirements.txt
```

## Running the Application

Run the Python script from the project directory:

```bash
python your_script_filename.py
```

Replace `your_script_filename.py` with the actual Python filename included in the repository.

## Dependencies

The project uses the following Python packages:

| Package | Description |
|---|---|
| requests | Handles HTTP requests and website connectivity checks |
| dnspython | Performs DNS and nameserver lookups |
| pandas | Processes scan results and prepares reports |
| openpyxl | Generates Excel reports |
| colorama | Provides colored console output |
| urllib3 | Handles HTTP connection and retry configuration |

## Updating Dependencies

To upgrade the installed dependencies:

```bash
pip install --upgrade -r requirements.txt
```

## Deactivating the Virtual Environment

When finished, deactivate the virtual environment:

```bash
deactivate
```

## Repository

GitHub: https://github.com/MiCRO-6/isitdown

## Changelog

### [v5.4] - 2026-12-29

#### Added
- Added explicit DNS lookup timeouts for A and NS record queries.
- Added thread-local HTTP sessions for individual worker threads.
- Added exception tracking for unexpected worker errors.
- Added thread-safe handling for scan counters, results, console output, and request delays.
- Added improved task completion handling using `submit()` and `as_completed()`.

#### Fixed
- Fixed potential scanning hangs caused by DNS lookup delays.
- Fixed HTTP requests without sufficiently controlled connection and read timeouts.
- Fixed shared HTTP session usage across multiple worker threads.
- Fixed incomplete retrieval and handling of worker exceptions.
- Fixed potential inconsistencies in concurrent scan result collection.

#### Changed
- Replaced `ThreadPoolExecutor.map()` with `submit()` and `as_completed()`.
- Configured DNS timeout to 2 seconds and DNS lifetime to 4 seconds.
- Set HTTP connection timeout to 5 seconds and read timeout to 8 seconds.
- Disabled automatic HTTP retries.
- Maintained the existing v5.3 console output format and final scan summary.
- Renamed the main Python script from `isitdown-v5.3.py` to `isitdown.py`.

#### Maintained
- Website availability checking.
- DNS A record and nameserver lookup.
- HTTP response checking.
- Blocked (403), SSL, and other error detection.
- WordPress theme detection.
- Colored console output.
- Excel report generation.
- Scan-again functionality.