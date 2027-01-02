# Final-output modal — measured captures (2026-11-25)

Chromium 1600×1000 against the source console on `127.0.0.1:8601`, reading the
recorded creatine task.

- `01-text.png`: the text shape. Dialog 960×664, six synthesis paragraphs and
  eleven clickable claim pills; initial page load opens **0** modals.
- `02-animation.png`: a temporary self-contained canvas deliverable named
  `final_output.html`. The sandboxed frame ran its inline script under its own
  CSP and reported its height back (532 px); no page or CSP errors.

A synthetic `pf:research-state` sequence confirmed the trigger: a `running`
frame opens **0** modals; the following `completed` frame opens **1**. The
header button reopens it after close.
