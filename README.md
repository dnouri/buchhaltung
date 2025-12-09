# Buchhaltung 📚

[![CI](https://github.com/dnouri/buchhaltung/actions/workflows/ci.yml/badge.svg)](https://github.com/dnouri/buchhaltung/actions/workflows/ci.yml)
[![Coverage](https://github.com/dnouri/buchhaltung/raw/python-coverage-comment-action-data/badge.svg)](https://github.com/dnouri/buchhaltung/tree/python-coverage-comment-action-data)
[![Lint](https://github.com/dnouri/buchhaltung/actions/workflows/lint.yml/badge.svg)](https://github.com/dnouri/buchhaltung/actions/workflows/lint.yml)
[![Python 3.13+](https://img.shields.io/badge/python-3.13+-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)

A CLI tool for automated invoice gathering from Gmail. Scans your inbox for invoice emails, labels them, downloads PDFs (or converts HTML to PDF), and organizes them into quarterly folders for easy bookkeeping.

## Features

- 🔍 **Smart email scanning** - Configurable Gmail queries to find invoices
- 🏷️ **Interactive labeling** - Review and label emails as business invoices
- 📥 **Automated downloads** - Download PDF attachments with sensible filenames
- 🔄 **HTML to PDF** - Converts HTML-only invoices (like Apple) to PDF
- 📁 **Quarterly organization** - Auto-sorts into `2025-q1/`, `2025-q2/` folders
- 🧠 **Smart vendor detection** - Extracts vendor names without hardcoded patterns
- ⚙️ **Configurable** - TOML-based config with optional vendor overrides

## Installation

```bash
# Clone the repository
git clone https://github.com/yourusername/buchhaltung.git
cd buchhaltung

# Install with uv (recommended)
uv sync

# Or with pip
pip install -e .
```

### Prerequisites

- Python 3.13+
- Google Cloud project with Gmail API enabled
- OAuth 2.0 credentials (see [Setup Gmail API](#setup-gmail-api))
- Chromium/Chrome (for HTML-to-PDF conversion)

## Quick Start

1. **Set up Gmail API credentials** (see below)

2. **Create your config file:**
   ```bash
   cp config.example.toml config.toml
   # Edit config.toml with your settings
   ```

3. **Scan for invoices:**
   ```bash
   # Dry run first (no changes made)
   buchhaltung scan --from 2025-01-01 --dry-run
   
   # Interactive scan - review and label emails
   buchhaltung scan --from 2025-01-01
   ```

4. **Download labeled invoices:**
   ```bash
   # See what would be downloaded
   buchhaltung download --from 2025-01-01 --dry-run
   
   # Actually download
   buchhaltung download --from 2025-01-01
   ```

## Configuration

See [`config.example.toml`](config.example.toml) for a fully documented example.

### Basic Structure

```toml
[gmail]
label = "💼 Business"  # Gmail label for business invoices

[output]
base_dir = "/path/to/invoices"  # Where to save downloaded invoices

[[searches]]
query = "subject:invoice has:attachment filename:pdf"

[[searches]]
query = "from:vendor.com subject:receipt"
```

### Vendor Rules (Optional)

Override automatic vendor name detection for edge cases:

```toml
[[vendor_rules]]
contains = "@paypal"    # Match against sender email
vendor = "PayPal"       # Use this vendor name in filenames

[[vendor_rules]]
contains = "invoiceplatform.com"  # Emails via billing platform
vendor = "Actual Vendor Name"     # Real vendor name
```

## Commands

### `scan` - Find and label invoice emails

```bash
# Scan all of 2025
buchhaltung scan --from 2025-01-01

# Scan a specific quarter
buchhaltung scan --from 2025-04-01 --to 2025-06-30

# Preview without making changes
buchhaltung scan --from 2025-01-01 --dry-run

# Use custom config file
buchhaltung scan --from 2025-01-01 --config /path/to/config.toml
```

During interactive scan:
- `y` - Label as business invoice
- `n` - Skip (not a business invoice)
- `q` - Quit scanning

### `download` - Download labeled invoices

```bash
# Download all labeled invoices from 2025
buchhaltung download --from 2025-01-01

# Preview what would be downloaded
buchhaltung download --from 2025-01-01 --dry-run
```

Downloaded files are named: `YYYY-MM-DD - Vendor - InvoiceNumber.pdf`

## Setup Gmail API

1. Go to [Google Cloud Console](https://console.cloud.google.com/)

2. Create a new project (or select existing)

3. Enable the **Gmail API**:
   - Go to "APIs & Services" → "Library"
   - Search for "Gmail API" and enable it

4. Create OAuth credentials:
   - Go to "APIs & Services" → "Credentials"
   - Click "Create Credentials" → "OAuth client ID"
   - Application type: "Desktop app"
   - Download the JSON file

5. Save credentials:
   ```bash
   mkdir -p ~/.config/buchhaltung
   mv ~/Downloads/client_secret_*.json ~/.config/buchhaltung/credentials.json
   ```

6. First run will open a browser for authentication. The token is saved to `~/.config/buchhaltung/token.json`.

## How It Works

### Vendor Name Detection

The tool uses smart heuristics to extract vendor names:

1. **Sender display name** - "Acme Corp \<billing@acme.com\>" → "Acme Corp"
2. **Subject line** - Capitalized entities like "Invoice from **Acme Corp**"
3. **Email domain** - "@acme.com" → "Acme"

Company suffixes (Inc, GmbH, AB, etc.) are automatically removed.

### Invoice Number Extraction

Extracts invoice numbers from:
- Attachment filenames: `Invoice_12345.pdf`, `G123456789.pdf`
- Subject lines: "Invoice #12345", "Your receipt #ABC-123"

### File Organization

```
/your/invoice/folder/
├── 2025-q1/
│   ├── 2025-01-15 - Acme Corp - 12345.pdf
│   └── 2025-02-20 - Cloud Provider - INV-2025-001.pdf
├── 2025-q2/
│   └── 2025-04-10 - Software Vendor.pdf
└── ...
```

## Troubleshooting

### "Config file not found"
Create a `config.toml` in your current directory, or specify the path with `--config`.

### "Label not found in Gmail"
Create the label in Gmail first (e.g., "💼 Business"), then reference it in your config.

### "credentials.json not found"
Download OAuth credentials from [Google Cloud Console](https://console.cloud.google.com/apis/credentials) and save to `~/.config/buchhaltung/credentials.json`.

### "Chromium/Chrome not found"
Install a browser for HTML-to-PDF conversion:
- Ubuntu/Debian: `sudo apt install chromium-browser`
- Fedora: `sudo dnf install chromium`
- macOS: `brew install --cask chromium`

### Wrong vendor name in filename
Add a `[[vendor_rules]]` entry in your config to override automatic detection. See `config.example.toml` for examples.

## Development

```bash
# Install dev dependencies
uv sync

# Run tests
uv run pytest

# Type checking
uv run mypy src/

# Linting
uv run ruff check src/ tests/

# Format code
uv run ruff format src/ tests/
```

## License

MIT License - see [LICENSE](LICENSE) for details.

## Contributing

Contributions are welcome! Please:

1. Fork the repository
2. Create a feature branch
3. Write tests for new functionality
4. Ensure all tests pass
5. Submit a pull request

---

*Buchhaltung* (German: bookkeeping) - because managing invoices should be automated, not manual.
