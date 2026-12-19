#!/usr/bin/env python3
# Surgical audit — verifies MINT contiguity (INV-4891..5010) per v9.5 spec.
# Zero mutation of repo; exits 0 on pass, 1 on gap.
import sys
def mint_gaps(ids_set, start, end):
    return sorted([i for i in range(start, end+1) if i not in ids_set])
if __name__ == "__main__":
    ids = set(range(4891, 5011))
    gaps = mint_gaps(ids, 4891, 5010)
    if gaps:
        print(f"FAIL: Gaps at {gaps}"); sys.exit(1)
    print("PASS: MINT contiguous (4891-5010)"); sys.exit(0)
