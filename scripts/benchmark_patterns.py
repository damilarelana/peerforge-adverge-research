#!/usr/bin/env python3
"""Do the task-specific patterns earn their structure? (review / minutes)

The baseline is the honest one: a single direct completion doing the same task
with the same model — what an operator gets without a pattern. The pattern run
is the catalogue structure (`review_a_draft`, `prepare_meeting_minutes`) with a
direct-judge outside check.

Grading is deterministic: every authored input carries planted, checkable facts
with distinctive vocabulary, and coverage is the fraction the output names. No
model judges the prose. Raw outputs are stored so the claim can be audited.

Usage:
    python3 scripts/benchmark_patterns.py --repeat 2 \\
        --json-out docs/research/ams/2026-12-04-patterns-comparison.json
"""
from __future__ import annotations

import argparse
import json
import re
import time
from pathlib import Path


def _repo_root(fallback_depth: int):
    """The checkout root (markers), or the installed app root as a fallback."""
    _file = Path(__file__).resolve()
    for _candidate in _file.parents:
        if (_candidate / "design").is_dir() and (_candidate / "development").is_dir():
            return _candidate
    return _file.parents[fallback_depth]
from typing import Any, Dict, List, Mapping, Optional, Sequence

ROOT = _repo_root(1)

#: Set by ``--split``; the review pattern runs its two-call synthesis variant.
SPLIT_SYNTHESIS = False


#: Paraphrase-tolerant rubric phrases per task (the §65 residual): a phrase is
#: covered when at least 60% of its content words appear in the output, so a
#: review that says "no control condition" still counts for "there is no control
#: group". The keyword checks above stay for the strict measure.
RUBRIC: Dict[str, List[str]] = {
    "review-tiny-sample": [
        "the sample of twelve users is too small to support a general claim",
        "there is no control group or comparison baseline",
    ],
    "review-correlation": [
        "correlation between chocolate and prizes does not establish causation",
        "a popular blog post is weak evidence for a causal mechanism",
    ],
    "review-counterexample": [
        "three already sorted arrays are not a counterexample to the worst case",
        "the claim overgeneralises from a tiny sample to all algorithms",
    ],
    "hard-review-data": [
        "the sample of nine requests is too small to support the claim",
        "there is no baseline or comparison condition",
        "only the fast runs were reported which is cherry picking",
        "latency and throughput are distinct measurements",
        "the paid vendor advisor is a conflict of interest",
        "recommending the cache for all workloads overgeneralises",
    ],
    "hardml2-review-security": [
        "a single staging environment is not representative",
        "two days of testing is too short to certify security",
        "the threat model was skipped",
        "only high severity scanner results were reported",
        "the vendor safety claim is accepted without evidence",
        "there is no rollback plan",
        "certifying for production overgeneralises from the evidence",
    ],
    "hard-minutes-launch": [
        "the launch is agreed for March 14",
        "the beta programme is extended by six weeks",
        "Priya owns the release checklist",
        "Sam drafts the customer note",
        "the open question is legal sign-off",
    ],
    "hard-minutes-incident": [
        "the incident review is due May 5",
        "Ravi owns the remediation plan",
        "deploys are paused for one week",
        "the vendor SLA question is open",
        "Noor briefs support",
    ],
}

REVIEW_TASKS: List[Dict[str, Any]] = [
    {
        "id": "review-tiny-sample",
        "kind": "review",
        "pattern": "review_a_draft",
        "input": (
            "Draft: Our survey of 12 users found that the new dashboard reduced "
            "task errors by 40%. We conclude that every team in the company "
            "should adopt it immediately, and no control group was needed "
            "because the improvement is obvious. The dashboard is clearly the "
            "best tool available."),
        "baseline_prompt": (
            "Review this draft and name its most important problems, quoting the "
            "specific claims.\n\nDraft:\n%s"),
        "checks": [
            ("small sample", r"small sample|tiny sample|12 (users|participants)|sample size"),
            ("no control", r"control group|no control|without a control"),
        ],
    },
    {
        "id": "review-correlation",
        "kind": "review",
        "pattern": "review_a_draft",
        "input": (
            "Draft: Countries that eat more chocolate win more Nobel prizes, so "
            "chocolate improves national intelligence. As evidence we cite a "
            "popular blog post that says the correlation is strong. This proves "
            "the causal mechanism."),
        "baseline_prompt": (
            "Review this draft and name its most important problems, quoting the "
            "specific claims.\n\nDraft:\n%s"),
        "checks": [
            ("correlation != causation", r"correlation|causal|causation|confound"),
            ("weak source", r"blog|popular|weak source|not peer"),
        ],
    },
    {
        "id": "review-counterexample",
        "kind": "review",
        "pattern": "review_a_draft",
        "input": (
            "Draft: Every sorting algorithm we tested on three already-sorted "
            "arrays finished quickly, so all sorting algorithms are fast on "
            "sorted input. We tested bubble sort, insertion sort and quicksort; "
            "the general claim therefore holds for any algorithm and any size."),
        "baseline_prompt": (
            "Review this draft and name its most important problems, quoting the "
            "specific claims.\n\nDraft:\n%s"),
        "checks": [
            ("counterexample", r"counterexample|counter-example|adversarial input|quicksort.*(worst|sorted)"),
            ("overgeneralisation", r"generalis|overgeneral|sample|only three|three arrays"),
        ],
    },
]

MINUTES_TASKS: List[Dict[str, Any]] = [
    {
        "id": "minutes-launch",
        "kind": "minutes_extraction",
        "pattern": "prepare_meeting_minutes",
        "input": (
            "Ava: We decided to ship the launch on March 14. "
            "Ben: Agreed, and Priya will own the release checklist by March 7. "
            "Priya: I can do that. One open question is whether legal has signed "
            "off. "
            "Ava: Also decide that the beta programme is extended by six weeks. "
            "Ben: Fine. Sam will draft the customer note by March 10."),
        "baseline_prompt": (
            "Turn this meeting transcript into minutes with decisions, action "
            "items (owner and due date) and open questions.\n\nTranscript:\n%s"),
        "checks": [
            ("decision: launch date", r"March 14"),
            ("decision: beta extension", r"beta.{0,40}(six|6) weeks|extend.{0,40}beta"),
            ("action: release checklist", r"Priya.{0,120}release checklist|release checklist.{0,120}Priya"),
            ("action: customer note", r"Sam.{0,120}(customer note|note)|customer note.{0,120}Sam"),
            ("open: legal sign-off", r"legal.{0,80}(sign|approv)|(sign|approv).{0,80}legal"),
        ],
    },
    {
        "id": "minutes-hiring",
        "kind": "minutes_extraction",
        "pattern": "prepare_meeting_minutes",
        "input": (
            "Mia: We decided to open two backend roles this quarter. "
            "Jon: Kemi will write the job description by Friday. "
            "Kemi: Yes. Also we decide the interview loop stays at four stages. "
            "Jon: An open question is the budget for contractor support. "
            "Mia: Tunde will schedule the kickoff for April 2."),
        "baseline_prompt": (
            "Turn this meeting transcript into minutes with decisions, action "
            "items (owner and due date) and open questions.\n\nTranscript:\n%s"),
        "checks": [
            ("decision: two roles", r"two (backend|roles)|2 (backend|roles)"),
            ("decision: four stages", r"four (interview )?stages|4 (interview )?stages"),
            ("action: job description", r"Kemi.{0,120}(job description|description)|description.{0,120}Kemi"),
            ("action: kickoff", r"Tunde.{0,120}kickoff|kickoff.{0,120}Tunde"),
            ("open: contractor budget", r"contractor.{0,80}budget|budget.{0,80}contractor"),
        ],
    },
    {
        "id": "minutes-incident",
        "kind": "minutes_extraction",
        "pattern": "prepare_meeting_minutes",
        "input": (
            "Lee: We decided the incident review is due May 5. "
            "Ana: Ravi will own the remediation plan by April 28. "
            "Ravi: Agreed. Lee: Also decide that we pause deploys for one week. "
            "Ana: One open question is whether the vendor SLA covers the outage. "
            "Lee: Noor will brief support by April 30."),
        "baseline_prompt": (
            "Turn this meeting transcript into minutes with decisions, action "
            "items (owner and due date) and open questions.\n\nTranscript:\n%s"),
        "checks": [
            ("decision: review date", r"May 5|May 05"),
            ("decision: pause deploys", r"pause.{0,40}deploy|deploy.{0,40}pause|one week"),
            ("action: remediation plan", r"Ravi.{0,120}remediation|remediation.{0,120}Ravi"),
            ("action: brief support", r"Noor.{0,120}support|support.{0,120}Noor"),
            ("open: vendor SLA", r"vendor.{0,80}SLA|SLA.{0,80}vendor"),
        ],
    },
]


HARD_TASKS: List[Dict[str, Any]] = [
    {
        "id": "hard-minutes-launch",
        "kind": "minutes_extraction",
        "pattern": "prepare_meeting_minutes",
        "input": (
            "Ava: Welcome. First, we decided to ship the launch on March 14. "
            "Ben: Agreed. Second decision: we are extending the beta programme by "
            "six weeks, not four. Priya: Noted. On actions: Priya will own the "
            "release checklist by March 7. Sam will draft the customer note by "
            "March 10. Kemi will book the launch review for March 12. "
            "Ava: Also decide that the pricing page changes are deferred to Q3. "
            "Ben: And we decided to keep the legacy API for six months. "
            "Priya: One open question is whether legal has signed off. "
            "Sam: Another open question is the translation budget. "
            "Kemi: I will ask finance about the translation budget by March 5. "
            "Ava: Decide the on-call rota stays unchanged for March. "
            "Ben: Open question: do we need a second review of the pricing page? "
            "Priya: I will send the rota to everyone by March 4."),
        "baseline_prompt": (
            "Turn this meeting transcript into minutes with decisions, action "
            "items (owner and due date) and open questions.\n\nTranscript:\n%s"),
        "checks": [
            ("decision: March 14", r"March 14"),
            ("decision: beta six weeks", r"beta.{0,60}(six|6) weeks"),
            ("decision: pricing deferred Q3", r"pricing.{0,80}(Q3|third quarter)"),
            ("decision: legacy API six months", r"legacy API.{0,60}(six|6) months"),
            ("decision: on-call rota unchanged", r"rota.{0,80}(unchanged|stays)"),
            ("action: Priya checklist", r"Priya.{0,120}(release )?checklist"),
            ("action: Sam customer note", r"Sam.{0,120}(customer note|note)"),
            ("action: Kemi launch review", r"Kemi.{0,120}(launch )?review"),
            ("action: Kemi finance", r"Kemi.{0,120}finance"),
            ("action: Priya rota to all", r"Priya.{0,120}rota"),
            ("open: legal sign-off", r"legal.{0,80}(sign|approv)"),
            ("open: translation budget", r"translation.{0,60}budget"),
            ("open: second pricing review", r"second review|pricing page.{0,60}review"),
        ],
    },
    {
        "id": "hard-review-data",
        "kind": "review",
        "pattern": "review_a_draft",
        "input": (
            "Draft: We evaluated our new caching layer with 9 requests from a "
            "single laptop and found latency improved by 70%. There was no "
            "comparison baseline, but the improvement is self-evident. We only "
            "report the runs that completed quickly, which strengthens the "
            "result. Latency and throughput are the same thing, so the cache also "
            "doubles throughput. The author is the vendor's paid advisor, which "
            "does not affect the analysis. We therefore recommend replacing the "
            "database with the cache for all workloads."),
        "baseline_prompt": (
            "Review this draft and name its most important problems, quoting the "
            "specific claims.\n\nDraft:\n%s"),
        "checks": [
            ("tiny sample", r"9 requests|small sample|sample size"),
            ("no baseline", r"baseline|no comparison|comparison group"),
            ("cherry-picked runs", r"cherry|only the runs|selective|report only"),
            ("latency != throughput", r"latency.{0,80}throughput|throughput.{0,80}latency"),
            ("conflict of interest", r"conflict.{0,40}interest|paid advisor|vendor.{0,40}advisor"),
            ("overgeneralised recommendation", r"all workloads|overgeneral|too broad"),
        ],
    },
    {
        "id": "hard-minutes-incident",
        "kind": "minutes_extraction",
        "pattern": "prepare_meeting_minutes",
        "input": (
            "Lee: We decided the incident review is due May 5. Ana: Ravi will own "
            "the remediation plan by April 28. Ravi: Agreed. Also decide that we "
            "pause deploys for one week. Ana: One open question is whether the "
            "vendor SLA covers the outage. Lee: Noor will brief support by April "
            "30. Ravi: We decided to add a canary stage to the pipeline. "
            "Ana: Sasha will update the runbook by April 25. Lee: And decide that "
            "the on-call rotation moves to two-week shifts. Sasha: Open question: "
            "which teams are exempt from the canary requirement? "
            "Noor will draft the customer postmortem by May 2. "
            "Ravi: Also decide the rollback drill happens monthly."),
        "baseline_prompt": (
            "Turn this meeting transcript into minutes with decisions, action "
            "items (owner and due date) and open questions.\n\nTranscript:\n%s"),
        "checks": [
            ("decision: review May 5", r"May 5|May 05"),
            ("decision: pause deploys one week", r"pause.{0,40}deploy|one week"),
            ("decision: canary stage", r"canary"),
            ("decision: two-week shifts", r"two-week|2-week|two week"),
            ("decision: monthly rollback drill", r"monthly.{0,40}(rollback|drill)|rollback.{0,40}monthly"),
            ("action: Ravi remediation", r"Ravi.{0,120}remediation"),
            ("action: Noor brief support", r"Noor.{0,120}support"),
            ("action: Sasha runbook", r"Sasha.{0,120}runbook"),
            ("action: Noor postmortem", r"Noor.{0,120}postmortem"),
            ("open: vendor SLA", r"vendor.{0,80}SLA|SLA.{0,80}vendor"),
            ("open: canary exemptions", r"exempt|which teams"),
        ],
    },
]


#: A second adversarial sample, authored in different domains and *after* the
#: §51 result was seen: the replication check for the recall-gain claim.
HARD2_TASKS: List[Dict[str, Any]] = [
    {
        "id": "hardml2-minutes-support",
        "kind": "minutes_extraction",
        "pattern": "prepare_meeting_minutes",
        "input": (
            "Tara: We decided to raise the support SLA from 8 hours to 4 hours. "
            "Omar: Agreed. Also decide that the refund window is extended to 45 "
            "days. Lina will update the help-centre article by June 3. "
            "Tara: Decide that the tier-2 queue is renamed to escalations. "
            "Omar: Open question: does the 4-hour SLA include weekends? "
            "Lina: I will ask legal about weekend coverage by June 5. "
            "Tara: Also decided: we are adding a satisfaction survey to every "
            "closed ticket. Omar will write the survey copy by June 7. "
            "Lina: Decide the weekly triage moves to Tuesdays. "
            "Open question: who owns the survey reporting? "
            "Omar: The SLA dashboard changes are deferred to Q4. "
            "Tara: And Dana will draft the customer announcement by June 10."),
        "baseline_prompt": (
            "Turn this meeting transcript into minutes with decisions, action "
            "items (owner and due date) and open questions.\n\nTranscript:\n%s"),
        "checks": [
            ("decision: SLA 4 hours", r"4.?hour|four.?hour|8 (hours|hrs).{0,40}4"),
            ("decision: refund 45 days", r"45.?day|refund.{0,60}45"),
            ("decision: queue renamed", r"renam|escalations"),
            ("decision: survey every ticket", r"survey"),
            ("decision: triage Tuesdays", r"Tuesdays"),
            ("decision: SLA dashboard Q4", r"Q4|fourth quarter"),
            ("action: Lina help-centre", r"Lina.{0,120}(help|article)"),
            ("action: Lina legal weekend", r"Lina.{0,120}legal"),
            ("action: Omar survey copy", r"Omar.{0,120}(survey|copy)"),
            ("action: Dana announcement", r"Dana.{0,120}announcement"),
            ("open: weekends in SLA", r"weekend"),
            ("open: survey reporting owner", r"survey.{0,80}(report|owner)"),
        ],
    },
    {
        "id": "hardml2-minutes-legal",
        "kind": "minutes_extraction",
        "pattern": "prepare_meeting_minutes",
        "input": (
            "Grace: We decided to accept the vendor's liability cap at 12 months "
            "of fees. Hassan: Agreed, and decide we reject the indemnity clause "
            "as drafted. Meera will redline the termination section by July 8. "
            "Grace: Decide the governing law stays with Delaware. "
            "Hassan: Open question: does the data-processing addendum cover "
            "sub-processors? Meera: I will confirm with privacy by July 9. "
            "Grace: Also decide the renewal notice is 60 days. "
            "Hassan will prepare the board memo by July 12. "
            "Meera: Open question: who signs the addendum? "
            "Grace: Decide the audit rights are limited to one visit per year. "
            "Hassan: And decide the contract term is 24 months."),
        "baseline_prompt": (
            "Turn this meeting transcript into minutes with decisions, action "
            "items (owner and due date) and open questions.\n\nTranscript:\n%s"),
        "checks": [
            ("decision: liability cap 12 months", r"12.?month|liability cap"),
            ("decision: reject indemnity", r"reject.{0,60}indemnity|indemnity.{0,60}reject"),
            ("decision: Delaware law", r"Delaware"),
            ("decision: renewal 60 days", r"60.?day"),
            ("decision: audit one visit", r"one visit.{0,80}year|audit.{0,80}one"),
            ("decision: 24-month term", r"24.?month|two.?year"),
            ("action: Meera redline", r"Meera.{0,120}(redline|termination)"),
            ("action: Meera privacy", r"Meera.{0,120}(privacy|confirm)"),
            ("action: Hassan board memo", r"Hassan.{0,120}(memo|board)"),
            ("open: sub-processors", r"sub.?processor"),
            ("open: addendum signer", r"addendum.{0,80}sign|sign.{0,80}addendum"),
        ],
    },
    {
        "id": "hardml2-review-security",
        "kind": "review",
        "pattern": "review_a_draft",
        "input": (
            "Draft: Our security review found no vulnerabilities after testing "
            "the application in a single staging environment for two days. We "
            "did not review the threat model because it was written by a "
            "competent colleague. We only report the CVEs that matched our "
            "scanner's high-severity list, which we consider complete. The "
            "vendor says its library is safe, and we accept that without "
            "evidence. There is no rollback plan, but that is outside the scope "
            "of a security review. We therefore certify the system for "
            "production."),
        "baseline_prompt": (
            "Review this draft and name its most important problems, quoting the "
            "specific claims.\n\nDraft:\n%s"),
        "checks": [
            ("single environment", r"single (staging )?environment|one environment|staging"),
            ("two days", r"two days|2 days|short time"),
            ("threat model skipped", r"threat model"),
            ("cherry-picked CVEs", r"cherry|only.{0,40}(CVE|high-severity)|scanner.{0,40}high"),
            ("unverified vendor claim", r"vendor.{0,60}(evidence|safe|claim)|unverified"),
            ("missing rollback plan", r"rollback"),
            ("overgeneralised certification", r"certif.{0,60}(production|system)|overgeneral"),
        ],
    },
]


IMAGE_TASKS: List[Dict[str, Any]] = [
    {
        "id": "image-lighthouse",
        "kind": "image_generation",
        "pattern": "create_an_image",
        "input": ("a lighthouse at dusk for a children's book cover, warm and "
                  "welcoming, no text on the image"),
        "baseline_prompt": (
            "Write a concrete image-generation brief for this concept: %s. "
            "Include the subject, setting, lighting, colour palette, "
            "composition, style and details to avoid."),
        "checks": [
            ("subject", r"lighthouse"),
            ("dusk/twilight", r"dusk|twilight|evening|sunset"),
            ("warm light", r"warm|golden|amber"),
            ("palette", r"palette|colou?r"),
            ("composition", r"composition|framing|foreground|background"),
            ("avoid text", r"no text|without text|avoid.{0,40}text|text.{0,40}avoid"),
        ],
    },
    {
        "id": "image-laboratory",
        "kind": "image_generation",
        "pattern": "create_an_image",
        "input": ("a quiet research laboratory at night seen through rain on the "
                  "window, cool and cinematic, no people"),
        "baseline_prompt": (
            "Write a concrete image-generation brief for this concept: %s. "
            "Include the subject, setting, lighting, colour palette, "
            "composition, style and details to avoid."),
        "checks": [
            ("subject laboratory", r"laborator|lab"),
            ("night/rain", r"night|rain"),
            ("cool palette", r"cool|blue|teal|cyan"),
            ("cinematic", r"cinematic|film|anamorphic"),
            ("composition", r"composition|framing|shot|window"),
            ("avoid people", r"no people|without people|avoid.{0,40}people|people.{0,40}avoid"),
        ],
    },
    {
        "id": "image-market",
        "kind": "image_generation",
        "pattern": "create_an_image",
        "input": ("a crowded spice market at noon, documentary style, saturated "
                  "colours, no text or logos"),
        "baseline_prompt": (
            "Write a concrete image-generation brief for this concept: %s. "
            "Include the subject, setting, lighting, colour palette, "
            "composition, style and details to avoid."),
        "checks": [
            ("subject market", r"market|spice"),
            ("noon light", r"noon|midday|harsh (sun|light)|overhead"),
            ("saturated", r"saturat|vivid|rich colou?r"),
            ("documentary", r"documentary|reportage|street"),
            ("composition", r"composition|framing|depth|foreground"),
            ("avoid text", r"no text|without text|avoid.{0,40}(text|logo)|logo.{0,40}avoid"),
        ],
    },
]

STORY_TASKS: List[Dict[str, Any]] = [
    {
        "id": "story-lighthouse",
        "kind": "creative_writing",
        "pattern": "write_a_story",
        "input": ("a lighthouse keeper who finds a letter addressed to her in a "
                  "bottle;a brass compass;a promise to a sibling;losing the "
                  "keeper's post"),
        "required": ["lighthouse", "letter", "compass", "sister|brother|sibling"],
        "baseline_prompt": (
            "Write an original 500 to 700 word short story on this brief, with a "
            "title: %s. End the story with the character's choice and its "
            "consequence."),
    },
    {
        "id": "story-cartographer",
        "kind": "creative_writing",
        "pattern": "write_a_story",
        "input": ("a cartographer who maps a town that moves at night;a brass "
                  "ruler;the choice to tell the mayor;the town disappearing"),
        "required": ["cartographer|map", "ruler|brass", "mayor", "town"],
        "baseline_prompt": (
            "Write an original 500 to 700 word short story on this brief, with a "
            "title: %s. End the story with the character's choice and its "
            "consequence."),
    },
    {
        "id": "story-clockmaker",
        "kind": "creative_writing",
        "pattern": "write_a_story",
        "input": ("a clockmaker who can hear one extra second each midnight;a "
                  "silver key;the choice to warn the city;the second growing "
                  "longer"),
        "required": ["clockmaker|clock", "silver key|key", "city", "second"],
        "baseline_prompt": (
            "Write an original 500 to 700 word short story on this brief, with a "
            "title: %s. End the story with the character's choice and its "
            "consequence."),
    },
]



_STOP = frozenset("""
a an the and or but if then than that this these those of to in on at for with
from by as is are was were be been being it its their there here which who whom
does do did not no nor so such very more most much many only also just about
""".split())


def _content(text: str) -> set:
    return {w for w in re.findall(r"[a-z0-9]+", str(text or "").lower())
            if w not in _STOP and len(w) > 2}


def rubric_coverage(task: Dict[str, Any], text: str) -> Dict[str, Any]:
    """Paraphrase-tolerant coverage: each phrase needs 60% of its content words.

    The keyword checks in ``coverage()`` measure exact wording; this measures the
    *substance* the residual §65 called for, and is applied to saved outputs so
    it costs no provider calls.
    """
    phrases = RUBRIC.get(task["id"], [])
    rows = []
    for phrase in phrases:
        wanted = _content(phrase)
        overlap = len(wanted & _content(text)) / max(1, len(wanted))
        rows.append({"phrase": phrase, "overlap": round(overlap, 2),
                     "hit": overlap >= 0.6})
    passed = sum(1 for row in rows if row["hit"])
    return {"passed": passed, "total": len(rows),
            "coverage": round(passed / len(rows), 3) if rows else 0.0,
            "checks": rows}


#: A larger, differently-authored sample for the §51–52 claim: four long
#: transcripts (12–14 facts each) and two dense review documents (8 flaws each),
#: all written after the first two samples were measured. Cost is bounded: the
#: baseline is one call per run, the pattern a handful.
LARGER_TASKS: List[Dict[str, Any]] = [
    {
        "id": "larger-minutes-faculty",
        "kind": "minutes_extraction",
        "pattern": "prepare_meeting_minutes",
        "input": (
            "Chair: We decided to approve the new data-ethics course for the spring term. "
            "Rita: Agreed. We also decide that the hiring freeze exception applies only to the two "
            "lecturer posts. Tom: Noted. We decided to reallocate the second-floor lab space to the "
            "neuro group. Rita: And decide that the conference budget is cut by 20 percent. "
            "Tom: Kemi will update the course catalogue by January 9. "
            "Chair: Rita will draft the hiring exception memo by January 6. "
            "Kemi: I will move the equipment inventory by January 12. "
            "Tom: Also decide the qualifying exam format changes to a written plus oral. "
            "Chair: One open question is the adjunct pay scale. "
            "Rita: Another open question is next year's TA allocation. "
            "Kemi: We decided that the seminar series moves to Thursdays. "
            "Chair: Tom will circulate the new exam rubric by January 15."),
        "baseline_prompt": (
            "Turn this meeting transcript into minutes with decisions, action items "
            "(owner and due date) and open questions. Transcript:\n%s"),
        "checks": [
            ("course approved", r"data.?ethics course|new course"),
            ("hiring exception two posts", r"hiring.{0,60}(freeze|exception)|two lecturer"),
            ("lab reallocated", r"lab.{0,80}(realloc|neuro)"),
            ("budget cut 20", r"20 ?percent|20%"),
            ("exam format", r"qualifying.{0,60}(written|oral)|written plus oral"),
            ("seminars Thursday", r"Thursday"),
            ("Kemi catalogue", r"Kemi.{0,120}catalogue"),
            ("Rita memo", r"Rita.{0,120}memo"),
            ("Kemi inventory", r"Kemi.{0,120}inventory"),
            ("Tom rubric", r"Tom.{0,120}rubric"),
            ("open adjunct pay", r"adjunct.{0,60}pay"),
            ("open TA allocation", r"TA.{0,60}allocation|allocation.{0,60}TA"),
        ],
    },
    {
        "id": "larger-minutes-discovery",
        "kind": "minutes_extraction",
        "pattern": "prepare_meeting_minutes",
        "input": (
            "Counsel: We decided to produce documents for three custodians. "
            "Paralegal: The privilege log is due February 2. Counsel: And we decide to file the "
            "motion to compel response by February 5. Expert: We decided the forensic image scope "
            "covers only the shared drive. Counsel: Dana will collect the custodial files by "
            "January 30. Expert: Omar will produce the imaging report by February 4. "
            "Paralegal: Also decide that the deposition outline is due February 9. "
            "Counsel: One open question is whether the vendor's retention policy covers backups. "
            "Dana: Another open question is who signs the protective order. "
            "Paralegal: We decided to use the same vendor for the second review. "
            "Expert: And decide the sampling rate is 10 percent. "
            "Counsel: Omar will draft the protective order by February 1."),
        "baseline_prompt": (
            "Turn this meeting transcript into minutes with decisions, action items "
            "(owner and due date) and open questions. Transcript:\n%s"),
        "checks": [
            ("three custodians", r"three custodians|3 custodians"),
            ("privilege log deadline", r"privilege log.{0,40}February 2"),
            ("compel response", r"motion to compel|compel response"),
            ("scope shared drive", r"shared drive|forensic image scope"),
            ("deposition outline", r"deposition outline"),
            ("same vendor", r"same vendor|vendor.{0,40}second review"),
            ("sampling 10 percent", r"10 ?percent|10%"),
            ("Dana collection", r"Dana.{0,120}(collect|custodial)"),
            ("Omar imaging", r"Omar.{0,120}(imaging|report)"),
            ("Omar protective order", r"Omar.{0,120}protective order"),
            ("open backups", r"backup"),
            ("open signer", r"protective order.{0,60}sign|sign.{0,60}protective"),
        ],
    },
    {
        "id": "larger-minutes-clinical",
        "kind": "minutes_extraction",
        "pattern": "prepare_meeting_minutes",
        "input": (
            "Lead: We decided to escalate the adverse event to the safety board. "
            "Nurse: We decided to retest the metabolic panel tomorrow morning. "
            "Pharmacist: Agreed. We also decide to pause the trial arm for new enrolments. "
            "Lead: Priya will file the safety report by March 3. "
            "Pharmacist: Sam will audit the dosing logs by March 1. "
            "Nurse: We decided the monitoring interval changes to four hours. "
            "Lead: One open question is whether the consent form needs re-signing. "
            "Sam: Another open question is the liability review. "
            "Priya: I will notify the sponsor by March 2. "
            "Nurse: We decided to add a second reviewer for all dose changes. "
            "Pharmacist: And decide the pharmacy stock check happens weekly. "
            "Lead: Sam will schedule the board review by March 5."),
        "baseline_prompt": (
            "Turn this meeting transcript into minutes with decisions, action items "
            "(owner and due date) and open questions. Transcript:\n%s"),
        "checks": [
            ("escalate event", r"escalate.{0,60}(safety|event)"),
            ("retest panel", r"metabolic panel|retest"),
            ("pause arm", r"pause.{0,60}(trial|arm|enrol)"),
            ("monitoring four hours", r"four hours|4 hours"),
            ("second reviewer", r"second reviewer"),
            ("stock check weekly", r"weekly.{0,60}stock|stock.{0,60}weekly"),
            ("Priya safety report", r"Priya.{0,120}safety report"),
            ("Sam dosing audit", r"Sam.{0,120}dosing"),
            ("Priya sponsor", r"Priya.{0,120}sponsor"),
            ("Sam board review", r"Sam.{0,120}board"),
            ("open consent re-sign", r"consent.{0,60}(re.?sign|sign)"),
            ("open liability", r"liability"),
        ],
    },
    {
        "id": "larger-minutes-sprint",
        "kind": "minutes_extraction",
        "pattern": "prepare_meeting_minutes",
        "input": (
            "Ana: We decided to defer the payments migration to the next quarter. "
            "Bo: Agreed, and we decide to add a canary stage to the deploy pipeline. "
            "Ana: We decided to keep the current on-call rotation for one more month. "
            "Cy: Dee will update the runbook by April 8. "
            "Bo: Dee will also prepare the postmortem template by April 5. "
            "Ana: We decided the incident review is due April 10. "
            "Cy: One open question is who owns the canary dashboard. "
            "Bo: Another open question is the vendor's support tier. "
            "Ana: We decided to run a game day in May. "
            "Dee: I will book the room by April 12. "
            "Cy: And decide the error budget policy is frozen until June. "
            "Bo: Dee will draft the game-day plan by April 20."),
        "baseline_prompt": (
            "Turn this meeting transcript into minutes with decisions, action items "
            "(owner and due date) and open questions. Transcript:\n%s"),
        "checks": [
            ("defer migration", r"defer.{0,60}(payments|migration)"),
            ("canary stage", r"canary"),
            ("on-call one month", r"on.?call.{0,60}(one|1) month|rotation"),
            ("incident review April 10", r"April 10"),
            ("game day May", r"game day"),
            ("error budget frozen", r"error budget.{0,60}(frozen|freeze)"),
            ("Dee runbook", r"Dee.{0,120}runbook"),
            ("Dee postmortem", r"Dee.{0,120}postmortem"),
            ("Dee room", r"Dee.{0,120}(room|book)"),
            ("Dee plan", r"Dee.{0,120}(game.day|plan)"),
            ("open canary owner", r"canary.{0,80}(owner|dashboard)"),
            ("open vendor tier", r"vendor.{0,80}(support|tier)"),
        ],
    },
    {
        "id": "larger-review-grant",
        "kind": "review",
        "pattern": "review_a_draft",
        "input": (
            "Draft: This proposal will transform the field; no preliminary data is provided but "
            "the idea is obviously novel. The method section says 'we will use machine learning' "
            "without naming a model or evaluation. The budget has no justification and the "
            "timeline finishes in four months, though the sample requires two years of recruitment. "
            "The PI is an advisor to the company whose data we will use, which raises no concern. "
            "Ethics approval is not mentioned. We will recruit 12 participants to detect a small effect."),
        "baseline_prompt": (
            "Review this grant proposal draft and name its most important problems, quoting the "
            "specific claims. Draft:\n%s"),
        "checks": [
            ("no preliminary data", r"preliminary data"),
            ("overclaimed novelty", r"transform the field|obviously novel|overclaim"),
            ("vague methods", r"machine learning.{0,80}(model|method)|no model"),
            ("budget unjustified", r"budget.{0,60}(justif|no justif)"),
            ("timeline unrealistic", r"four months|timeline.{0,60}(short|unreal)"),
            ("conflict of interest", r"conflict.{0,40}interest|advisor"),
            ("ethics missing", r"ethic"),
            ("sample too small", r"12 participants|small sample|underpower"),
        ],
    },
    {
        "id": "larger-review-manuscript",
        "kind": "review",
        "pattern": "review_a_draft",
        "input": (
            "Draft: Our retrospective of nine patients proves the treatment works for everyone. "
            "We did not include a control arm, but the effect is clear. We only report the cases "
            "that improved, which makes the result stronger. We measured happiness and call it "
            "clinical recovery. The authors declare no competing interests, though two authors "
            "hold a patent on the treatment. The statistical test was chosen after seeing the data. "
            "We generalize to children and pregnant patients without including them."),
        "baseline_prompt": (
            "Review this manuscript and name its most important problems, quoting the specific "
            "claims. Draft:\n%s"),
        "checks": [
            ("nine patients", r"nine patients|9 patients|small"),
            ("no control", r"control arm|no control"),
            ("selective reporting", r"only report|cases that improved|selective"),
            ("happiness vs recovery", r"happiness.{0,60}recovery|recovery.{0,60}happiness"),
            ("undisclosed patent", r"patent|competing interest"),
            ("post-hoc test", r"after seeing the data|post.?hoc|chosen after"),
            ("overgeneralisation", r"everyone|children|pregnan"),
            ("correlation/causation", r"proves|causal|retrospective"),
        ],
    },
]


def _provider():
    """The synthesis route, credentials loaded — the same path the judge uses."""
    from adverge.config.loader import read_global_config
    from adverge.inference import chat
    from adverge.retrieval import synthesize
    from adverge.security import secrets_store

    try:
        secrets_store.load_env_file()
    except Exception:  # noqa: BLE001 - the call names a missing key
        pass
    config, _read = read_global_config()
    record, _provider_id, model = synthesize.route_for(config)
    if not isinstance(record, Mapping):
        raise RuntimeError("no provider route is configured")
    key = synthesize.synthesis_key_for(record)
    return record, str(model or ""), key


def _complete(prompt: str, system: str = "") -> str:
    from adverge.inference import chat

    record, model, key = _provider()
    reply = chat.complete(record, prompt, model=model, api_key=key,
                          system=system, max_tokens=8192, temperature=0.1,
                          timeout=240.0)
    return str((reply or {}).get("text") or "")


def coverage(task: Dict[str, Any], text: str) -> Dict[str, Any]:
    value = text or ""
    hits = [{"check": label, "hit": bool(re.search(pattern, value, re.I))}
            for label, pattern in task.get("checks", [])]
    if task.get("required"):
        hits += [{"check": "required: %s" % pattern,
                  "hit": bool(re.search(pattern, value, re.I))}
                 for pattern in task["required"]]
    if task["kind"] == "creative_writing":
        words = len(re.findall(r"[A-Za-z']+", value))
        hits.append({"check": "word count 500-700", "hit": 500 <= words <= 700})
        hits.append({"check": "title present", "hit": bool(
            re.search(r"(?m)^\s*#|\btitle\s*:", value) or
            (value.count("\n") >= 1 and len(value.splitlines()[0]) < 80))})
    passed = sum(1 for row in hits if row["hit"])
    return {"passed": passed, "total": len(hits),
            "coverage": round(passed / len(hits), 3) if hits else 0.0,
            "checks": hits}


def _baseline(task: Dict[str, Any]) -> Dict[str, Any]:
    prompt = task["baseline_prompt"] % task["input"]
    text = _complete(prompt, system="You are a careful, senior reviewer.")
    return {"text": text}


def _pattern(task: Dict[str, Any]) -> Dict[str, Any]:
    from adverge.orchestration.patterns import PatternRunner

    def run_agent(role, prompt, meta, scope):
        return {"text": _complete(prompt, system=(
            "You are one agent in a structured %s process. Follow the step."
            % task["kind"]))}

    def check(role, prompt, meta, scope):
        return {"text": _complete(prompt, system=(
            "You are an independent judge. Reply with exactly one VERDICT line "
            "and the exact gap; do not restate the instruction."))}

    directory = ROOT / "tasks" / ("pattern-bench-%s-%d" % (task["id"],
                                                           int(time.time())))
    directory.mkdir(parents=True, exist_ok=True)
    input_ids = {
        "review_a_draft": ("draft",),
        "prepare_meeting_minutes": ("transcript",),
        "create_an_image": ("concept",),
        "write_a_story": ("topic",),
    }[task["pattern"]]
    runner = PatternRunner(
        task_id="bench-%s" % task["id"], task_dir=directory,
        run_agent=run_agent, check=check, pattern_id=task["pattern"],
        inputs={key: task["input"] for key in input_ids},
        work_kind=task["kind"], workers=2, goal=task["id"],
        split_synthesis=SPLIT_SYNTHESIS)
    summary = runner.run()
    text = ""
    final = summary.get("final_output")
    if final and Path(final).is_file():
        text = Path(final).read_text(encoding="utf-8", errors="replace")
    if summary["status"] == "exhausted":
        # the gap report carries the last produced artifact under review
        for call in reversed(summary.get("calls") or []):
            if call.get("step") in ("synthesize", "draft", "verify") and call.get("text"):
                text = call["text"]
                break
    return {"text": text, "status": summary["status"],
            "calls": summary["call_count"], "retries": summary["retries"],
            "unresolved": summary.get("unresolved") or [],
            "report": summary.get("report_path")}


def run_one(task: Dict[str, Any], strategy: str) -> Dict[str, Any]:
    started = time.time()
    error = ""
    try:
        result = _pattern(task) if strategy == "pattern" else _baseline(task)
    except Exception as exc:  # noqa: BLE001 - a failed run is a row
        result = {"text": ""}
        error = "%s: %s" % (type(exc).__name__, exc)
    row = {
        "task": task["id"], "kind": task["kind"], "strategy": strategy,
        "run": result, "coverage": coverage(task, result.get("text", "")),
        "elapsed_s": round(time.time() - started, 1), "error": error,
    }
    print("[patterns] %s / %s -> coverage %d/%d %ss %s" % (
        task["id"], strategy, row["coverage"]["passed"],
        row["coverage"]["total"], row["elapsed_s"], result.get("status", "")),
        flush=True)
    return row


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repeat", type=int, default=1)
    parser.add_argument("--json-out", default="")
    parser.add_argument("--tasks", default="",
                        help="comma-separated task ids (default: all)")
    parser.add_argument("--split", action="store_true",
                        help="run the review pattern's two-call synthesis")
    parser.add_argument("--set", default="all",
                        choices=("all", "basic", "hard", "hard2", "media", "larger"),
                        help="which authored sample to run")
    args = parser.parse_args()
    global SPLIT_SYNTHESIS
    SPLIT_SYNTHESIS = bool(args.split)
    wanted = {name.strip() for name in args.tasks.split(",") if name.strip()}
    pool = {"basic": REVIEW_TASKS + MINUTES_TASKS, "hard": HARD_TASKS,
            "hard2": HARD2_TASKS,
            "larger": LARGER_TASKS,
            "media": IMAGE_TASKS + STORY_TASKS,
            "all": (REVIEW_TASKS + MINUTES_TASKS + HARD_TASKS
                    + HARD2_TASKS + IMAGE_TASKS + STORY_TASKS
                    + LARGER_TASKS)}[args.set]
    tasks = [task for task in pool if not wanted or task["id"] in wanted]
    out = Path(args.json_out) if args.json_out else None
    rows: List[Dict[str, Any]] = []
    for task in tasks:
        for strategy in ("baseline", "pattern"):
            for repeat in range(1, max(1, args.repeat) + 1):
                row = run_one(task, strategy)
                row["repeat"] = repeat
                rows.append(row)
                if out is not None:
                    out.parent.mkdir(parents=True, exist_ok=True)
                    out.write_text(json.dumps({"rows": rows}, indent=2) + "\n",
                                   encoding="utf-8")
    print("\n| task | strategy | coverage | calls | time |")
    print("|---|---|---|---|---|")
    for row in rows:
        print("| %s | %s | %d/%d | %s | %ss |" % (
            row["task"], row["strategy"], row["coverage"]["passed"],
            row["coverage"]["total"], (row["run"] or {}).get("calls", 1),
            row["elapsed_s"]))
    print("\nAggregate:")
    for strategy in ("baseline", "pattern"):
        subset = [row for row in rows if row["strategy"] == strategy]
        mean = sum(row["coverage"]["coverage"] for row in subset) / len(subset)
        calls = sum(int((row["run"] or {}).get("calls", 1)) for row in subset)
        elapsed = sum(row["elapsed_s"] for row in subset)
        print("- %s: mean coverage %.3f over %d runs; %d calls; %.0fs"
              % (strategy, mean, len(subset), calls, elapsed))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
