"""Builds every text report. Plain ASCII, at most 79 columns wide."""

import textwrap

from khoj import config
from khoj.evaluate import SIGNAL_FOR_PATTERN
from khoj.models import format_money, format_timestamp

WIDTH = 79
LINE = "=" * WIDTH
DISCLAIMER = "Flags are leads for human review, not proof of fraud."


def risk_report(dataset, detection, ranked, flagged_count):
    lines = [LINE, "KHOJ RISK REPORT", LINE,
             f"Transactions: {len(dataset.transactions):,}   "
             f"Accounts: {len(dataset.accounts):,}   "
             f"Rejected rows: {dataset.rejections.total():,}"]
    if dataset.added_count > 0:
        lines.append(f"Includes {dataset.added_count:,} payments added by hand")
    lines += [f"  rejected - {line}" for line in dataset.rejections.lines()]
    lines += [f"Found: {len(detection.cycles):,} loops, "
              f"{len(detection.funnels):,} funnels, "
              f"{len(detection.clusters):,} linked clusters, "
              f"{len(detection.blacklist_flags):,} blacklist matches",
              ""]

    if not ranked:
        lines += ["No suspicious accounts were found.", ""]
    else:
        lines += [f"Top {len(ranked)} of {flagged_count:,} flagged accounts", ""]
    for position, risk in enumerate(ranked, start=1):
        lines.append(f"{position:>3}. {risk.account_id}   "
                     f"score {risk.score}/{config.MAX_SCORE}   {risk.level()} RISK")
        for flag in risk.flags:
            reason = flag.reason
            if flag.since is not None:
                reason += f" Began {format_timestamp(flag.since)}."
            lines += _bullet(reason)
        lines.append("")
    lines.append(DISCLAIMER)
    return "\n".join(lines)


def findings_report(findings, accounts_checked):
    """What changed after payments were added."""
    lines = [f"Checked all {accounts_checked:,} accounts."]
    if not findings:
        lines.append("No new fraud pattern was found.")
    else:
        lines.append(f"{len(findings):,} accounts have something new:")
    for finding in findings:
        risk = finding.risk
        lines += ["", f"{risk.account_id}   score {finding.old_score} -> {risk.score}"
                      f"   {risk.level()} RISK"]
        for flag in finding.new_flags:
            lines += _bullet(flag.reason)
    lines += ["", DISCLAIMER]
    return "\n".join(lines)


def trail_report(trail, max_hops, since):
    start = "" if since is None else f", from {format_timestamp(since)}"
    lines = [LINE, f"MONEY TRAIL from {trail.origin} (up to {max_hops} hops{start})",
             LINE]
    if not trail.reached:
        lines.append("No onward transfers found.")
    else:
        lines.append(f"Accounts reached: {len(trail.reached):,}. "
                     "Each line shows the earliest arrival.")

    for hop in range(1, max_hops + 1):
        steps = [step for step in trail.reached if step.hops == hop]
        if not steps:
            continue
        steps.sort(key=lambda step: (-step.edge.amount, step.account))
        lines += ["", f"Hop {hop}: {len(steps):,} accounts, largest transfers first"]
        for step in steps[:config.TRACE_LINES_PER_HOP]:
            lines.append(f"  {step.account}  {format_money(step.edge.amount):>14}  "
                         f"{format_timestamp(step.edge.timestamp)}")
            if hop > 1:
                lines += _bullet("path " + _route(step))
        hidden = len(steps) - config.TRACE_LINES_PER_HOP
        if hidden > 0:
            lines.append(f"  ... and {hidden:,} more")

    if trail.returned is not None:
        lines += ["", "Money came back to the origin:"]
        lines += _bullet(_route(trail.returned))
    lines += ["", DISCLAIMER]
    return "\n".join(lines)


def search_report(prefix, matches, limit):
    """`matches` may hold one extra result, which tells us there are more."""
    if not matches:
        return f"No account ID starts with '{prefix}'."
    lines = [f"Account IDs starting with '{prefix}':"]
    lines += [f"  {account_id}" for account_id in matches[:limit]]
    if len(matches) > limit:
        lines.append(f"  ... more exist (showing the first {limit})")
    return "\n".join(lines)


def evaluation_report(evaluation):
    lines = [LINE, "EVALUATION against planted fraud (account level)", LINE,
             f"{'':<20}{'precision':>10}{'recall':>8}{'F1':>7}"
             f"{'correct':>10}{'false alarm':>13}{'missed':>8}"]
    for score in evaluation.scores:
        lines.append(f"{score.name:<20}{score.precision():>10.3f}{score.recall():>8.3f}"
                     f"{score.f1():>7.3f}{len(score.correct):>10}"
                     f"{len(score.false_alarms):>13}{len(score.missed):>8}")
    lines += ["", f"medium+ means a score of {config.MEDIUM_RISK_SCORE} or more. "
              "Blacklist flags are not counted."]

    for score in evaluation.scores[:len(SIGNAL_FOR_PATTERN)]:
        signal = SIGNAL_FOR_PATTERN[score.name]
        lines += ["", f"{score.name}: examples of mistakes"]
        for account in sorted(score.false_alarms)[:config.EVALUATION_EXAMPLES]:
            reason = next(flag.reason for flag in evaluation.detection.pattern_flags
                          if flag.account_id == account and flag.signal == signal)
            lines += _bullet(f"false alarm {account}: {reason}")
        for account in sorted(score.missed)[:config.EVALUATION_EXAMPLES]:
            pattern_id = evaluation.pattern_ids[(score.name, account)]
            lines += _bullet(f"missed {account}, part of {pattern_id}")
        if not score.false_alarms and not score.missed:
            lines += _bullet("none")
    return "\n".join(lines)


def _route(step):
    return " -> ".join(part.account for part in step.path())


def _bullet(text):
    return textwrap.wrap(text, WIDTH, initial_indent="     - ",
                         subsequent_indent="       ")
