Title:     Keyword search: OR of the rarest lexemes with a candidate budget
Status:    Proposed
Context:   Ranking every chunk that matches any query word took 11 to 15 s on the cluster.
Options:   (1) websearch_to_tsquery with implicit AND, (2) OR of all words, (3) OR of at most 8 of the rarest lexemes, about 700 candidates
Decision:  Option 3.
Why:       Option 1 returns nothing for long queries and option 2 is too slow. Option 3 answers in 0.07 to 0.6 s.
Cost:      Chunks that match only common words are not ranked by keyword search; dense search still can find them.
AI use:    Implementation and timing by AI. Members to record what they verified.
