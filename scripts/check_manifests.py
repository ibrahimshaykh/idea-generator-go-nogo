#!/usr/bin/env python3
"""Policy check over k8s/*.yaml: every workload has liveness+readiness probes (Deployments/StatefulSets), requests AND limits,
non-root, and an image that is pinned (never `:latest`, never untagged). Deployments use RollingUpdate maxUnavailable 0."""

import sys
from pathlib import Path

import yaml

errors: list[str] = []
for f in sorted([*Path("k8s").glob("*.yaml"), *Path("k8s/_shared").glob("*.yaml")]):
    for doc in yaml.safe_load_all(f.read_text(encoding="utf-8")):
        if not doc or doc.get("kind") not in ("Deployment", "StatefulSet", "CronJob", "Job"):
            continue
        kind, name = doc["kind"], doc["metadata"]["name"]
        spec = doc["spec"]
        if kind == "CronJob":
            spec = spec["jobTemplate"]["spec"]
        pod = spec["template"]["spec"]
        sc = pod.get("securityContext", {})
        for c in pod["containers"]:
            tag = f"{f}:{kind}/{name}/{c['name']}"
            img = c["image"]
            if ":" not in img.split("/")[-1] or img.endswith(":latest"):
                errors.append(f"{tag}: image '{img}' must be pinned and never only latest")
            if kind in ("Deployment", "StatefulSet"):
                for p in ("livenessProbe", "readinessProbe"):
                    if p not in c:
                        errors.append(f"{tag}: missing {p}")
            res = c.get("resources", {})
            if not (res.get("requests") and res.get("limits")):
                errors.append(f"{tag}: requests AND limits required")
            csc = c.get("securityContext", {})
            if not (sc.get("runAsNonRoot") or csc.get("runAsNonRoot")):
                errors.append(f"{tag}: runAsNonRoot must be true")
        if kind == "Deployment":
            ru = spec.get("strategy", {}).get("rollingUpdate", {})
            if spec.get("strategy", {}).get("type") != "RollingUpdate" or str(ru.get("maxUnavailable")) != "0":
                errors.append(f"{f}:{name}: strategy must be RollingUpdate with maxUnavailable 0")
if errors:
    print("\n".join(errors))
    sys.exit(1)
print("manifest policy OK")
