# Unified edge-case matrix v9.2 (PART 273, 10 synthesized rows + purge rows)

| ID | Feature | Case | Behaviour | Verified by |
| E-01 | PART 264 Host-Integration | Env var spoof attempt | Service-held state authoritative | tests/test_v92/test_host_integration_contract.py |
| E-02 | PART 265 Filter | Mode change mid-task | Restarts at current layer | tests/test_v92/test_progressive_filter.py |
| E-03 | PART 266 Gate | Non-paper artifact | Gate skipped (ran=false) | tests/test_v92/test_paper_grounding.py |
| E-04 | PART 267 CLM | Context hash mismatch | Audit hash_mismatch; no abort | tests/test_v92/test_clm.py |
| E-05 | PART 268 Memory | Unbounded disk growth | Retention policy enforces deletion | tests/test_v92/test_memory.py |
| E-06 | PART 269 WikiSkill | Unknown claim_class | Treated as weakest; ranked last | tests/test_v92/test_wikiskill.py |
| E-07 | PART 270 Hygiene | Placeholders in executable path | FAIL closed | scripts/agent_pool_audit.py |
| E-08 | PART 271 UI/UX | Missing panel state | All five states defined | tests/test_v92/test_gui.py |
| E-09 | PART 272 ASD-STE100 | Non-prose artifact | Score null; never gates | tests/test_v92/test_asd.py |
| E-10 | PART 273 Matrix | Unmatched feature | Zero unmatched allowed | docs/audit/unified_edge_case_matrix_v9.2.md |
| PURGE-01 | Purge | Banned name in pool | validate_pool refuses | tests/test_v92/test_purge.py |
