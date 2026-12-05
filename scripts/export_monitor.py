#!/usr/bin/env python3
"""VisuAllSat 위성망 모니터 → 홈페이지 공개용 monitor.json 생성기.

사용법:
  python3 -I export_monitor.py <DB 덤프 폴더> <IFIC 파일 폴더> <출력 monitor.json>

- DB 덤프 폴더: ArtifactData list(out_dir=...)로 저장한 폴더.
  그 아래 as_received/, ific_published/, runs/, meta/, reports/, ific_schedule/ 가 있어야 한다.
- IFIC 파일 폴더: artifact 파일 data/ific/*.json 을 내려받은 폴더(3084.json, 3085.json ...).
- 출력은 공개 ITU 자료에서 나온 요약만 담는다(분석 메모·내부 앵커 등은 넣지 않음).
- As-Received 접수와 IFIC 공표는 따로 집계하며 합산하지 않는다.
"""
import collections
import glob
import json
import os
import sys
from datetime import datetime, timedelta, timezone

KST = timezone(timedelta(hours=9))
BANDS = [("L", 1000, 2000), ("S", 2000, 4000), ("C", 4000, 8000), ("X", 8000, 12000),
         ("Ku", 12000, 18000), ("Ka", 18000, 40000), ("Q/V", 40000, 75000), ("W", 75000, 110000)]
BAND_ORDER = ["VHF/UHF"] + [b[0] for b in BANDS]
IFIC_TYPE = {"A": "API", "C": "CR/C", "N": "통고"}
ACT = {"A": "신규", "M": "수정", "S": "삭제"}


def load_dir(root, name):
    out = {}
    for f in glob.glob(os.path.join(root, name, "*.json")):
        d = json.load(open(f, encoding="utf-8"))
        if isinstance(d, dict) and "data" in d and isinstance(d["data"], dict) and len(d) <= 4:
            d = d["data"]
        out[os.path.basename(f)[:-5]] = d
    return out


def ar_type(t):
    t = t or ""
    if t.startswith("Advance publication"):
        return "API"
    if t.startswith("Coordination Request"):
        return "CR/C"
    if t.startswith("Resubmission of Notification"):
        return "통고(재제출)"
    if t.startswith("Notification of Space Station"):
        return "통고(우주국)"
    if t.startswith("Notification of Earth Station"):
        return "통고(지구국)"
    if t.startswith("Res 49"):
        return "Res.49/552"
    if t.startswith("AP30B"):
        return "AP30B"
    if t.startswith("AP30"):
        return "AP30/30A"
    return t


def band_letters(ranges):
    found = set()
    for pair in ranges or []:
        try:
            lo, hi = float(pair[0]), float(pair[1])
        except (TypeError, ValueError, IndexError):
            continue
        if lo < 1000:
            found.add("VHF/UHF")
        for name, blo, bhi in BANDS:
            if lo < bhi and hi > blo:
                found.add(name)
    return [b for b in BAND_ORDER if b in found]


def main():
    db, ific_dir, out = sys.argv[1], sys.argv[2], sys.argv[3]
    now = datetime.now(timezone.utc)
    today = now.astimezone(KST).strftime("%Y-%m-%d")

    ar = load_dir(db, "as_received")
    pub = load_dir(db, "ific_published")
    runs = load_dir(db, "runs")
    meta = load_dir(db, "meta")
    reports = load_dir(db, "reports")
    sched = sorted(load_dir(db, "ific_schedule").values(), key=lambda s: s["date"])
    status = meta.get("status", {})

    last_ific = next((s for s in reversed(sched) if s["date"] <= today), None)
    next_ific = next((s for s in sched if s["date"] > today), None)

    ar_rows = sorted(ar.values(), key=lambda d: (d.get("registry_date", ""), d.get("reference", "")), reverse=True)
    ar_out = [{
        "ref": d.get("reference"), "adm": d.get("adm"), "name": d.get("sat_name"),
        "lon": d.get("long_nom") or "", "date": d.get("registry_date"),
        "type": ar_type(d.get("type")), "act": ACT.get(d.get("act"), d.get("act") or ""),
        "bands": band_letters(d.get("freq_bands")), "published": bool(d.get("published")),
        "ific": d.get("published_ific"),
    } for d in ar_rows[:30]]

    pub_rows = sorted(pub.values(), key=lambda d: (d.get("last_seen", ""), d.get("registry_date", ""), d.get("reference", "")), reverse=True)
    pub_out = [{
        "ref": d.get("reference"), "adm": d.get("adm"), "name": d.get("sat_name"),
        "lon": d.get("long_nom") or "", "date": d.get("registry_date"),
        "type": ar_type(d.get("type")), "act": ACT.get(d.get("act"), d.get("act") or ""),
        "ific": d.get("ific_no"),
    } for d in pub_rows[:30]]
    pub_out.sort(key=lambda r: (r["date"] or "", r["ref"] or ""), reverse=True)

    issues = []
    for f in sorted(glob.glob(os.path.join(ific_dir, "[0-9]*.json"))):
        j = json.load(open(f, encoding="utf-8"))
        ns = j.get("notices", [])
        types, adms, bands = collections.Counter(), collections.Counter(), collections.Counter()
        gso = kor = 0
        for n in ns:
            ntf, prov = n[4] or "", n[8] or ""
            types["Res.49" if ntf == "U" or "RS49" in prov else IFIC_TYPE.get(ntf, ntf or "기타")] += 1
            adms[n[1]] += 1
            gso += 1 if n[3] else 0
            kor += 1 if n[1] == "KOR" else 0
            for b in band_letters(n[9]):
                bands[b] += 1
        issues.append({
            "no": j.get("ific_no"), "date": j.get("ific_date"), "total": len(ns),
            "types": dict(types.most_common()), "top_adm": adms.most_common(6),
            "gso": gso, "non_gso": len(ns) - gso, "kor": kor,
            "bands": [[b, bands[b]] for b in BAND_ORDER if bands[b]],
        })
    issues.sort(key=lambda i: i["no"] or 0, reverse=True)

    run_out = sorted(({"at": r.get("at"), "source": r.get("source"), "status": r.get("status"),
                       "new": r.get("new_count"), "note": r.get("note")} for r in runs.values()),
                     key=lambda r: (r["at"] or "", r["source"] or ""), reverse=True)[:8]

    rep = None
    if reports:
        r = reports[max(reports, key=lambda k: int(k) if k.isdigit() else 0)]
        rep = {k: r.get(k) for k in ("ific_no", "ific_date", "prev_ific_date", "generated_at", "coverage", "summary")}

    doc = {
        "schema": 1,
        "generated_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "status": {k: status.get(k) for k in ("ar_status", "ar_last_success", "ar_last_new", "ar_coverage",
                                              "ific_status", "ific_last_success", "ific_last_new", "ific_coverage")},
        "last_ific": last_ific, "next_ific": next_ific,
        "totals": {
            "as_received": len(ar),
            "as_received_published": sum(1 for d in ar.values() if d.get("published")),
            "as_received_kor": sum(1 for d in ar.values() if d.get("adm") == "KOR"),
            "ific_published_list": len(pub),
            "ific_issues": [i["no"] for i in issues],
        },
        "report": rep,
        "ific_issues": issues,
        "as_received": ar_out,
        "ific_published": pub_out,
        "runs": run_out,
        "sources": {
            "as_received": "https://www.itu.int/ITU-R/space/asreceived/Publication/AsReceived",
            "published": "https://www.itu.int/ITU-R/space/asreceived/Publication/PublishedInBrific",
            "brific": "https://www.itu.int/en/ITU-R/space/Pages/brificSchedule.aspx",
        },
    }
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, ensure_ascii=False, separators=(",", ":"))
    print(f"monitor.json: AR {len(ar)}건, 공표목록 {len(pub)}건, IFIC {len(issues)}개 호, runs {len(run_out)}")


if __name__ == "__main__":
    main()
