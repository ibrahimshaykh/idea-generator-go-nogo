Title:     Scorer: model ladder with a rule baseline, abstain at the end
Status:    Proposed
Context:   M10 needs a fine-tuned model with a hosted fallback. No model is trained and no hosted key is configured yet.
Options:   (1) wait for the model, (2) deploy a deterministic rubric scorer now and keep the ladder: local model, one retry, hosted, abstain
Decision:  Option 2. The deployed backend is rules@v1.
Why:       The whole Validate path runs on the cluster today, and the baseline is the comparison point for the trained model.
Cost:      The rule scores are crude. The local and hosted steps are tested only with fakes.
AI use:    Implementation drafted by AI. Members to record what they verified.
