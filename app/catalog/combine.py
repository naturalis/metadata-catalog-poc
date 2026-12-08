"""Combine two datasets from different partners on a shared key that their metadata declares.

The catalogue reads no data at harvest time. A join is possible when
  1. the partners linked the datasets (dct:relation, either direction), and
  2. both describe a variable with the same identifier property (schema:propertyID), e.g. dwc:eventID.
On request, the catalogue checks both ODRL offers, fetches each partner's own download, joins with DuckDB and
returns the result together with the duties of *both* offers. Nothing is stored.
"""
import os
import tempfile

import duckdb
import requests

from .common import to_internal
from .policy import evaluate

DWC = "http://rs.tdwg.org/dwc/terms/"
# Identifier properties a join may use, in order of preference. A shared dwc:scientificName is not a join key.
JOIN_KEYS = [DWC + "eventID", DWC + "materialSampleID", DWC + "occurrenceID", DWC + "locationID"]
COUNT_DISTINCT = {DWC + "scientificName": "taxa"}  # extra column when the many-rows side is summarised per key
BLOCKING = {"prohibited", "not_permitted", "request_access", "conditional"}
MAX_BYTES = 20 * 1024 * 1024


def _keyvars(row):
    return {v["property"]: v["name"] for v in row.get("variables", []) if v.get("property") in JOIN_KEYS}


def shared_keys(a, b):
    ka, kb = _keyvars(a), _keyvars(b)
    return [{"property": p, "label": "dwc:" + p.removeprefix(DWC), "a": ka[p], "b": kb[p]}
            for p in JOIN_KEYS if p in ka and p in kb]


def candidates(row, others):
    """Datasets this one can be combined with: linked by the partners and sharing an identifier variable."""
    out = []
    for o in others:
        if o["id"] == row["id"] or o.get("asset_type") != "dataset":
            continue
        linked = o["id"] in row.get("related", []) or row["id"] in o.get("related", [])
        keys = shared_keys(row, o) if linked else []
        if keys:
            out.append({"id": o["id"], "title": o["title"], "publisher": o["publisher"], "keys": keys})
    return out


def _q(name):
    return '"' + str(name).replace('"', '""') + '"'


def _fetch(url, folder, name):
    r = requests.get(to_internal(url), timeout=20, stream=True)
    r.raise_for_status()
    path = os.path.join(folder, name)
    size, body = 0, bytearray()
    for chunk in r.iter_content(65536):
        size += len(chunk)
        if size > MAX_BYTES:
            raise ValueError("download larger than the demo limit (20 MB)")
        body += chunk
    # Leading "# ..." lines are notes for people (e.g. "SYNTHETIC DEMO DATA"); keep them out of the table.
    lines = body.decode("utf-8-sig").splitlines(keepends=True)
    with open(path, "w", encoding="utf-8") as f:
        f.writelines(line for line in lines if not line.startswith("#"))
    return path


def _side(row, request):
    ev = evaluate(row["policy"], request)
    return {"id": row["id"], "title": row["title"], "publisher": row["publisher"], "url": row["download_url"],
            "page_url": row["page_url"], "evaluation": ev}


def combine(a, b, request, key=None):
    keys = shared_keys(a, b)
    if key:
        keys = [k for k in keys if k["property"] == key or k["label"] == key]
    out = {"a": _side(a, request), "b": _side(b, request), "request": request, "key": keys[0] if keys else None,
           "allowed": False}
    if not keys:
        out["refused"] = "The two records share no identifier variable to join on."
        return out
    blocked = [s for s in (out["a"], out["b"]) if s["evaluation"]["status"] in BLOCKING]
    if blocked:
        out["refused"] = "; ".join(f'{s["publisher"]}: {s["evaluation"]["reason"]}' for s in blocked)
        return out
    missing = [s["publisher"] for s in (out["a"], out["b"]) if not s["url"]]
    if missing:
        out["refused"] = "No direct download published by " + ", ".join(missing)
        return out
    out["allowed"] = True
    out["duties"] = [{"publisher": s["publisher"], "duty": d} for s in (out["a"], out["b"]) for d in s["evaluation"]["duties"]]
    k = keys[0]
    con = duckdb.connect()
    with tempfile.TemporaryDirectory() as tmp:
        for side in ("a", "b"):
            path = _fetch(out[side]["url"], tmp, f"{side}.csv")
            con.execute(f"CREATE TABLE {side} AS SELECT * FROM read_csv_auto(?)", [path])
    cols = {s: [r[0] for r in con.execute(f"DESCRIBE {s}").fetchall()] for s in ("a", "b")}
    ka, kb = _q(k["a"]), _q(k["b"])
    for s in ("a", "b"):
        n, distinct = con.execute(f"SELECT count(*), count(DISTINCT {_q(k[s])}) FROM {s}").fetchone()
        out[s].update(rows=n, keys=distinct, many=n > distinct)

    # Coverage: which key values appear on each side.
    cov = con.execute(f"""SELECT coalesce(a.k, b.k) AS k, a.k IS NOT NULL, b.k IS NOT NULL
        FROM (SELECT DISTINCT {ka} AS k FROM a) a FULL OUTER JOIN (SELECT DISTINCT {kb} AS k FROM b) b ON a.k = b.k
        ORDER BY 1""").fetchall()
    out["coverage"] = {"both": [str(r[0]) for r in cov if r[1] and r[2]],
                       "only_a": [str(r[0]) for r in cov if r[1] and not r[2]],
                       "only_b": [str(r[0]) for r in cov if r[2] and not r[1]]}

    # Per-key summary: a one-row-per-key side contributes its columns; a many-rows side its record count (+ taxa).
    def part(s, other_cols):
        if out[s]["many"]:
            extra = "".join(f", count(DISTINCT {_q(v['name'])}) AS {_q(label)}"
                            for p, label in COUNT_DISTINCT.items()
                            for v in (a if s == "a" else b)["variables"] if v["property"] == p and v["name"] in cols[s])
            # One row per taxon (as here) makes taxa == records; show the record count only without a taxon column.
            count = "" if extra else f", count(*) AS {_q(out[s]['publisher'].split(' (')[0] + ' records')}"
            return (f"(SELECT {_q(k[s])} AS k{count}{extra} FROM {s} GROUP BY 1)", [f"{s}_.* EXCLUDE (k)"])
        keep = [c for c in cols[s] if c != k[s] and not (s == "b" and c in other_cols)]
        return (f"(SELECT {_q(k[s])} AS k, {', '.join(_q(c) for c in keep)} FROM {s})" if keep else
                f"(SELECT DISTINCT {_q(k[s])} AS k FROM {s})"), ([f"{s}_.* EXCLUDE (k)"] if keep else [])
    # The many-rows side's counts (e.g. taxa) come right after the key, then the single-row side's columns.
    order = sorted(("a", "b"), key=lambda s: out[s]["many"])
    pa, sa = part(order[0], [])
    pb, sb = part(order[1], cols[order[0]] if not out[order[1]]["many"] else [])
    summary_sql = (f"SELECT coalesce({order[0]}_.k, {order[1]}_.k) AS {_q(k['label'])}, {', '.join(sb + sa)}\n"
                   f"FROM {pa} {order[0]}_\nFULL OUTER JOIN {pb} {order[1]}_ ON {order[0]}_.k = {order[1]}_.k\nORDER BY 1")
    res = con.execute(summary_sql)
    out["summary"] = {"columns": [d[0] for d in res.description], "rows": res.fetchall()}

    # Row level: every column of both sides, the other side's duplicates prefixed.
    bsel = [f"b.{_q(c)} AS {_q(('b_' + c) if c in cols['a'] else c)}" for c in cols["b"] if c != k["b"]]
    joined_sql = (f"SELECT coalesce(a.{ka}, b.{kb}) AS {_q(k['a'])}, a.* EXCLUDE ({ka}), {', '.join(bsel)}\n"
                  f"FROM a FULL OUTER JOIN b ON a.{ka} = b.{kb}\nORDER BY 1")
    res = con.execute(joined_sql)
    out["joined"] = {"columns": [d[0] for d in res.description], "rows": res.fetchall()}
    out["sql"] = {"summary": summary_sql, "joined": joined_sql}
    for t in ("summary", "joined"):
        out[t]["rows"] = [[v.isoformat() if hasattr(v, "isoformat") else v for v in r] for r in out[t]["rows"]]
    return out
