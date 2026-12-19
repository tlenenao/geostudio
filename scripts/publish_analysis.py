#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Publish only validated reviewer findings; no model or repository code runs here."""
import json, os, re, sys, urllib.error, urllib.parse, urllib.request
from pathlib import Path

API="https://api.github.com"
FP=re.compile(r"^[0-9a-f]{20}$")
ALLOWED={"auto-analysis"}
ALLOWED_SEV={"sev:critical","sev:high","sev:medium","sev:low"}
ALLOWED_CONF={"conf:high","conf:medium","conf:low"}
ALLOWED_EFFORT={"effort:small","effort:medium","effort:large"}
THEMES={"theme:bugs","theme:tests","theme:debt","theme:security","theme:performance","theme:docs","theme:dx-ci","theme:geo-watch","theme:digest"}

def request(path,token,method="GET",payload=None):
    data=None if payload is None else json.dumps(payload).encode()
    req=urllib.request.Request(API+path,data=data,method=method,headers={
      "Authorization":"Bearer "+token,"Accept":"application/vnd.github+json",
      "X-GitHub-Api-Version":"2022-11-28","Content-Type":"application/json","User-Agent":"GeoStudio-Auditor"})
    with urllib.request.urlopen(req,timeout=25) as r:
        raw=r.read(12_000_000)
        return json.loads(raw) if raw else {}

def known_fingerprints(repo,token):
    found=set()
    page=1
    while True:
        rows=request(f"/repos/{repo}/issues?state=all&per_page=100&page={page}",token)
        if not rows: break
        for issue in rows:
            if "pull_request" in issue: continue
            body=issue.get("body") or ""
            for match in re.findall(r"Fingerprint:\s*([0-9a-f]{20})",body,re.I):
                found.add(match.lower())
        if len(rows)<100: break
        page+=1
    return found

def ensure_labels(repo,token,labels):
    existing=request(f"/repos/{repo}/labels?per_page=100",token)
    names={x["name"] for x in existing}
    for label in labels:
        if label not in names:
            try: request(f"/repos/{repo}/labels",token,"POST",{"name":label,"color":"ededed"})
            except urllib.error.HTTPError as e:
                if e.code not in (422,): raise

def is_independently_verified(item):
    if not isinstance(item,dict):
        return False
    exploration=item.get("exploration")
    verification=item.get("verification")
    return (
        isinstance(exploration,dict)
        and isinstance(verification,dict)
        and verification.get("mode")=="independent"
        and bool(exploration.get("provider"))
        and bool(verification.get("provider"))
        and exploration.get("provider")!=verification.get("provider")
    )


def is_valid_digest(item):
    if not isinstance(item, dict):
        return False
    title = item.get("title")
    body = item.get("body")
    return (
        item.get("theme") == "digest"
        and item.get("severity") == "low"
        and item.get("confidence") == "high"
        and item.get("effort") == "small"
        and isinstance(title, str)
        and 0 < len(title.strip()) <= 120
        and isinstance(body, str)
        and len(body.strip()) >= 100
        and isinstance(item.get("fingerprint"), str)
        and FP.fullmatch(item["fingerprint"].lower()) is not None
    )


def publishable_findings(findings, mode="finding"):
    if mode == "digest":
        if len(findings) != 1 or not is_valid_digest(findings[0]):
            raise ValueError("digest mode requires exactly one valid weekly digest")
        return findings
    if mode != "finding":
        raise ValueError(f"unsupported publication mode: {mode}")
    return [item for item in findings if is_independently_verified(item)]


def main():
    source=Path(os.getenv("FINDINGS_FILE","analysis-findings.json"))
    data=json.loads(source.read_text(encoding="utf-8"))
    repo=os.environ["GITHUB_REPOSITORY"]
    token=os.environ["GITHUB_TOKEN"]
    raw_findings=data.get("findings",[])
    if not isinstance(raw_findings,list): raise ValueError("findings must be a list")
    if len(raw_findings)>3: raise ValueError("more than three findings refused")
    mode=os.getenv("PUBLISH_MODE","finding").strip().lower()
    if mode == "digest" and data.get("theme") != "digest":
        raise ValueError("digest publication requires a digest artifact")
    findings=publishable_findings(raw_findings, mode=mode)
    withheld=len(raw_findings)-len(findings)
    if withheld:
        print(f"Withheld {withheld} finding(s): independent second-provider verification is required.")
    if not findings:
        print("No independently verified findings; successful no-op.")
        return 0
    known=known_fingerprints(repo,token)
    created=0
    for item in findings:
        if not isinstance(item,dict): continue
        title=str(item.get("title","")).strip()
        body=str(item.get("body","")).strip()
        fp=str(item.get("fingerprint","")).lower()
        if not title or len(title)>120 or len(body)<100 or not FP.fullmatch(fp): continue
        if fp in known:
            print("Duplicate skipped: "+fp)
            continue
        labels=item.get("labels",[])
        safe=[x for x in labels if x in ALLOWED or x in ALLOWED_SEV or x in ALLOWED_CONF or x in ALLOWED_EFFORT or x in THEMES]
        required={"auto-analysis","sev:"+str(item.get("severity","medium")),"conf:"+str(item.get("confidence","medium")),
                  "effort:"+str(item.get("effort","medium")),"theme:"+str(item.get("theme",data.get("theme","bugs")))}
        safe=sorted(set(safe)|required)
        if not all(x in ALLOWED or x in ALLOWED_SEV or x in ALLOWED_CONF or x in ALLOWED_EFFORT or x in THEMES for x in safe):
            raise ValueError("unapproved label")
        ensure_labels(repo,token,safe)
        result=request(f"/repos/{repo}/issues",token,"POST",{"title":title,"body":body,"labels":safe})
        print(f"Created issue #{result.get('number')}: {title}")
        known.add(fp)
        created+=1
    print(f"Publication complete: {created} issue(s) created.")
    return 0

if __name__=="__main__":
    try: raise SystemExit(main())
    except Exception as e:
        print(f"publication failed: {type(e).__name__}: {e}",file=sys.stderr)
        raise SystemExit(1)
