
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

