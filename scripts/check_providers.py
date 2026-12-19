#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Smoke-test configured OpenAI-compatible inference providers without printing secrets."""
import json, os, sys, urllib.error, urllib.request
from analyze import Router

def main():
    router=Router.from_env()
    if not router.providers:
        print("No provider configured.")
        return 1
    prompt=[{"role":"user","content":"Reply with exactly: PROVIDER_OK"}]
    ok=0
    for p in router.providers:
        body=json.dumps({"model":p.model,"messages":prompt,"temperature":0,"max_tokens":64}).encode()
        req=urllib.request.Request(p.url.rstrip("/")+"/chat/completions",data=body,method="POST",
            headers={"Content-Type":"application/json","User-Agent":"GeoStudio-Provider-Check"})
        if p.key:
            req.add_header("Authorization","Bearer "+p.key)
        try:
            with urllib.request.urlopen(req,timeout=35) as response:
                data=json.loads(response.read(1_000_000))
            answer=data.get("choices",[{}])[0].get("message",{}).get("content","")
            if not answer:
                raise ValueError("empty completion")
            usage=data.get("usage") or {}
            print(f"OK   {p.name:14} model={p.model} prompt={usage.get('prompt_tokens','?')} completion={usage.get('completion_tokens','?')}")
            ok+=1
        except urllib.error.HTTPError as e:
            detail=e.read(500).decode("utf-8","replace").replace("\n"," ")
            print(f"FAIL {p.name:14} HTTP {e.code}: {detail}")
        except Exception as e:
            print(f"FAIL {p.name:14} {type(e).__name__}: {e}")
    print(f"\n{ok}/{len(router.providers)} providers passed.")
    return 0 if ok else 1

if __name__=="__main__":
    raise SystemExit(main())
