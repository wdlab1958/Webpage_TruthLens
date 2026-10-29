| # | Action | Code | Changed |
|---|---|---|---|
| 1 | `Init` |  | `active` = v1; `gen` = 0; `pc` = (w1 :> "idle" @@ w2 :> "idle"); `snap` = (w1 :> None @@ w2 :> None); `used` = (w1 :> {} @@ w2 :> {}); `cache` = (v1 :> None @@ v2 :> None); `returned` = (w1 :> {} @@ w2 :> {}); `flagged` = (w1 :> FALSE @@ w2 :> FALSE) |
| 2 | `Swap` | services/ai-core/src/core/ollama_client.py:294-311 | `active` = v2; `gen` = 1 |
| 3 | `StartMiss(w1)` | services/ai-core/src/agents/langgraph_orchestrator.py:2195-2206 | `pc` = (w1 :> "infer" @@ w2 :> "idle"); `snap` = (w1 :> v2 @@ w2 :> None) |
| 4 | `Infer(w1)` | services/ai-core/src/agents/langgraph_orchestrator.py:564-571 | `used` = (w1 :> {v2} @@ w2 :> {}) |
| 5 | `Infer(w1)` | services/ai-core/src/agents/langgraph_orchestrator.py:564-571 | `pc` = (w1 :> "put" @@ w2 :> "idle") |
| 6 | `PutCached(w1)` | services/ai-core/src/agents/langgraph_orchestrator.py:2267-2312 | `pc` = (w1 :> "done" @@ w2 :> "idle"); `cache` = (v1 :> None @@ v2 :> {v2}); `returned` = (w1 :> {v2} @@ w2 :> {}) |
| 7 | `StartHit(w2)` ⚠ | services/ai-core/src/agents/langgraph_orchestrator.py:2195-2206 | `pc` = (w1 :> "done" @@ w2 :> "done"); `snap` = (w1 :> v2 @@ w2 :> v2); `returned` = (w1 :> {v2} @@ w2 :> {v2}) |
