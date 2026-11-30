## What and why
<!-- one purpose per PR; link the issue -->
Closes #

## Checklist
- [ ] Title follows conventional commits (`feat(scope): ...`) -- `joint:` prefix for joint/frozen paths
- [ ] Branch is `feat|fix|test|chore|docs/...` (owned paths) or `joint/...`
- [ ] Ownership table pasted from `python scripts/check_ownership.py` (no other-member or unmatched paths)
- [ ] Tests added and registered in my `eval/test_targets_stream_*.txt` (workflow YAML untouched)
- [ ] Thin slice still green (`make thin-slice`)
- [ ] Own tracker ticked with evidence; handover note updated if a module finished
- [ ] AI-usage log row added if AI wrote code
- [ ] No secrets, no generated artefacts, no large weights

## Ownership table
```
paste output here
```
