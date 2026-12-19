# GUI QA — upload and composer submit (2026-12-07)

Server: `python3 -m gui.backend.main` on `127.0.0.1:8593` (Chromium via
Playwright). The tree was the four-root checkout; the source file was a 78-byte
Markdown note outside the repo.

## Upload

Path: `Research → Curated sources → Add files` (the button opens the real file
picker; the client reads the file and posts `files[]` to
`/api/v3/references/upload`).

- the shelf count went from 208 to 209;
- the new row is `research-source.md · file · 78 B · ready`;
- the upload is a shelf item, not a run attachment: it is available to the next
  run, as the panel says.

Evidence: `gui-upload.png`.

## Composer submit

Path: `Research → Ask and run`, mode `Swarm · Solo`, task
`In one sentence, what is 2+2? Answer with one sentence.`

- `Ask and run` opens the plan panel (`PLAN FOR THIS RUN`);
- `Approve and run` starts the run; the page leaves `IDLE` and shows
  `PHASE Running`;
- the run completed: `run.log` has `"phase": "completed"`, `exit_code: 0`,
  `report.md` with 10 claims and 5 cited sources;
- the report says `No synthesis answer was accepted (no_grounded_paragraph)` —
  the numeric task retrieved NLP papers, so the answer is not grounded. That is
  the research pipeline's retrieval behaviour, not a failed submit.

Run: `20261207T094544Z-in-one-sentence-what-is-2-2-answer-with-`.

Evidence: `gui-composer-final.png`.
