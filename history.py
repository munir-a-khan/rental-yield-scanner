"""Persist profitable observations and the boundaries of their observation windows."""

import json
import math
import sqlite3
from contextlib import closing
from pathlib import Path


KEY_FIELDS = ("coin", "gpu", "kind", "id")
SUMMARY_LIMIT = 500
SCHEMA = (
    """CREATE TABLE IF NOT EXISTS scan_totals (
        singleton INTEGER PRIMARY KEY CHECK (singleton = 1), polls INTEGER NOT NULL,
        started_at REAL NOT NULL, last_at REAL NOT NULL, interval REAL NOT NULL,
        policy_key TEXT NOT NULL, last_status TEXT NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS positive_windows (
        window_id INTEGER PRIMARY KEY, coin TEXT NOT NULL, gpu TEXT NOT NULL,
        kind TEXT NOT NULL, id TEXT NOT NULL, start REAL NOT NULL, last REAL NOT NULL,
        last_source REAL NOT NULL, end REAL, samples INTEGER NOT NULL,
        peak_profit REAL NOT NULL, reason TEXT NOT NULL)""",
    """CREATE UNIQUE INDEX IF NOT EXISTS one_open_positive_window
       ON positive_windows (coin,gpu,kind,id) WHERE end IS NULL""",
    """CREATE INDEX IF NOT EXISTS recent_positive_windows
       ON positive_windows ((end IS NULL) DESC,last DESC,window_id DESC)""",
)


def _key(row):
    return tuple(str(row[k]) for k in KEY_FIELDS)


def _finite(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _empty_summary():
    return {"polls": 0, "started_at": None, "last_at": None, "status": [], "windows": [],
            "window_count": 0, "open_count": 0, "closed_count": 0, "window_limit": SUMMARY_LIMIT}


def _summary(connection):
    totals = connection.execute("SELECT * FROM scan_totals WHERE singleton=1").fetchone()
    if totals is None:
        return _empty_summary()
    count, closed = connection.execute("SELECT count(*),count(end) FROM positive_windows").fetchone()
    results = connection.execute(
        """SELECT coin,gpu,kind,id,start,last,end,samples,last-start AS seconds,peak_profit,reason
           FROM positive_windows ORDER BY (end IS NULL) DESC,last DESC,window_id DESC LIMIT ?""",
        (SUMMARY_LIMIT,),
    )
    return {
        "polls": totals["polls"], "started_at": totals["started_at"], "last_at": totals["last_at"],
        "status": json.loads(totals["last_status"]), "windows": [dict(row) for row in results],
        "window_count": count, "open_count": count - closed, "closed_count": closed, "window_limit": SUMMARY_LIMIT,
    }


def get_summary(path):
    """Read the last committed state without creating a file or extending any window."""
    db = Path(path)
    if not db.is_file() or db.stat().st_size == 0:
        return _empty_summary()
    with closing(sqlite3.connect(db.resolve().as_uri() + "?mode=ro", uri=True)) as connection:
        connection.row_factory = sqlite3.Row
        connection.execute("BEGIN")
        return _summary(connection)


def _group_evidence(groups, now, max_gap):
    evidence = {}
    for group_key, data in groups.items():
        stamp = data.get("observed_at") if isinstance(data, dict) else None
        error = ""
        if not _finite(stamp):
            error = "invalid_rental_timestamp"
        elif now - stamp > max_gap or stamp > now + min(30, max_gap):
            error = "stale_or_future_rental_quote"
        evidence[group_key] = (stamp, error)
    return evidence


def record(path, now, interval, rows, groups, status, policy_key):
    """Commit one poll and annotate its positive rows with observed duration.

    The local poll time marks when the combined inputs were evaluated. A second
    poll using an identical rental timestamp cannot add a positive sample.
    The end is when loss of coverage or profitability was detected. The observed
    span always stops at the last distinct positive sample.
    """
    if not _finite(now) or not _finite(interval) or interval <= 0:
        raise ValueError("A finite poll time and positive polling interval are required")
    policy = json.dumps(policy_key, sort_keys=True, separators=(",", ":"), allow_nan=False)
    status_json = json.dumps(status, allow_nan=False)
    indexed = {}
    duplicates = set()
    for row in rows:
        if not all(isinstance(row.get(k), (str, int)) and str(row[k]).strip() for k in KEY_FIELDS):
            row.update(state="unknown", reason="Missing offer identity", since=None, seconds=0, samples=0)
            continue
        identity = _key(row)
        if identity in indexed:
            duplicates.add(identity)
        indexed[identity] = row
    max_gap = interval * 1.6
    evidence = _group_evidence(groups, now, max_gap)
    db = Path(path)
    db.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(db, timeout=10)) as connection, connection:
        connection.row_factory = sqlite3.Row
        connection.execute("BEGIN IMMEDIATE")
        for statement in SCHEMA:
            connection.execute(statement)
        previous = connection.execute("SELECT * FROM scan_totals WHERE singleton=1").fetchone()
        if previous and now < previous["last_at"]:
            raise ValueError("Refusing an out-of-order poll")
        retry = (previous is not None and previous["last_at"] == now
                 and previous["policy_key"] == policy and previous["interval"] == interval)
        if not retry:
            _record_windows(connection, previous, indexed, duplicates, groups, evidence,
                            now, interval, policy, max_gap)
            connection.execute(
                """INSERT INTO scan_totals VALUES (1,1,?,?,?,?,?)
                   ON CONFLICT(singleton) DO UPDATE SET polls=polls+1,last_at=excluded.last_at,
                   interval=excluded.interval,policy_key=excluded.policy_key,last_status=excluded.last_status""",
                (now, now, interval, policy, status_json),
            )
        summary = _summary(connection)
        active = {_key(window): window for window in connection.execute(
            "SELECT coin,gpu,kind,id,start,last-start AS seconds,samples FROM positive_windows WHERE end IS NULL"
        )}
    for row in rows:
        if row.get("state") != "positive":
            continue
        window = active.get(_key(row))
        if window is None:
            # Surface an untrustworthy positive to downstream reports and alerts.
            row.update(state="unknown", reason="No fresh, unambiguous positive observation",
                       since=None, seconds=0, samples=0)
        else:
            row.update(since=window["start"], seconds=window["seconds"], samples=window["samples"])
    return summary


def _record_windows(connection, previous, rows, duplicates, groups, evidence,
                    now, interval, policy, max_gap):
    reset = ""
    if previous:
        if previous["policy_key"] != policy:
            reset = "economics_policy_changed"
        elif previous["interval"] != interval:
            reset = "poll_interval_changed"
        elif now - previous["last_at"] > max_gap:
            reset = "polling_gap"
    if reset:
        connection.execute("UPDATE positive_windows SET end=?,reason=? WHERE end IS NULL", (now, reset))
    active = {_key(w): w for w in connection.execute("SELECT * FROM positive_windows WHERE end IS NULL")}
    for identity in active.keys() | rows.keys():
        coin, gpu, kind, offer_id = identity
        group = (gpu, kind)
        source, reason = evidence.get(group, (None, "rental_source_unavailable"))
        row = rows.get(identity)
        window = active.get(identity)
        positive = False
        if not reason:
            if identity in duplicates:
                reason = "conflicting_offer_rows"
            elif row is None:
                reason = "absent_from_eligible_results" if groups[group].get("complete") is True else "left_results_unconfirmed"
            elif row.get("state") == "positive" and _finite(row.get("profit_hour")) and row["profit_hour"] > 0:
                positive = True
            elif row.get("state") in ("flat", "negative") and _finite(row.get("profit_hour")) and row["profit_hour"] <= 0:
                reason = "no_longer_profitable"
            else:
                reason = "economics_unavailable"

        if window and positive:
            if source < window["last_source"]:
                reason, positive = "rental_timestamp_regressed", False
            elif now - window["last"] > max_gap or source - window["last_source"] > max_gap:
                reason = "observation_gap"
                positive = source > window["last_source"]
        if window and reason:
            connection.execute(
                "UPDATE positive_windows SET end=?,reason=? WHERE window_id=?",
                (now, reason, window["window_id"]),
            )
            window = None
        if not positive:
            continue
        profit = row["profit_hour"]
        if window is None:
            connection.execute(
                """INSERT INTO positive_windows
                   (coin,gpu,kind,id,start,last,last_source,samples,peak_profit,reason)
                   VALUES (?,?,?,?,?,?,?,1,?,'open')""",
                (coin, gpu, kind, offer_id, now, now, source, profit),
            )
        elif source > window["last_source"]:
            connection.execute(
                """UPDATE positive_windows SET last=?,last_source=?,samples=samples+1,
                   peak_profit=max(peak_profit,?) WHERE window_id=?""",
                (now, source, profit, window["window_id"]),
            )
