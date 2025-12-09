"""Command-line interface for buchhaltung.

This module provides the user-facing CLI commands for invoice management.
It orchestrates the lower-level modules (config, gmail, files, naming)
into cohesive workflows.
"""

from datetime import date, datetime
from pathlib import Path

import click
from rich.console import Console
from rich.table import Table

from buchhaltung.config import (
    ConfigError,
    build_download_query,
    build_query,
    get_credentials_path,
    get_token_path,
    load_config,
)
from buchhaltung.download import DownloadPlan, plan_download
from buchhaltung.files import ConversionError, convert_html_to_pdf, get_quarterly_folder, save_file
from buchhaltung.gmail import (
    EmailInfo,
    GmailError,
    add_label,
    download_attachment,
    get_email_details,
    get_gmail_service,
    get_label_id,
    search_emails,
)

# Rich console for formatted output
console = Console()

# Default config file name
DEFAULT_CONFIG_FILE = "config.toml"


def parse_date(date_str: str) -> date:
    """
    Parse a date string in YYYY-MM-DD format.

    Args:
        date_str: Date string to parse

    Returns:
        Parsed date object

    Raises:
        ValueError: If the format is invalid
    """
    try:
        return datetime.strptime(date_str, "%Y-%m-%d").date()
    except ValueError as e:
        if "does not match format" in str(e):
            raise ValueError(f"Invalid date format: {date_str}. Use YYYY-MM-DD.") from e
        raise ValueError(f"Invalid date: {date_str}") from e


def deduplicate_candidates(candidates: list[EmailInfo]) -> list[EmailInfo]:
    """
    Remove duplicate emails (same ID) from candidate list.

    Preserves order of first occurrence.

    Args:
        candidates: List of email candidates (may contain duplicates)

    Returns:
        Deduplicated list preserving order
    """
    seen: set[str] = set()
    result: list[EmailInfo] = []

    for email in candidates:
        if email.id not in seen:
            seen.add(email.id)
            result.append(email)

    return result


def display_candidate(email: EmailInfo, index: int, total: int) -> None:
    """Display a single email candidate for review with proper email headers."""
    # Fixed width for consistent box
    box_width = 70
    inner_width = box_width - 4  # Account for "│ " and " │"

    # Format the From header
    if email.sender_name and email.sender_name != email.sender_email:
        from_value = f"{email.sender_name} <{email.sender_email}>"
    else:
        from_value = email.sender_email

    # Format date (never truncate)
    date_value = email.date.strftime("%Y-%m-%d %H:%M")

    # Build content lines
    def format_line(label: str, value: str) -> list[str]:
        """Format a header line, wrapping if needed."""
        prefix = f"{label:10}"  # 10-char label column
        max_value_width = inner_width - len(prefix)
        result: list[str] = []

        # Simple wrapping for long values
        while value:
            chunk = value[:max_value_width]
            value = value[max_value_width:]
            if result:
                # Continuation lines get indented
                result.append(" " * len(prefix) + chunk)
            else:
                result.append(prefix + chunk)
        return result if result else [prefix]

    content_lines: list[str] = []
    content_lines.extend(format_line("From:", from_value))
    content_lines.extend(format_line("Date:", date_value))
    content_lines.extend(format_line("Subject:", email.subject))

    # Build the box
    # Top border: ╭─ [x/y] ───...───╮
    # Components: ╭(1) ─(1) space(1) header space(1) dashes ╮(1) = 5 + len(header) + dashes
    header = f"[{index}/{total}]"
    top_border_dashes = box_width - len(header) - 5
    top_border = f"╭─ {header} " + "─" * top_border_dashes + "╮"
    bottom_border = "╰" + "─" * (box_width - 2) + "╯"

    console.print()
    console.print(f"[bold cyan]{top_border}[/bold cyan]")
    for line in content_lines:
        # Pad line to fixed width
        padded = line.ljust(inner_width)
        console.print(f"[cyan]│[/cyan] {padded} [cyan]│[/cyan]")
    console.print(f"[bold cyan]{bottom_border}[/bold cyan]")


def prompt_label_action() -> str:
    """
    Prompt user for labeling action.

    Default is 'n' (skip) - pressing Enter without input skips the email.
    This is the safe default to prevent accidental labeling.

    Returns:
        'y' for yes, 'n' for no (default), 'q' for quit
    """
    while True:
        response = console.input("  [bold]Label this email?[/bold] \\[y/N/q]: ").lower().strip()
        # Empty response = default to 'n' (skip)
        if response == "":
            return "n"
        if response in ("y", "n", "q", "yes", "no", "quit"):
            return response[0]
        console.print("  [dim]Enter: skip, y: label, n: skip, q: quit[/dim]")


@click.group()
@click.version_option()
def main() -> None:
    """Buchhaltung - Invoice management CLI for Gmail."""
    pass


@main.command()
@click.option(
    "--from",
    "from_date",
    required=True,
    help="Start date (YYYY-MM-DD)",
)
@click.option(
    "--to",
    "to_date",
    default=None,
    help="End date (YYYY-MM-DD), defaults to today",
)
@click.option(
    "--dry-run",
    is_flag=True,
    help="Show what would be done without making changes",
)
@click.option(
    "--config",
    "config_path",
    type=click.Path(exists=False),
    default=DEFAULT_CONFIG_FILE,
    help=f"Path to config file (default: {DEFAULT_CONFIG_FILE})",
)
def scan(from_date: str, to_date: str | None, dry_run: bool, config_path: str) -> None:
    """Scan Gmail for invoice candidates and interactively label them."""
    try:
        # Parse dates
        start_date = parse_date(from_date)
        end_date = parse_date(to_date) if to_date else date.today()

        if start_date > end_date:
            console.print("[red]Error: --from date must be before --to date[/red]")
            raise SystemExit(1)

        # Load configuration
        config_file = Path(config_path)
        if not config_file.exists():
            console.print(f"[red]Error: Config file not found: {config_path}[/red]")
            console.print(f"[dim]Create a {DEFAULT_CONFIG_FILE} file or specify --config[/dim]")
            raise SystemExit(1)

        config = load_config(config_file)

        if dry_run:
            console.print("[yellow]🔍 DRY RUN - no changes will be made[/yellow]")

        console.print(f"\n[bold]Scanning emails from {start_date} to {end_date}[/bold]")
        console.print(f"[dim]Label: {config.gmail.label}[/dim]")
        console.print(f"[dim]Queries: {len(config.searches)}[/dim]\n")

        # Authenticate with Gmail
        console.print("[dim]Authenticating with Gmail...[/dim]")
        service = get_gmail_service(get_credentials_path(), get_token_path())

        # Get label ID
        label_id = get_label_id(service, config.gmail.label)
        if not label_id:
            console.print(f"[red]Error: Label '{config.gmail.label}' not found in Gmail[/red]")
            raise SystemExit(1)

        # Run all search queries and collect candidates
        console.print("[dim]Searching for invoice candidates...[/dim]")
        all_candidates: list[EmailInfo] = []

        for base_query in config.searches:
            full_query = build_query(base_query, start_date, end_date, config.gmail.label)
            results = search_emails(service, full_query)
            all_candidates.extend(results)

        # Deduplicate
        candidates = deduplicate_candidates(all_candidates)

        if not candidates:
            console.print("\n[green]✓ No unlabeled invoice candidates found.[/green]")
            return

        console.print(f"\n[bold]Found {len(candidates)} candidate(s)[/bold]")

        if dry_run:
            # Dry run: just show what was found
            console.print("\n[yellow]Candidates that would be reviewed:[/yellow]\n")

            table = Table(show_header=True, header_style="bold")
            table.add_column("#", style="dim", width=4)
            table.add_column("Date", width=16)  # YYYY-MM-DD HH:MM
            table.add_column("Sender", width=30)
            table.add_column("Subject")

            for i, email in enumerate(candidates, 1):
                table.add_row(
                    str(i),
                    email.date.strftime("%Y-%m-%d %H:%M"),
                    email.sender_name[:30] if email.sender_name else email.sender_email[:30],
                    email.subject,
                )

            console.print(table)
            count = len(candidates)
            console.print(f"\n[yellow]Would review {count} email(s) for labeling.[/yellow]")
            return

        # Interactive labeling
        labeled_count = 0
        skipped_count = 0

        for i, email in enumerate(candidates, 1):
            display_candidate(email, i, len(candidates))
            action = prompt_label_action()

            if action == "y":
                add_label(service, email.id, label_id)
                console.print("  [green]✓ Labeled[/green]")
                labeled_count += 1
            elif action == "n":
                console.print("  [dim]Skipped[/dim]")
                skipped_count += 1
            elif action == "q":
                console.print("\n[yellow]Quitting...[/yellow]")
                break

        # Summary
        console.print("\n" + "─" * 50)
        console.print("[bold]Summary:[/bold]")
        console.print(f"  [green]Labeled: {labeled_count}[/green]")
        console.print(f"  [dim]Skipped: {skipped_count}[/dim]")
        remaining = len(candidates) - labeled_count - skipped_count
        if remaining > 0:
            console.print(f"  [yellow]Remaining: {remaining}[/yellow]")

    except ConfigError as e:
        console.print(f"[red]Configuration error: {e}[/red]")
        raise SystemExit(1) from None
    except GmailError as e:
        console.print(f"[red]Gmail error: {e}[/red]")
        raise SystemExit(1) from None
    except ValueError as e:
        console.print(f"[red]Error: {e}[/red]")
        raise SystemExit(1) from None


@main.command()
@click.option(
    "--from",
    "from_date",
    required=True,
    help="Start date (YYYY-MM-DD)",
)
@click.option(
    "--to",
    "to_date",
    default=None,
    help="End date (YYYY-MM-DD), defaults to today",
)
@click.option(
    "--dry-run",
    is_flag=True,
    help="Show what would be done without making changes",
)
@click.option(
    "--config",
    "config_path",
    type=click.Path(exists=False),
    default=DEFAULT_CONFIG_FILE,
    help=f"Path to config file (default: {DEFAULT_CONFIG_FILE})",
)
def download(from_date: str, to_date: str | None, dry_run: bool, config_path: str) -> None:
    """Download labeled invoices to quarterly folders."""
    try:
        # Parse dates
        start_date = parse_date(from_date)
        end_date = parse_date(to_date) if to_date else date.today()

        if start_date > end_date:
            console.print("[red]Error: --from date must be before --to date[/red]")
            raise SystemExit(1)

        # Load configuration
        config_file = Path(config_path)
        if not config_file.exists():
            console.print(f"[red]Error: Config file not found: {config_path}[/red]")
            raise SystemExit(1)

        config = load_config(config_file)

        if dry_run:
            console.print("[yellow]🔍 DRY RUN - no files will be downloaded[/yellow]")

        console.print(f"\n[bold]Downloading invoices from {start_date} to {end_date}[/bold]")
        console.print(f"[dim]Label: {config.gmail.label}[/dim]")
        console.print(f"[dim]Output: {config.output.base_dir}[/dim]\n")

        # Authenticate with Gmail
        console.print("[dim]Authenticating with Gmail...[/dim]")
        service = get_gmail_service(get_credentials_path(), get_token_path())

        # Get label ID
        label_id = get_label_id(service, config.gmail.label)
        if not label_id:
            console.print(f"[red]Error: Label '{config.gmail.label}' not found in Gmail[/red]")
            raise SystemExit(1)

        # Search for labeled emails
        console.print("[dim]Searching for labeled emails...[/dim]")
        query = build_download_query(start_date, end_date, config.gmail.label)
        emails = search_emails(service, query)

        if not emails:
            console.print("\n[green]✓ No labeled emails found in date range.[/green]")
            return

        console.print(f"\n[bold]Found {len(emails)} labeled email(s)[/bold]\n")

        # Process each email
        plans: list[DownloadPlan] = []
        for email_info in emails:
            email_details = get_email_details(service, email_info.id)
            plan = plan_download(
                email_details,
                config.output.base_dir,
                vendor_rules=config.vendor_rules,
            )
            plans.append(plan)

        # Calculate statistics
        total_items = sum(len(p.items) for p in plans)
        new_items = sum(1 for p in plans for i in p.items if not i.already_exists)
        existing_items = total_items - new_items

        if dry_run:
            # Show what would be downloaded
            _display_download_plan_dry_run(plans, new_items, existing_items)
            return

        # Execute downloads
        _execute_download_plans(service, plans, config.output.base_dir)

    except ConfigError as e:
        console.print(f"[red]Configuration error: {e}[/red]")
        raise SystemExit(1) from None
    except GmailError as e:
        console.print(f"[red]Gmail error: {e}[/red]")
        raise SystemExit(1) from None
    except ConversionError as e:
        console.print(f"[red]PDF conversion error: {e}[/red]")
        raise SystemExit(1) from None
    except ValueError as e:
        console.print(f"[red]Error: {e}[/red]")
        raise SystemExit(1) from None


def _display_download_plan_dry_run(
    plans: list[DownloadPlan], new_items: int, existing_items: int
) -> None:
    """Display download plan in dry-run mode."""
    console.print("[yellow]Files that would be downloaded:[/yellow]\n")

    table = Table(show_header=True, header_style="bold")
    table.add_column("Vendor", width=15)
    table.add_column("Date", width=12)
    table.add_column("Filename", width=45)
    table.add_column("Status", width=10)

    for plan in plans:
        for item in plan.items:
            status = "[dim]exists[/dim]" if item.already_exists else "[green]new[/green]"
            table.add_row(
                plan.vendor[:15],
                plan.email_date.strftime("%Y-%m-%d"),
                item.destination.name[:45],
                status,
            )

    console.print(table)
    console.print(f"\n[yellow]Would download {new_items} new file(s)[/yellow]")
    if existing_items > 0:
        console.print(f"[dim]Would skip {existing_items} existing file(s)[/dim]")


def _execute_download_plans(service: object, plans: list[DownloadPlan], base_dir: Path) -> None:
    """Execute download plans - actually download and save files."""
    downloaded = 0
    skipped = 0
    failed = 0

    for plan in plans:
        console.print(f"\n[bold]{plan.vendor}[/bold] - {plan.email_subject[:50]}")

        for item in plan.items:
            if item.already_exists:
                console.print(f"  [dim]⏭ Skipped (exists): {item.destination.name}[/dim]")
                skipped += 1
                continue

            try:
                # Ensure quarterly folder exists
                get_quarterly_folder(base_dir, plan.email_date.date())

                if item.source_type == "attachment" and item.attachment_id:
                    # Download attachment
                    content = download_attachment(service, plan.email_id, item.attachment_id)
                    save_file(content, item.destination)
                    console.print(f"  [green]✓ Downloaded: {item.destination.name}[/green]")
                    downloaded += 1

                elif item.source_type == "html":
                    # Get HTML body and convert to PDF
                    email_details = get_email_details(service, plan.email_id)
                    if email_details.html_body:
                        try:
                            success = convert_html_to_pdf(email_details.html_body, item.destination)
                            if success:
                                console.print(
                                    f"  [green]✓ Converted: {item.destination.name}[/green]"
                                )
                                downloaded += 1
                            else:
                                console.print(
                                    f"  [red]✗ Conversion failed: {item.destination.name}[/red]"
                                )
                                failed += 1
                        except ConversionError as e:
                            console.print(f"  [red]✗ {e}[/red]")
                            raise SystemExit(1) from None
                    else:
                        console.print(f"  [red]✗ No HTML body: {item.destination.name}[/red]")
                        failed += 1

            except Exception as e:
                console.print(f"  [red]✗ Error: {e}[/red]")
                failed += 1

    # Summary
    console.print("\n" + "─" * 50)
    console.print("[bold]Summary:[/bold]")
    console.print(f"  [green]Downloaded: {downloaded}[/green]")
    if skipped > 0:
        console.print(f"  [dim]Skipped: {skipped}[/dim]")
    if failed > 0:
        console.print(f"  [red]Failed: {failed}[/red]")


if __name__ == "__main__":
    main()
