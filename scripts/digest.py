#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Build a weekly coverage digest proposal; publication is handled by a separate job."""
import hashlib, json, os, re, sys, urllib.request
from datetime import datetime, timezone
from pathlib import Path
from analyze import Router

API="https://api.github.com"

def get_open_issues(repo,token):
    req=urllib.request.Request(f"{API}/repos/{repo}/issues?state=open&per_page=100&sort=updated&direction=desc",
      headers={"Authorization":"Bearer "+token,"Accept":"application/vnd.github+json","User-Agent":"GeoStudio-Digest"})
    with urllib.request.urlopen(req,timeout=25) as r: rows=json.loads(r.read(2_000_000))
    return [{"number":x["number"],"title":x["title"],"labels":[z["name"] for z in x.get("labels",[])],"url":x.get("html_url")} for x in rows if "pull_request" not in x]

def main():
    repo=os.environ["GITHUB_REPOSITORY"]
    token=os.environ["GITHUB_TOKEN"]
    state_path=Path(".github/analysis-state.json")
    state=json.loads(state_path.read_text()) if state_path.exists() else {"schema_version":1,"modules":{},"runs":[]}
    issues=get_open_issues(repo,token)
    router=Router.from_env()
    if not router.providers: raise RuntimeError("No provider configured for weekly digest")
    summary={"generated_at":datetime.now(timezone.utc).isoformat(),"modules_total":len(state.get("modules",{})),
      "modules":state.get("modules",{}),"recent_runs":state.get("runs",[])[-30:],"open_issues":issues}
    system=("Tu es responsable de la qualité du dépôt. Rédige un digest hebdomadaire concis, factuel et utile. "
      "N'invente aucun chiffre. Indique couverture observée, modules analysés, issues ouvertes auto-analysis, thèmes à approfondir "
      "et éventuels providers en erreur visibles dans les exécutions. Retourne JSON strict {title,body}.")
    answer,provider,model=router.complete([{"role":"system","content":system},
      {"role":"user","content":json.dumps(summary,ensure_ascii=False)[:24000]}],"reason")
    raw=answer.strip()
    a,b=raw.find("{"),raw.rfind("}")
    if a<0 or b<a: raise ValueError("digest provider did not return JSON")
    result=json.loads(raw[a:b+1])
    title=str(result.get("title","GeoStudio — digest hebdomadaire d'analyse")).strip()[:120]
    body=str(result.get("body","")).strip()
    if not title or len(body)<100: raise ValueError("digest output incomplete")
    fp=hashlib.sha256(("weekly-digest\n"+datetime.now(timezone.utc).strftime("%G-W%V")).encode()).hexdigest()[:20]
    body+=f"\n\n---\n**Fingerprint:** {fp}  \n**Provider/modèle:** {provider}/{model}"
    out={"theme":"digest","findings":[{"title":title,"body":body,"fingerprint":fp,"theme":"digest",
      "severity":"low","confidence":"high","effort":"small","labels":["auto-analysis","sev:low","conf:high","effort:small","theme:digest"]}],
      "provider_log":router.logs}
    Path("analysis-findings.json").write_text(json.dumps(out,ensure_ascii=False,indent=2)+"\n")
    with open(os.environ.get("GITHUB_STEP_SUMMARY","/dev/null"),"a") as f:
        f.write(f"\n## Weekly digest\n- Modules suivis: {len(state.get('modules',{}))}\n- Issues ouvertes: {len(issues)}\n- Provider: {provider}/{model}\n")
    return 0

if __name__=="__main__":
    try: raise SystemExit(main())
    except Exception as e:
        print(f"digest failed: {type(e).__name__}: {e}",file=sys.stderr)
        raise SystemExit(1)
