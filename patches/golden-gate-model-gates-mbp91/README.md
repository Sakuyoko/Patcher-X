# golden-gate-model-gates-mbp91

Takes the MacBookPro9,1 off 27.x's unsupported-model lists for Sidecar, AirPlay to Mac and Continuity Camera (pack
`mbp91`). The OS layer names no Mac (S15), so the model and its new name are platform data: `pipeline/targets/mbp91.json`
`"platform_data": {"model_gates": {"renamed": "NacBookPro9,1"}}`.

## How it works

[golden-gate-userspace](../golden-gate-userspace/README.md)'s cryptex build makes the edit, model-neutral: its
`src/model_gates.py` reads the target's model (`HAO_TARGET_MODEL`) and `model_gates` (`HAO_TARGET_DATA`). In each
listed image it renames that model's one entry in place, then re-signs the changed cache pages. A target without
`model_gates`, such as the generic image, gets no edit.

This recipe holds the declaration. `edits/cache-01.json`, with `when_target: model_gates`, lists the three sites with
their bytes and reasons, keyed by the Apple original of `dyld_shared_cache_x86_64.01`. Its hook does nothing: the edit
is already made by the time it runs. The two recipes' declarations on that file are a ledger chain
(`pipeline/ledger-expected.json`).

## Verify

- `python3.14 -I -B -m unittest discover -s patches/golden-gate-model-gates-mbp91/tests`. With USERSPACE_X86_CACHE (a
  26B131 x86_64 cache folder), the declared sites equal what userspace's planner makes for this target.
- On the Mac: Sidecar, AirPlay to Mac and Continuity Camera offer this Mac, as before the split. A 9,2 image built
  after the split is byte-identical to one built before (builder's image compare).

## Validation

NEEDS VALIDATION: the declared sites are the 9,2's (the only 26B131 x86_64 cache either repository has harvested), so
this recipe is an experiment until a 9,1 build's `edits` reproduce them against this target's cache and a boot shows
the three features. golden-gate-userspace's planner recomputes the sites per build and refuses a cache whose sites are
not the model's, so a wrong-site build cannot install.

## Revisions
- r1 2026-11-17 New (GEN1) for this model: golden-gate-userspace's model-gates edit, declared for the MacBookPro9,1 and its new name (pack mbp91, pipeline/targets/mbp91.json's platform_data).
