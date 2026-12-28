"""Web UI for RentEscrow (standard library only).

Run:
    python app.py            # serves on http://127.0.0.1:8024
    python app.py --port 8080

Everything runs locally; nothing you enter is sent anywhere. All
agreement data is fictional DEMO data — this is a local demo only:
no real money, no bank integration, no escrow account, no legal
standing. The demo fee is 1% of each monthly release.
"""

from __future__ import annotations

import argparse
import html
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from checker import (
    DEMO_DISPUTES,
    DEMO_LEDGER,
    FEE_RATE,
    agreement_ids,
    agreement_summary,
    audit_escrow,
    disputes_for_agreement,
    entries_for_agreement,
    escrow_summary,
    format_naira,
    release_schedule,
)

PAGE_HTML = """<!DOCTYPE html>
<html lang="en">
<head><meta charset="utf-8"><title>RentEscrow — rent escrow, released monthly (DEMO)</title>
<style>
body {{ font-family: sans-serif; max-width: 820px; margin: 2em auto; padding: 0 1em; }}
label {{ display: block; margin-top: 1em; font-weight: bold; }}
select {{ width: 100%; padding: 0.5em; margin-top: 0.25em; }}
button {{ margin-top: 1em; padding: 0.6em 1.2em; font-size: 1em; }}
li {{ margin-bottom: 0.5em; }}
.demo {{ background: #fff3cd; border: 1px solid #e6c200; padding: 0.75em; }}
.flag {{ background: #fdecea; border: 1px solid #b3261e; padding: 0.75em; margin-bottom: 0.75em; }}
.ok {{ color: #1a7f37; font-weight: bold; }}
.bad {{ color: #b3261e; font-weight: bold; }}
nav a {{ margin-right: 1em; }}
table {{ border-collapse: collapse; width: 100%; margin-top: 1em; }}
th, td {{ border: 1px solid #ccc; padding: 0.4em 0.6em; text-align: left; }}
</style></head>
<body>
<h1>RentEscrow</h1>
<p>Rent paid into escrow and released to the landlord one month at
a time (minus a 1% demo fee): the tenant cannot lose a whole year
upfront, and the landlord is paid every month the tenancy runs. A
dispute freezes the next release until it is resolved — either the
releases resume, or the remaining escrow is refunded to the tenant.
Everything runs on this computer — nothing you enter leaves it.</p>
<p class="demo"><b>DEMO DATA WARNING:</b> these tenancies, their
tenants, landlords, properties and every naira figure here are
fictional, for demonstration only. This is a local demo — <b>no
real money</b>, no bank integration, no escrow account, no legal
standing. A clean audit here proves nothing about a real tenancy.</p>
<nav>
<a href="/?view=summary">Escrow book</a>
<a href="/?view=ledger">Full ledger</a>
<a href="/?view=disputes">Disputes</a>
<a href="/?view=audit">Audit report</a>
</nav>
<form method="get" action="/">
  <label>Agreement detail
    <select name="agreement">
      {agreement_options}
    </select></label>
  <input type="hidden" name="view" value="agreement">
  <button type="submit">Show agreement</button>
</form>
{content}
</body></html>
"""


def _agreement_options(selected: str) -> str:
    rows = []
    for agreement_id in agreement_ids():
        detail = agreement_summary(agreement_id)
        sel = "selected" if agreement_id == selected else ""
        rows.append(
            f'<option value="{html.escape(agreement_id)}" {sel}>'
            f"{html.escape(agreement_id)} [{detail.status}] — "
            f"{html.escape(detail.property)}</option>"
        )
    return "\n".join(rows)


def _summary_html() -> str:
    summary = escrow_summary()
    rows = "".join(
        f"<tr><td><a href=\"/?view=agreement&agreement="
        f"{html.escape(detail.agreement_id)}\">"
        f"{html.escape(detail.agreement_id)}</a></td>"
        f"<td>{html.escape(detail.property)}</td>"
        f"<td>{html.escape(detail.tenant)}</td>"
        f"<td>{html.escape(detail.landlord)}</td>"
        f"<td>{format_naira(detail.monthly_rent)}</td>"
        f"<td>{detail.months_released} / {detail.term_months}</td>"
        f"<td>{format_naira(detail.released_gross)}</td>"
        f"<td>{format_naira(detail.held)}</td>"
        f"<td>{html.escape(detail.status)}</td></tr>"
        for detail in (agreement_summary(a) for a in agreement_ids())
    )
    held_class = ("bad" if summary.total_held_recorded != summary.total_held
                  else "ok")
    return f"""<hr>
<h2>Escrow book — summary</h2>
<p>Agreements: {summary.agreement_count} | ACTIVE:
{summary.active_count} | In dispute: {summary.dispute_count} |
COMPLETED: {summary.completed_count} | Demo fee:
{FEE_RATE:.0%} of each monthly release</p>
<p>Total deposited into escrow:
{format_naira(summary.total_deposited)} | Total released to
landlords (gross): {format_naira(summary.total_released_gross)} |
Demo fees: {format_naira(summary.total_fees)} | Landlords received
(net): {format_naira(summary.total_net_to_landlords)}</p>
<p>Total refunded to tenants:
{format_naira(summary.total_refunded)} | Total still held in
escrow (ledger): {format_naira(summary.total_held)} | Held as
recorded on the agreements: <span class="{held_class}">
{format_naira(summary.total_held_recorded)}</span> | Audit flags:
<b>{summary.flag_count}</b></p>
<table>
<tr><th>ID</th><th>Property (DEMO)</th><th>Tenant (DEMO)</th>
<th>Landlord (DEMO)</th><th>Rent / month</th><th>Months released</th>
<th>Released</th><th>Held</th><th>Status</th></tr>
{rows}
</table>"""


def _agreement_html(agreement_id: str) -> str:
    try:
        detail = agreement_summary(agreement_id)
    except ValueError as exc:
        return f"<hr><p><b>Error:</b> {html.escape(str(exc))}</p>"
    held_note = ""
    if detail.held_recorded != detail.held:
        held_note = (f"<p class=\"bad\">Held as recorded on the "
                     f"agreement: {format_naira(detail.held_recorded)} "
                     f"— DOES NOT MATCH the ledger. See the audit "
                     f"report.</p>")
    disputes = disputes_for_agreement(agreement_id)
    if disputes:
        dispute_rows = "".join(
            f"<li><b>[{html.escape(d.status)}]</b> Raised "
            f"{html.escape(d.raised_date)} by "
            f"{html.escape(d.raised_by)}: "
            f"{html.escape(d.reason)}"
            + (f"<br>Resolved {html.escape(d.resolved_date)}: "
               f"{html.escape(d.resolution)}" if d.resolved_date else "")
            + "</li>"
            for d in disputes
        )
        disputes_html = f"<h3>Disputes</h3><ul>{dispute_rows}</ul>"
    else:
        disputes_html = "<h3>Disputes</h3><p>None.</p>"
    schedule_rows = "".join(
        f"<tr><td>Month {slot.month}</td>"
        f"<td>{html.escape(slot.due_date)}</td>"
        f"<td>{format_naira(slot.amount)}</td>"
        f"<td>{format_naira(slot.fee)}</td>"
        f"<td>{format_naira(slot.amount - slot.fee)}</td>"
        f"<td>{html.escape(slot.status)}</td></tr>"
        for slot in release_schedule(agreement_id)
    )
    ledger_rows = "".join(
        f"<tr><td>{html.escape(entry.entry_id)}</td>"
        f"<td>{html.escape(entry.timestamp)}</td>"
        f"<td>{html.escape(entry.kind)}</td>"
        f"<td>{html.escape(entry.party)}</td>"
        f"<td>{format_naira(entry.amount)}</td>"
        f"<td>{format_naira(entry.fee) if entry.kind == 'release' else '—'}</td>"
        f"<td>{html.escape(entry.note)}</td></tr>"
        for entry in entries_for_agreement(agreement_id)
    )
    return f"""<hr>
<h2>Agreement {html.escape(detail.agreement_id)} — {html.escape(detail.property)}</h2>
<p>Tenant: {html.escape(detail.tenant)} | Landlord:
{html.escape(detail.landlord)} | Monthly rent:
{format_naira(detail.monthly_rent)} | Term:
{detail.term_months} months paid into escrow upfront | Status:
<b>{html.escape(detail.status)}</b></p>
<p>Deposited into escrow: {format_naira(detail.deposited)} |
Released to landlord (gross): {format_naira(detail.released_gross)}
over {detail.months_released} month(s) | Demo fees (1% per
release): {format_naira(detail.fees)} | Received by landlord (net):
{format_naira(detail.net_to_landlord)}</p>
<p>Refunded to tenant: {format_naira(detail.refunded)} | Held in
escrow (ledger): {format_naira(detail.held)} | Months remaining:
{detail.months_remaining}</p>
{held_note}
<p><b>What happens next:</b> {html.escape(detail.next_action)}</p>
{disputes_html}
<h3>Monthly release schedule</h3>
<table>
<tr><th>Month</th><th>Due date</th><th>Release</th><th>Fee (1%)</th>
<th>Landlord receives</th><th>Status</th></tr>
{schedule_rows}
</table>
<h3>Ledger for this agreement</h3>
<table>
<tr><th>Entry</th><th>Timestamp</th><th>Type</th><th>Party (DEMO)</th>
<th>Amount</th><th>Fee</th><th>Note</th></tr>
{ledger_rows}
</table>"""


def _ledger_html() -> str:
    rows = "".join(
        f"<tr><td>{html.escape(entry.entry_id)}</td>"
        f"<td>{html.escape(entry.agreement_id)}</td>"
        f"<td>{html.escape(entry.timestamp)}</td>"
        f"<td>{html.escape(entry.kind)}</td>"
        f"<td>{html.escape(entry.party)}</td>"
        f"<td>{format_naira(entry.amount)}</td>"
        f"<td>{format_naira(entry.fee) if entry.kind == 'release' else '—'}</td>"
        f"<td>{html.escape(entry.note)}</td></tr>"
        for entry in DEMO_LEDGER
    )
    return f"""<hr>
<h2>Full ledger</h2>
<p>Every deposit, release, dispute and refund, timestamped, in
entry order.</p>
<table>
<tr><th>Entry</th><th>Agreement</th><th>Timestamp</th><th>Type</th>
<th>Party (DEMO)</th><th>Amount</th><th>Fee</th><th>Note</th></tr>
{rows}
</table>"""


def _disputes_html() -> str:
    if not DEMO_DISPUTES:
        return "<hr><h2>Disputes</h2><p>No disputes on record.</p>"
    blocks = "".join(
        f"<h3>{html.escape(d.agreement_id)} "
        f"[{html.escape(d.status)}]</h3>"
        f"<p>Raised {html.escape(d.raised_date)} by "
        f"{html.escape(d.raised_by)}: {html.escape(d.reason)}</p>"
        + (f"<p>Resolved {html.escape(d.resolved_date)}: "
           f"{html.escape(d.resolution)}</p>" if d.resolved_date else
           f"<p>Still open: "
           f"{format_naira(agreement_summary(d.agreement_id).held)} "
           f"held in escrow while the dispute is open.</p>")
        for d in DEMO_DISPUTES
    )
    return f"""<hr>
<h2>Disputes</h2>
<p>Raise a dispute and the next release is frozen until it is
resolved: either the releases resume, or the remaining escrow is
refunded to the tenant.</p>
{blocks}"""


def _audit_html() -> str:
    report = audit_escrow()
    if report.clean:
        body = "<p class=\"ok\">No discrepancies found — the escrow ledger balances.</p>"
    else:
        body = "".join(
            f'<div class="flag"><b>[{html.escape(flag.flag_type)}]</b> '
            f"({html.escape(flag.agreement_id or '')})<br>"
            f"{html.escape(flag.detail)}</div>"
            for flag in report.flags
        )
    return f"""<hr>
<h2>Audit report</h2>
<p>Checked {report.entries_checked} ledger entries across
{report.agreements_checked} agreements. Demo fee:
{FEE_RATE:.0%} of each release. Total deposited:
{format_naira(report.total_deposited)} | Total released (gross):
{format_naira(report.total_released_gross)} | Total fees:
{format_naira(report.total_fees)} | Total refunded:
{format_naira(report.total_refunded)}.</p>
<p><b>{len(report.flags)} discrepancy flag(s)</b></p>
{body}
<h3>What to do</h3>
<ul>
<li>A release made while a dispute was open should be reversed or
agreed in writing by both sides — the dispute freezes the next
release.</li>
<li>A fee that does not match the stated 1% should be corrected on
the release entry, with the correction itself recorded as a new
entry.</li>
<li>A held balance that does not match the ledger needs the
agreement record updated to what the ledger shows.</li>
<li>More released than deposited means money went out that was
never paid in — the extra release must be recovered or agreed in
writing.</li>
<li>This is DEMO data: the flags above are fictional examples, not
findings about any real tenancy or person.</li>
</ul>"""


def _content(view: str, agreement: str) -> str:
    if view == "agreement":
        return _agreement_html(agreement)
    if view == "ledger":
        return _ledger_html()
    if view == "disputes":
        return _disputes_html()
    if view == "audit":
        return _audit_html()
    return _summary_html()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):  # keep the console quiet
        pass

    def _send(self, body: str) -> None:
        data = body.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self) -> None:  # noqa: N802 - http.server naming
        query = urllib.parse.parse_qs(
            urllib.parse.urlsplit(self.path).query)

        def get(name: str, default: str = "") -> str:
            return query.get(name, [default])[0].strip()

        view = get("view", "summary") or "summary"
        agreement = get("agreement", agreement_ids()[0])
        self._send(PAGE_HTML.format(
            agreement_options=_agreement_options(agreement),
            content=_content(view, agreement),
        ))


def main() -> None:
    parser = argparse.ArgumentParser(description="RentEscrow web UI")
    parser.add_argument("--port", type=int, default=8024)
    parser.add_argument("--host", default="127.0.0.1")
    args = parser.parse_args()
    server = ThreadingHTTPServer((args.host, args.port), Handler)
    print(f"Serving on http://{args.host}:{args.port} — press Ctrl+C to stop")
    server.serve_forever()


if __name__ == "__main__":
    main()
