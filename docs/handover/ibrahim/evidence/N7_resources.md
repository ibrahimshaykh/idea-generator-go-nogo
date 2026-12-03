## Measurement 2026-12-03T10:32:53Z  (idle)
NAME                            CPU(cores)   MEMORY(bytes)   
analyst-6fb9d88676-pbvp7        7m           90Mi            
gateway-98c6c859c-22w7d         34m          61Mi            
gateway-98c6c859c-4dzpg         34m          58Mi            
gateway-98c6c859c-6mk7n         46m          56Mi            
gateway-98c6c859c-m7qjg         42m          56Mi            
gateway-98c6c859c-rlgz9         36m          59Mi            
kb-7dc9d7585c-b4phx             9m           55Mi            
orchestrator-557b6fbd65-46l4g   42m          52Mi            
postgres-0                      35m          72Mi            
qdrant-0                        1m           101Mi           
redis-0                         33m          12Mi            
scorer-7fb67db84b-6x46p         8m           36Mi            
tools-78cc79c59c-96w5n          6m           35Mi            
validators-746fb9c79f-jwpph     10m          39Mi            
verdict-74f7dd9dd7-vhhw4        7m           33Mi            
verdict-74f7dd9dd7-ztbk5        8m           34Mi            

## after 200 thin-slice requests
NAME                            CPU(cores)   MEMORY(bytes)   
analyst-6fb9d88676-pbvp7        4m           90Mi            
gateway-98c6c859c-22w7d         21m          64Mi            
gateway-98c6c859c-4dzpg         25m          58Mi            
gateway-98c6c859c-6mk7n         21m          60Mi            
gateway-98c6c859c-m7qjg         25m          60Mi            
gateway-98c6c859c-rlgz9         116m         66Mi            
kb-7dc9d7585c-b4phx             42m          55Mi            
orchestrator-557b6fbd65-46l4g   141m         56Mi            
postgres-0                      122m         73Mi            
qdrant-0                        7m           102Mi           
redis-0                         18m          12Mi            
scorer-7fb67db84b-6x46p         24m          36Mi            
tools-78cc79c59c-96w5n          4m           35Mi            
validators-746fb9c79f-jwpph     8m           39Mi            
verdict-74f7dd9dd7-vhhw4        10m          33Mi            
verdict-74f7dd9dd7-ztbk5        8m           33Mi            

Rule: request = observed p50 rounded up to 10m/16Mi; limit = max(2 x request, observed peak x 1.3).
