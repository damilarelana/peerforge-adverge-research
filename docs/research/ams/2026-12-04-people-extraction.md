# People extraction — ASRI, Agent Management Science, and meta-agent supervision (2026-12-04)

**Task:** extract every supervisor / group-head / research-lab from the eleven named sources,
validate each against the supervisor-prep viability criteria, and prepare the exact additions for
`../supervisor-prep` and `../job-search`.

**Status:** evidence collection complete for all eleven sources. Three researchers **PASS** and have
ready-to-paste wiki pages (§4). Two are **HOLD**; twenty-one **FAIL** / are not supervisors (§7).
No existing file in either sibling repo was modified; this document is the only write.

**Headline counts**

| Measure | Count |
|---|---|
| Named people extracted (unique) | **26** |
| Research labs / groups extracted | **16** |
| Faculty / supervisor-grade people | **9** |
| **PASS → add to the researcher wiki** | **3** (Weiyan Shi, Christopher D. Manning, Christopher Potts) |
| HOLD (supervisor-grade, not added this pass) | **2** (Chelsea Finn, Bo Li) |
| FAIL / not a supervisor | **21** (4 faculty, 17 non-faculty) |
| Program-level funding facts **verified** | **0** — funding is UNKNOWN for every candidate (see §3.4) |
| Application-fee facts **verified** | **1** — CMU SCS: $80 early / $100 final (§3.5) |

**File:line targets for the two sibling additions**

- job-search: `../job-search/config/default.yaml:23` (titles, scenario `research`) and
  `../job-search/config/default.yaml:142` (keywords, before `deal_breakers:` at `:143`) — §5.1.
- supervisor-prep: `../supervisor-prep/config/profile.json:166` (new `agent_management_science` group,
  between `bridge_terms` closing at `:165` and `target_roles` at `:167`), plus six consumer files — §6.

---

## 1. Method and access log

### 1.1 Fetch ledger (all fetches made 2026-12-04, Africa/Lagos)

| # | Source | HTTP | What was actually read |
|---|---|---|---|
| 1 | `https://agent-sciences.org/` | 200 | full text: mission, 12 Person cards, contact address |
| 2 | `https://agent-sciences.org/blog/ams/` | 200 | full post (author/footnote block, method, results) |
| 3 | `https://agent-sciences.org/#people` | 200 (same document as #1) | `#people` anchor parsed directly from the HTML |
| 4 | `https://meta-agents-workshop.github.io` | 200 | call for papers, topics, key dates, **10 speakers/panelists**, **9 organizers** |
| 5 | same as #2 | — | not re-fetched (recorded as instructed) |
| 6 | `https://github.com/shepherd-agents/shepherd` | 200 | repo description, README head, licence, install, platform limits |
| 7 | `https://x.com/Hamid_Mazloomi` | 200 but **JS-gated** | only `<title>` and `og:description` readable; **the timeline is not in the HTML** — see §1.2 |
| 8 | `https://www.rennes-sb.com/faculty-directory/mazloomi-hamid/` | 200 | position, department, degrees, research themes, programme nav (incl. "PhD in Management") |
| 9 | `https://akariasai.github.io/` | 200 | position, affiliations, three research directions, hiring statement, career history |
| 10 | `https://admissions.scs.cmu.edu/portal/apply_gr#HERE` | 200 | SCS graduate application portal: cycle, deadlines, fees, GRE/TOEFL note (§3.5) |
| 11 | `https://ananjan-nandi-9.github.io/` | 200 | bio, affiliations, Shepherd abstract + BibTeX, publications |

**Linked personal/group pages followed**

| Page | HTTP | Outcome / use |
|---|---|---|
| `lattimer7.github.io` | 200 | PhD student, advised by Weiyan Shi; AMS BibTeX |
| `nlp.stanford.edu/~derekch/` | **failed** (curl exit 7 / HTTP `000`; `web_fetch` "fetch failed") | **not read**; Derek Chong facts taken from the workshop page, the ASRI contact address and the IEEE Spectrum article |
| `dilarasoylu.github.io` | 200 | "second-year Ph.D. student at Stanford University advised by Christopher Potts" |
| `jiudingsun01.github.io` | 200 | 2023 snapshot: "4th year undergraduate student at Northeastern University" |
| `wyshi.github.io` (+ `group.html`) | 200 | position, research interests, **CHATS Lab roster and funding block** |
| `xuli0929.github.io` | 200 | "1st-year PhD student at Northeastern University, advised by Prof. Weiyan Shi" |
| `apga.github.io` | 200 | CMU CS PhD student, advised by Aviral Kumar and Graham Neubig; Amazon AI PhD Fellowship |
| `profiles.stanford.edu/arvind-karunakaran` | 200 | title, department, research, affiliations |
| `ey242.github.io/about.html` (the task's "e-yiu"; `e-yiu.github.io` itself 404s) | 200 | PhD from UC Berkeley; cognitive scientist |
| `ai.stanford.edu/~manning/` (`nlp.stanford.edu/~manning/` failed like `~derekch/`) | 200 | title, group, PhD-student statement |
| `web.stanford.edu/~cgpotts/` + `profiles.stanford.edu/christopher-potts` | 200 | title, chair role, appointments, career timeline |
| `profiles.stanford.edu/chelsea-finn` | 200 | title, research interests |
| `aisecure.github.io` (Bo Li) | 200 | title, lab, recruiting statement |
| `cs.stanford.edu/~rishibommasani/` | 200 | "Senior Research Scholar at Stanford HAI" (not faculty) |

Secondary verification (search results, full text where available): arXiv HTML for Shepherd
(`arxiv.org/html/2605.10913`), IEEE Spectrum's Shepherd article (confirms Derek Chong is "a researcher
at Stanford University's Natural Language Processing Group" and that ASRI was "cofounded by Chong and
Shi"), and the UBC events page for Jenny Zhang's PhD thesis defence (25 Nov 2026).

### 1.2 What could not be read (recorded, not papered over)

1. **`x.com/Hamid_Mazloomi` — blocked by client-side rendering.** HTTP 200 and a 259 KB HTML shell were
   returned, but the timeline is injected by JavaScript. Readable: `<title>Hamid Mazloomi (@Hamid_Mazloomi) / X</title>`
   and `og:description` = "Strategy & innovation professor @RennesSB. I decode AI capex, neoclouds, and chips,
   and what they mean for leaders. No hype. Writing Unpriced, launching 1 Dec." **No tweet text is claimed.**
2. **`nlp.stanford.edu` is unreachable from this host** — connection failure for both `/~derekch/` and
   `/~manning/`; the Stanford NLP Group People page could therefore not be captured. Manning's facts come
   from `ai.stanford.edu/~manning/`, which is reachable.
3. **No personal pages found** for Zichen Liu (Google DeepMind), Simon Yu (Northeastern; LinkedIn only),
   or Derek Chong (LinkedIn only). Their status is recorded as UNKNOWN rather than inferred.
4. **No workshop paper PDFs were fetched** — only the workshop programme page and the Shepherd preprint.
   Every statement below traces to a fetched page.

---

## 2. A — People and labs extracted

### 2.1 ASRI core team (source 1 + 2 + 3) — 12 people

The site states: *"We are a team of researchers at Stanford, Northeastern, and UC Berkeley"* and
*"We propose a new science for managing agents…"*. The AMS blog footnote block gives the affiliation
split exactly: † = Northeastern, ‡ = Stanford.

| # | Person | Role / status (evidence) | Institution | Lab / group | AMS research domains | PhD-supervision evidence | Links | Source |
|---|---|---|---|---|---|---|---|---|
| 1 | **Christopher D. Manning** | "Thomas M. Siebel Professor in Machine Learning, Professor of Linguistics and of Computer Science; Senior Fellow, Stanford HAI" | Stanford | Stanford NLP Group (founder); Stanford HAI | NLP, LMs, AMS co-author, workshop moderator | **Explicit**: "I have a page listing all my Ph.D. graduates…"; "PhD students in CS/Linguistics or allied fields: please contact me directly" | ai.stanford.edu/~manning/ | 1,2,4 |
| 2 | **Christopher Potts** | "Professor of Linguistics and, by courtesy, Computer Science"; "Chair, Department of Linguistics (2020–present)"; HAI faculty affiliate | Stanford | Dept. of Linguistics; Stanford NLP Group | Social meaning/computational pragmatics, LMs, compound AI systems, AMS co-author | **Explicit via student**: Soylu page "second-year Ph.D. student… advised by Christopher Potts" | web.stanford.edu/~cgpotts/ | 1,2 |
| 3 | **Weiyan Shi** | "Assistant professor at Northeastern University, jointly appointed by ECE and Khoury Computer Science" | Northeastern | **CHATS Lab** (PI) | Agents Managing Agents, Human-AI Interaction, AI Safety, AMS co-author, workshop co-organizer | **Explicit**: CHATS Lab roster lists 7 current PhD students (incl. Lattimer, Xu Li, Simon Yu) | wyshi.github.io | 1,2,4 |
| 4 | **Arvind Karunakaran** | "Assistant Professor of Management Science & Engineering and, by courtesy, of Sociology" | Stanford | Dept. of MS&E; core faculty, Center for Work, Technology, and Organization (WTO); STVP; HAI affiliate; Digital Economy Lab | Organizational sociology of AI at work, human-AI augmentation, AMS co-author | Program is PhD-granting (MS&E); **no explicit advising statement captured** | profiles.stanford.edu/arvind-karunakaran | 1,2 |
| 5 | **Derek Chong** | Workshop organizer; Stanford University; ASRI — "cofounded by Chong and Shi" (IEEE Spectrum); ASRI contact `derekch@stanford.edu`; "a researcher at Stanford University's Natural Language Processing Group" | Stanford | Stanford NLP Group / ASRI | Meta-agents, agent supervision, AMS co-author | **Not established** (no page reachable); student status likely, unconfirmed | linkedin.com/in/derekch/ (not fetched) | 1,2,4 |
| 6 | **Ananjan Nandi** | "Founder (stealth) · Researcher @ Stanford & Northeastern"; holds a **Master's** in CS from Stanford | Stanford / Northeastern | ASRI; works with Manning, Potts, Monica Lam, Shi | Meta-agents, agent management, AI robustness | **Not faculty / not PhD-holding** → not a supervisor | ananjan-nandi-9.github.io | 1,4,11 |
| 7 | **Dilara Soylu** | "second-year Ph.D. student at Stanford University advised by Christopher Potts"; "I lead the fine-tuning infrastructure for DSPy" | Stanford | Stanford NLP (Potts group) | Self-improving compound AI systems, AMS co-author, workshop organizer | **Student** | dilarasoylu.github.io | 1,2,4 |
| 8 | **Barrett M. Lattimer** | "doing my PhD at Northeastern University being advised by Weiyan Shi looking at agent swarms and managing agentic systems"; ex-ASAPP Research Scientist | Northeastern | CHATS Lab | Agent swarms, agentic systems, AMS first author, workshop organizer | **Student** | lattimer7.github.io | 1,2,4 |
| 9 | **Simon Yu** | CHATS Lab "PhD"; first author of Shepherd; `yu.chi@northeastern.edu` | Northeastern | CHATS Lab | Meta-agents, runtime supervision, AMS co-author, workshop organizer | **Student** (PhD, per lab roster) | LinkedIn only (not fetched) | 1,2,4,6 |
| 10 | **Xu Li** | "1st-year PhD student at Northeastern University, advised by Prof. Weiyan Shi in Chats Lab" | Northeastern | CHATS Lab | Agent safety, agent evaluation, AMS co-author | **Student** | xuli0929.github.io | 1,2,4 |
| 11 | **Jiuding Sun** | Workshop organizer; **affiliation discrepancy**: ASRI site and workshop say **Stanford**; his own site (last updated 2023) says "4th year undergraduate student at Northeastern University" | Stanford (per ASRI/workshop) | ASRI | NLP/ML/DM, AMS co-author | **Not established; no faculty status on any fetched page** | jiudingsun01.github.io | 1,2,4 |
| 12 | **Eunice Yiu** | "cognitive scientist with a PhD from UC Berkeley"; CHATS Lab roster: **"Postdoc, CBAI Fellow"** | UC Berkeley (PhD) → Northeastern (postdoc) | CHATS Lab (postdoc) | World models & social reasoning in humans/AI, causal reasoning | **Postdoc, not faculty** | ey242.github.io/about.html | 1,3 |

### 2.2 Workshop-only organizers (source 4) — 2 new people

| # | Person | Role (evidence) | Institution | Domains | PhD-supervision evidence | Verdict |
|---|---|---|---|---|---|---|
| 13 | **Apurva Gandhi** | "Computer Science PhD student at Carnegie Mellon University… advised by Prof. Aviral Kumar and Prof. Graham Neubig"; Amazon AI PhD Fellowship; NVIDIA student researcher | CMU | Agents, RL, reasoning, inference-time scaling | **Student** | not a supervisor |
| 14 | **Zichen Liu** | Workshop page: "Zichen Liu / Google DeepMind / Organizer" | Google DeepMind (industry) | Agentic LLM gyms (`GEM`), meta-agents | **No faculty/PhD-supervision evidence; no personal page found** | not a supervisor |

### 2.3 Workshop invited speakers and panelists (source 4) — 10 people

Workshop: *"Managing Agents that Manage Agents — Workshop on Responsible Use of Meta-Agents, NeurIPS 2026,
December 11, 2026, Sydney, Australia."* Speaker list as fetched on 2026-12-04:

| # | Person | Role on page | Affiliation on page | Additional verified detail | Supervisor-grade? |
|---|---|---|---|---|---|
| 15 | **Graham Neubig** | Speaker | Carnegie Mellon University | CMU LTI pages returned 404 during this pass; title not independently verified | yes (institution), title UNKNOWN |
| 16 | **Chelsea Finn** | Speaker | Stanford University | Stanford profile: "Assistant Professor of Computer Science and of Electrical Engineering… William George and Ida Mary Hoover Faculty Fellow"; research "enable robots and other agents to develop broadly intelligent behavior through learning and interaction" | **yes** |
| 17 | **Jenny Zhang** | Panelist | Recursive Superintelligence & UBC | UBC events page: **PhD thesis defence, 25 Nov 2026**, "Open-Ended Self-Improvement" → PhD candidate, not faculty | no |
| 18 | **Bo Li** | Speaker | University of Illinois Urbana-Champaign | "*Abbasi Associate Professor* in the Computer Science Department… (currently on leave)"; leads **Secure Learning Lab (SL²)**; "Prospective PhDs and postdocs… please fill out the form" | **yes** |
| 19 | **Yuandong Tian** | Speaker | Recursive | industry | no |
| 20 | **Chen Sun** | Panelist | Google DeepMind | industry | no |
| 21 | **Darvin Yi** | Speaker | Scale AI | industry | no |
| 22 | **Jess Bergs** | Panelist | UK AI Security Institute | government | no |
| 23 | **Rishi Bommasani** | Panelist | Stanford HAI | "I am a **Senior Research Scholar** at Stanford HAI and co-founder of STABL" — research staff, not faculty | no |
| 24 | **Yi Tay** | Panelist | Google DeepMind | industry | no |

(Christopher D. Manning is the workshop **moderator** and is already row 1.)

### 2.4 Other named sources — 2 people

| # | Person | Title / position (evidence) | Institution & dept | Research | PhD supervision | Links |
|---|---|---|---|---|---|---|
| 25 | **Akari Asai** | "Assistant Professor at Carnegie Mellon University Language Technologies Institute, with an affiliate appointment in the Machine Learning Department and a research scientist at Allen Institute for AI. **I am hiring PhD students in the upcoming application cycle for a Fall 2027 start**" | CMU LTI (+ ML Dept, + AI2) | Open language-model agents that learn and discover; RL for agents; safety/utility audits; AI for science (DR Tulu, Self-RAG, OpenScholar, ScholarCatalyst) | **Explicit hiring statement** | akariasai.github.io |
| 26 | **Hamid Mazloomi** | "Position: **Associate Professor**; Department: **Management and Strategy**"; Ph.D. INPL (Industrial Systems Engineering), 2010; Head of Strategy and Innovation Dept 2020–2022 | **Rennes School of Business** (business school), Rennes/Paris, France | Interfirm collaboration & knowledge transfer; managing technological innovation; **AI-enabled business model innovation**; strategic categorization | PhD-granting unit is **"PhD in Management"** (site nav), not CS/ML; no CS supervision | rennes-sb.com; X bio (§1.2) |

### 2.5 Research labs / groups extracted — 16

| Lab / group | Parent | People (from this extraction) | What it is (evidence) |
|---|---|---|---|
| **Agent Sciences Research Initiative (ASRI)** | distributed: Stanford / Northeastern / UC Berkeley | Manning, Potts, Karunakaran, Shi, Chong, Nandi, Soylu, Lattimer, S. Yu, Xu Li, J. Sun, Yiu | "Understanding agents and how to work with them"; hosts AMS blog, Shepherd, the NeurIPS 2026 meta-agents workshop; "cofounded by Chong and Shi" (IEEE Spectrum) |
| **Stanford NLP Group** | Stanford | Manning (founder), Potts, Soylu, Chong | Manning: "the founder of the Stanford NLP group"; group People page not reachable this pass |
| **Stanford HAI** | Stanford | Manning (Senior Fellow, co-founder), Potts (faculty affiliate), Bommasani (Senior Research Scholar) | policy/HAI umbrella, not a PhD-hosting lab |
| **Stanford Dept. of Linguistics** | Stanford | Potts (Chair) | PhD-granting department; Potts holds courtesy CS appointment |
| **Stanford Dept. of MS&E / Centre for Work, Technology and Organization (WTO)** | Stanford | Karunakaran (core faculty) | organizational-science half of AMS |
| **Northeastern CHATS Lab** | Northeastern | Shi (PI), S. Yu, Xu Li, Lattimer + 4 more PhDs, Yiu (postdoc) | lab page lists 7 PhDs, 1 postdoc, 2 undergrads; funding block names Schmidt Sciences, Coefficient Giving, Samsung |
| **CMU Language Technologies Institute (LTI)** | CMU | Asai (Assistant Prof.), Neubig (speaker, title unverified) | CMU SCS PhD program; application fee documented (§3.5) |
| **UIUC Secure Learning Lab (SL²)** | UIUC | Bo Li (PI) | AI security / trustworthy ML; "trustworthy agentic systems" |
| **Stanford CS / EE (Finn)** | Stanford | Chelsea Finn | Stanford profile only; **no lab name asserted** (not verified in this pass) |
| **UC Berkeley (Yiu)** | UC Berkeley | Eunice Yiu (PhD) | cognitive science; now postdoc at CHATS |
| **Rennes School of Business, Management and Strategy** | Rennes SB | Mazloomi | business school; "PhD in Management" programme |
| **Google DeepMind** | — | Zichen Liu, Chen Sun, Yi Tay | industry |
| **Recursive / Recursive Superintelligence** | — | Yuandong Tian, Jenny Zhang | industry + UBC PhD candidate |
| **Scale AI** | — | Darvin Yi | industry |
| **UK AI Security Institute** | UK government | Jess Bergs | government |
| **Shepherd project** (`shepherd-agents.ai`, `github.com/shepherd-agents/shepherd`) | open source, MIT | Simon Yu et al. | "A runtime substrate that turns an agent's execution into a reversible, Git-like trace… Framework built for meta-agents to supervise, optimize, and train other agents"; 2.7k stars |

Not a lab: **STABL** (Bommasani co-founder) and the **Builder** (`/builder/`) — tooling, recorded for completeness.

---

## 3. B — Validation against the supervisor-prep criteria

### 3.1 Criteria as applied (quoted with file:line)

From `../supervisor-prep/prompts/viability-classification-guidelines.md`:

| Ref | Criterion (abridged quote) |
|---|---|
| §1.1 `:8` | "**Application Fees**: Strictly exclude programs that require an application fee." |
| §1.1 `:9` | "**Age Limits**: Strictly exclude programs with any upper age limits that would exclude a 45-year-old applicant" |
| §1.1 `:10` | "**Mandatory Written Entrance Exams**" — GRE excluded from this clause, interviews/MCQ fine |
| §1.1 `:14` | "**Mandatory GRE Requirements**: Strictly exclude any program that makes GRE mandatory or strongly recommended." |
| §1.1 `:15` | "**Funding**: Only consider opportunities with guaranteed **100% full funding** coverage (full tuition waiver compulsory + living stipend/RA/TA compulsory)" |
| §1.1 `:16` | "**Application Deadlines**: Only consider opportunities with **2025** application deadlines and cycles" *(stale wording — see §3.6)* |
| §1.1 `:17` | "**Ethical Red Flags**" |
| §1.2 `:21` | "**Academic Affiliation**: Must be a faculty member at a reputable university or research institute." |
| §1.2 `:22` | "**Active PhD Supervision**: Must appear to be an active, PhD-granting faculty member." |
| §1.2 `:23` | "**Research Alignment**: Supervisor's research must align with the applicant's profile" |
| §1.2 `:24` | "**Health Ecosystem Viability**" — world-class medical infrastructure + confirmed access to named immunotherapy |

From `../supervisor-prep/prompts/research-without-reference/super-prompt-research.md:18`:
*"Medical Ecosystem (Ivonescimab/HoP): Location must have world-class bispecific antibody access
(UK, Germany, Switzerland, Canada, China, USA)."* and `:21` *"100% Full Funding … No application fees."*

Applicant profile (`../supervisor-prep/config/profile.json`): control × embodied AI × world models,
μ-analysis / MPC / robustness; preferred locations at `:232–245` include **USA** and **France**.

**Alignment verdict scale used here:** *strong* = directly on the control/world-model/embodied axis;
*partial* = adjacent (agents, safety, evaluation, robot learning); *weak* = different discipline
(NLP theory, organizational sociology, management).

### 3.2 Supervisor-grade matrix — 9 people

Legend: **PASS** = supervisor-level gauntlet passes and the person is AMS-core with no documented hard
exclusion → add now. **HOLD** = supervisor-grade but not AMS-core / only speaker-invitation evidence →
not added this pass. **FAIL** = fails a named criterion. **UNK** = evidence not obtainable.

| # | Person | §1.2 Academic affiliation | §1.2 Active PhD supervision | §1.2 Research alignment (current profile) | §1.1 Funding | §1.1 Application fee | §1.1 GRE / written exam | §1.1 Age | §1.2 Health ecosystem | Overall |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | **Weiyan Shi** | **PASS** — Assistant Prof., Northeastern (ECE + Khoury CS) | **PASS** — 7 current PhD students listed | **partial** — agents/meta-agents; no control theory | **UNK** — group grants only (Schmidt Sciences, Coefficient Giving, Samsung); no stipend guarantee stated | **UNK** — Northeastern PhD fee not checked | **UNK** | no limit stated (UNK) | **PASS (operator-declared)** — USA named at super-prompt `:18`; Ivonescimab/HoP access **UNK** | **PASS → add** |
| 2 | **Christopher D. Manning** | **PASS** — Siebel Professor, Stanford | **PASS** — explicit statement + PhD-graduate page | **weak** — NLP/LMs; AMS is a 2026 side-direction | **UNK** — Stanford package not stated on fetched pages | **UNK** — Stanford fee not in fetched sources | **UNK** | no limit stated (UNK) | **PASS (operator-declared)**; access **UNK** | **PASS → add** |
| 3 | **Christopher Potts** | **PASS** — Professor, Stanford (Linguistics + courtesy CS) | **PASS** — advises Soylu; chairs PhD-granting dept | **weak** — semantics/pragmatics + compound AI systems | **UNK** | **UNK** | **UNK** | no limit stated (UNK) | **PASS (operator-declared)**; access **UNK** | **PASS → add** |
| 4 | **Arvind Karunakaran** | **PASS** — Assistant Prof., Stanford MS&E | **UNK/likely** — PhD-granting dept; no advising statement captured | **FAIL (weak)** — organizational sociology, ethnography; no ML/control | **UNK** | **UNK** | **UNK** | no limit stated | **PASS (operator-declared)** | **FAIL — alignment** |
| 5 | **Akari Asai** | **PASS** — Assistant Prof., CMU LTI (+ ML, AI2) | **PASS** — "hiring PhD students… Fall 2027 start" | **weak/partial** — NLP agents, deep research | **UNK** | **FAIL** — CMU SCS $80 early / $100 final, only "some programs may choose to waive" | **UNK** — page references GRE deadlines | no limit stated | **PASS (operator-declared)** | **FAIL — application fee** |
| 6 | **Graham Neubig** | **PASS** — CMU (per workshop page); title **UNK** | **UNK** — no page reached | **weak/partial** — NLP, agents | **UNK** | **FAIL** — CMU SCS fee | **UNK** | UNK | **PASS (operator-declared)** | **FAIL — application fee + UNK** |
| 7 | **Chelsea Finn** | **PASS** — Assistant Prof., Stanford CS & EE | **UNK/likely** — PhD-granting dept; no advising statement captured | **STRONG (core profile)** — robot learning, RL, meta-learning | **UNK** | **UNK** | **UNK** | no limit stated | **PASS (operator-declared)** | **HOLD** — not AMS-core; only a speaker invitation in these sources |
| 8 | **Bo Li** | **PASS** — Abbasi Associate Prof., UIUC CS | **PASS** — "Prospective PhDs and postdocs… fill out the form"; leads SL² | **partial** — AI security/robustness ↔ `safety_reliability` | **UNK** | **UNK** — UIUC fee not checked | **UNK** | no limit stated | **PASS (operator-declared)** | **HOLD** — not AMS-core; speaker invitation only |
| 9 | **Hamid Mazloomi** | **PASS** — Associate Prof., Rennes School of Business | **FAIL (likely)** — supervision possible only in "PhD in Management"; no CS/ML program | **FAIL (weak)** — AI-enabled business models; management/strategy | **UNK** — no funding statement | **UNK** | **UNK** | no limit stated | **UNK** — France not named in either viability list | **FAIL — domain, supervision, health UNK** |

### 3.3 Non-supervisor class (17) — why they get no researcher page

Criterion §1.2 `:22` ("active, PhD-granting faculty member") fails for all 17; several also fail
§1.2 `:21`. They are still useful contacts and are recorded in §2 for completeness.

| Person | Status | Why not a supervisor page |
|---|---|---|
| Ananjan Nandi | founder (stealth) + researcher; **Master's** | no PhD, not faculty |
| Derek Chong | Stanford NLP researcher; ASRI co-founder | student/researcher status unconfirmed; no page reachable |
| Dilara Soylu | 2nd-year PhD student (Stanford) | student |
| Barrett Lattimer | PhD student (Northeastern) | student |
| Simon Yu | PhD student (Northeastern) | student |
| Xu Li | 1st-year PhD student (Northeastern) | student |
| Jiuding Sun | undergrad (2023 site) / student-status | student |
| Eunice Yiu | postdoc (CHATS Lab, CBAI Fellow) | postdoc, not faculty |
| Apurva Gandhi | PhD student (CMU) | student |
| Zichen Liu | Google DeepMind | industry, no faculty evidence |
| Jenny Zhang | PhD candidate (UBC), Recursive | student + industry |
| Yuandong Tian | Recursive | industry |
| Chen Sun | Google DeepMind | industry |
| Darvin Yi | Scale AI | industry |
| Jess Bergs | UK AI Security Institute | government |
| Rishi Bommasani | **Senior Research Scholar**, Stanford HAI | research staff, not faculty |
| Yi Tay | Google DeepMind | industry |

### 3.4 The funding and health-ecosystem unknowns (explicit, not glossed)

- **Funding is UNKNOWN for all nine supervisor-grade people.** No personal page, lab page or workshop page
  in these eleven sources states a tuition waiver + stipend guarantee. Shi's group page names project
  funders only; Manning's and Potts' pages say nothing about funding; Asai's page says she is hiring but not
  what the package is. **Do not record "fully funded" for any of them.** The wiki pages in §4 therefore say
  UNKNOWN, not PASS.
- **Health-ecosystem viability is UNKNOWN beyond jurisdiction.** All eight US-based candidates sit in the
  **USA**, which the operator's own research prompt names as acceptable (`super-prompt-research.md:18`) and
  `profile.json:234` lists as preferred. That is an *operator-declared* override, not an independent
  confirmation: the guideline's own example list at `viability-classification-guidelines.md:24` does **not**
  include the USA, and specific Ivonescimab / HoP access cannot be confirmed from any fetched page.
  Rennes/France is in `profile.json:239` but in neither viability list → **UNKNOWN**.
- **The "2025 deadlines" clause (`:16`) is stale.** The cycle documented on the CMU portal is Fall **2027**
  (application opens 9 Sep 2026; early deadline 18 Nov 2026; final deadline 9 Dec 2026). Read literally,
  every current-cycle program fails `:16`; read as "current cycle", CMU's dates are in-window. This should be
  fixed in the guideline before it is used as a hard filter — flagged, not silently applied.
- **Age**: no fetched page states an age limit. Recorded as "no limit stated" (not as "verified no limit").

### 3.5 What source 10 (CMU SCS admissions) actually establishes

Read from `https://admissions.scs.cmu.edu/portal/apply_gr#HERE` (fetched 2026-12-04). Facts relevant to the
criteria — **no people are invented from this page**:

| Fact | Quote / detail | Criteria consequence |
|---|---|---|
| Cycle | "Our application opens on September 9, 2026 for Fall 2027 Admissions." | §1.1 `:16` — current cycle, not 2025 |
| Deadlines | "Early Deadline: November 18, 2026 (3 p.m. EST)"; "Final Deadline: December 9, 2026 (3 p.m. EST)" | dates usable |
| **Application fee** | "Early Deadline: **$80 per program**"; "Final Deadline: **$100 per program**"; "**Some programs may choose to waive** the application fee. Information about fee waivers will be displayed when you select a program" | **§1.1 `:8` hard exclusion triggered** for Akari Asai / Graham Neubig (CMU). A waiver is *possible but not guaranteed* — treat as FAIL unless a waiver is confirmed |
| GRE | Section headed "TOEFL, IELTS, & **GRE** Deadlines": "If you need to take/retake your TOEFL, IELTS and/or GRE for this application… take the exam no later than November 25, 2026" | GRE is at least accepted and may be required by some programs → **UNKNOWN**, must check per program; §1.1 `:14` could trigger |
| Funding | nothing on the page | **UNKNOWN** |
| Age / written exams / ethics | nothing on the page | **UNKNOWN** (no exclusion evidence either) |

### 3.6 Alignment stated plainly (as requested)

| Candidate | Alignment with the applicant's **current** profile (control × embodied AI × world models, MPC, robustness) | AMS relevance | Verdict |
|---|---|---|---|
| Weiyan Shi (Northeastern) | **partial** — agent systems/safety, no control theory or world models; the bridge is runtime assurance and evaluation | **strong** — senior AMS faculty, workshop co-organizer | add as AMS contact, not as a control supervisor |
| Christopher D. Manning (Stanford) | **weak** — NLP/LM; AMS is a 2026 side-direction | **strong** — AMS co-author, panel moderator | add as AMS contact |
| Christopher Potts (Stanford) | **weak** — semantics/pragmatics + compound AI systems | **strong** — AMS co-author | add as AMS contact |
| Akari Asai (CMU) | **weak/partial** — NLP agents and AI-for-science; no control | **partial** — agent evaluation/oversight overlaps | not added (fee) |
| Chelsea Finn (Stanford) | **strong** — robot learning/RL/meta-learning (core profile) | **weak** — workshop speaker only | HOLD — belongs to a core-profile pass, not this one |
| Bo Li (UIUC) | **partial** — robustness/security ↔ `safety_reliability` | **weak** — speaker only | HOLD |
| Arvind Karunakaran (Stanford) | **weak** — organizational sociology | **strong** (management-science pillar of AMS) | not added as a PhD target |
| Hamid Mazloomi (Rennes SB) | **weak** — management/strategy; AI business models | **weak** — no agent-systems work | not added |

---

## 4. C — Ready-to-apply additions for the three PASS candidates

Destination: `../supervisor-prep/data/wiki/researchers/`. Frontmatter keys are copied exactly from
`mahmoud_assran.md` and `randall_balestriero.md` (`tags`, `aliases`, `affiliation`, `research_areas`,
`first_seen`, `last_updated`). Body follows `../supervisor-prep/prompts/wiki-schema.md:98–140`
(Timeline → Research Focus → Key Publications → Funding & PhD Opportunities → Relevance).

**Verified before writing this section** (all read-only, in `/tmp`, no repo file touched):

- each frontmatter block parses with the repo's own `_frontmatter()` and yields exactly those six keys;
- `adverge.opportunity_explorer._supervisors()` returns all three pages, scoring **Shi 60 / Manning 30 /
  Potts 10** once the new profile group exists (vs **Shi 20 / others 0** with today's `profile.json`) —
  i.e. the AMS field is what makes these pages rank;
- `WikiManager.write_page` → `update_index` → `append_log` works on a scratch wiki root and produces a
  correct `data/wiki/index.md` line.

### 4.1 `data/wiki/researchers/weiyan_shi.md`

```markdown
---
tags: [researcher]
aliases: ["Weiyan Shi", "we.shi", "shi_weiyan"]
affiliation: Northeastern University (Assistant Professor, Electrical & Computer Engineering and Khoury Computer Science, 2024–) / Stanford NLP (Postdoc, 2024) / Columbia University (PhD, Computer Science, 2023)
research_areas: ["Agent Management Science", "Meta-Agents", "Agent Orchestration", "Agent Safety", "Human-AI Interaction", "LLM Persuasion", "Multi-Agent RL"]
first_seen: 2026-12-04
last_updated: 2026-12-04
---

# Weiyan Shi

**Weiyan Shi** is an Assistant Professor at Northeastern University (joint appointment in Electrical & Computer Engineering and Khoury Computer Science) and the senior faculty co-lead of the Agent Sciences Research Initiative (ASRI). Her stated interests are "Agents Managing Agents, Human-AI Interaction, and AI Safety" (wyshi.github.io). She is the senior author on **Agent Management Science** (ASRI Research, Dec 2026) and on the **Shepherd** meta-agent framework, and she co-organizes the NeurIPS 2026 workshop *Managing Agents that Manage Agents*.

## Career Timeline
- **2015**: B.S. Mathematics, Renmin University of China
- **2016**: M.A. Statistics, University of California, Berkeley
- **2018**: Data Scientist, [24]7.ai
- **2023**: Ph.D. Computer Science, Columbia University
- **2024**: Postdoc, Stanford NLP, Stanford University
- **2024–present**: Assistant Professor, ECE & Khoury Computer Science, Northeastern University (PI, CHATS Lab)

## Research Focus
- **Agents managing agents / AMS**: Shepherd (reversible execution traces for meta-agents), the NeurIPS 2026 Meta-Agents workshop, and the AMS position paper — the agent-management half of the applicant's "agent orchestration" extension.
- **Multi-agent RL and user simulation**: "Simulator Collapse", "Verbalized Sampling" (mode-collapse mitigation), multi-turn persuasion and negotiation.
- **AI safety**: multi-turn tool-using agent safety ("Unsafer in Many Turns", ICML 2026), harmfulness/refusal separation, ToolShield, selective differential privacy and privacy awareness in AI agents.
- **Human-AI interaction**: AI-driven persuasion (donation persuasion, Cicero in negotiation), CultureBank.

## Key Publications
- **"Agent Management Science"** — Lattimer, Chong, Nandi, Li, Soylu, Yu, Sun, Manning, Karunakaran, Shi. ASRI Research, 1 Dec 2026. Blog: agent-sciences.org/blog/ams/
- **"Shepherd: Enabling Programmable Meta-Agents via Reversible Agentic Execution Traces"** — Simon Yu, Derek Chong, Ananjan Nandi, Dilara Soylu, Jiuding Sun, Christopher D. Manning, Weiyan Shi. arXiv:2605.10913 (May 2026); accepted NeurIPS 2026. Code: github.com/shepherd-agents/shepherd
- **"Verbalized Sampling: How to Mitigate Mode Collapse and Unlock LLM Diversity"** (2025) — listed on her research page.
- **"Unsafer in Many Turns: Benchmarking and Defending Multi-Turn Safety Risks in Tool-Using Agents"** — Xu Li, Simon Yu, Minzhou Pan, Yiyou Sun, Bo Li, Dawn Song, Xue Lin, Weiyan Shi. ICML 2026.

## Funding & PhD Opportunities
- **Active PhD supervision — evidenced, not inferred**: the CHATS Lab group page (wyshi.github.io/group.html, fetched 2026-12-04) lists seven current PhD students — Simon Yu, Jiachen Zhao, Mingqi Gao, Jingheng Ye, Huiqi Zou, Xu Li, Barrett Lattimer — plus one postdoc (Eunice Yiu, CBAI Fellow) and undergraduate researchers. Xu Li's page confirms "advised by Prof. Weiyan Shi in Chats Lab"; Barrett Lattimer's page confirms "doing my PhD at Northeastern University being advised by Weiyan Shi".
- **Recruitment**: the homepage carries a "Prospective students and postdocs, please check out this page" pointer (the linked page was not resolved in this pass).
- **Funding signals (group-level, not a PhD guarantee)**: her group page's funding block names Schmidt Sciences, Coefficient Giving (formerly Open Philanthropy) and Samsung; her news notes an AI2050 Early Career Fellowship (Schmidt Sciences), a Samsung grant for AI-safety research, and a Massachusetts AI Hub grant. These are project grants, not evidence of a guaranteed full PhD package.
- **UNKNOWN, must be checked before applying**: per-student tuition waiver + stipend guarantee; Northeastern PhD application fee; GRE policy; written-exam requirement.

## Relevance to My Work
- **Directional, not core.** Shi is not a control/world-model PI; the bridge is *systems* rather than mathematics: Shepherd's execution traces, fork/replay and supervision are a concrete testbed for runtime assurance, invariant checking and rollback semantics — i.e. control-theoretic safety properties applied to agent *organizations* rather than to latent dynamics.
- **Highest-value contact for the AMS extension**: she is the senior faculty co-author on both AMS artefacts and co-organizer of the workshop, so a cold email about "formal supervision/rollback guarantees for meta-agent systems" has an obvious addressee.
- **Strong supervision environment**: seven PhD students in her lab is direct evidence of an active, PhD-granting group.
```

### 4.2 `data/wiki/researchers/christopher_d_manning.md`

```markdown
---
tags: [researcher]
aliases: ["Christopher D. Manning", "Christopher Manning", "Chris Manning", "manning"]
affiliation: Stanford University (Thomas M. Siebel Professor in Machine Learning; Professor of Linguistics and of Computer Science; Senior Fellow, Stanford HAI; founder of the Stanford NLP Group)
research_areas: ["Natural Language Processing", "Language Models", "Agent Management Science", "Meta-Agents", "Machine Reasoning", "Computational Linguistics"]
first_seen: 2026-12-04
last_updated: 2026-12-04
---

# Christopher D. Manning

**Christopher D. Manning** is the inaugural Thomas M. Siebel Professor in Machine Learning in the Departments of Linguistics and Computer Science at Stanford University, a co-founder and Senior Fellow of the Stanford Institute for Human-Centered Artificial Intelligence (HAI), and the founder of the Stanford NLP Group (ai.stanford.edu/~manning/). He is a co-author of the **Agent Management Science** position paper, a co-author on **Shepherd**, and the moderator of the NeurIPS 2026 *Managing Agents that Manage Agents* workshop panel on governance of meta-agents.

## Career Timeline
- **Ph.D. era / early career**: computational linguistics and statistical NLP; co-author of *Foundations of Statistical Natural Language Processing* (Manning & Schütze, 1999) and *Introduction to Information Retrieval* (Manning, Raghavan & Schütze, 2008).
- **Stanford**: Professor in Linguistics and Computer Science; founder of the Stanford NLP group; co-founder and Senior Fellow of Stanford HAI.
- **Past President of the ACL (2015)**; ACM Fellow, AAAI Fellow, ACL Fellow.
- **2023–2025**: three successive ACL Test of Time Awards; **2024**: IEEE John von Neumann Medal.
- **2026**: PNAS Special Feature on Law in the Age of Generative AI; EACL 2026 Best Paper ("Humans and transformer LMs: Abstraction drives language learning"); Stanford NLP 25th Anniversary Reunion held Oct 2025.

## Research Focus
- **Neural NLP and language models**: sentiment analysis, paraphrase detection, GloVe word vectors, attention, neural machine translation, question answering, self-supervised pre-training, tree-recursive neural networks, machine reasoning, summarization, dependency parsing.
- **Linguistic structure**: Stanford Dependencies and Universal Dependencies; ergativity and complex predicates.
- **Agent management science (2026)**: co-author of the AMS position paper; workshop moderator on governance/oversight of meta-agents. This is a *new* direction on his publication record, not his historical core.
- **Open-source NLP**: Stanford CoreNLP, Stanza.

## Key Publications
- **"Agent Management Science"** — Lattimer, Chong, Nandi, Li, Soylu, Yu, Sun, Manning, Karunakaran, Shi. ASRI Research, 1 Dec 2026.
- **"Shepherd: Enabling Programmable Meta-Agents via Reversible Agentic Execution Traces"** — Yu, Chong, Nandi, Soylu, Sun, Manning, Shi. arXiv:2605.10913 (May 2026); NeurIPS 2026.
- *Foundations of Statistical Natural Language Processing* (MIT Press, 1999); *Introduction to Information Retrieval* (Cambridge, 2008).
- CS224N "Natural Language Processing with Deep Learning" (course, Stanford).

## Funding & PhD Opportunities
- **Active PhD supervision — explicit**: his page states "I have a page listing all my Ph.D. graduates. You can find all my current students on the Stanford NLP Group People page", and "PhD students in CS/Linguistics or allied fields: please contact me directly about research opportunities." He also states "I often employ a couple of masters students."
- **UNKNOWN, must be checked before applying**: Stanford PhD funding package (tuition + stipend) is not stated on the fetched pages; the Stanford application fee, GRE policy and any age limits are not stated on the fetched pages. The nlp.stanford.edu group/people pages were unreachable from this host during this pass (connection failed), so the group roster could not be captured.
- **Contact route stated on the page**: contact him directly about research opportunities; department admissions route is the Stanford Linguistics / Computer Science graduate program.

## Relevance to My Work
- **Weak on mathematics, strong on organisational surface.** Manning's contribution to AMS is the *language-model and evaluation* layer, not stability theory. The realistic bridge is evaluation methodology: his group's NLP evaluation rigour applied to agent-management benchmarks (does a supervision structure actually generalise, or is it tuned to the benchmark?).
- **Supervision environment is the strongest in the ASRI set**: an established Stanford NLP group with an explicit "contact me directly" invitation for PhD students.
- **Caveat**: an established NLP PI takes students whose interests match NLP/agents; a control-theory proposal would need to be framed as an *evaluation and oversight* proposal, not a μ-analysis proposal.
```

### 4.3 `data/wiki/researchers/christopher_potts.md`

```markdown
---
tags: [researcher]
aliases: ["Christopher Potts", "Chris Potts", "cgpotts"]
affiliation: Stanford University (Professor of Linguistics and, by courtesy, Computer Science; Chair, Department of Linguistics, 2020–present; Faculty Affiliate, Stanford HAI)
research_areas: ["Computational Semantics and Pragmatics", "Language Models", "Agent Management Science", "LLM Evaluation", "Self-Improving Compound AI Systems"]
first_seen: 2026-12-04
last_updated: 2026-12-04
---

# Christopher Potts

**Christopher Potts** is Professor of Linguistics and, by courtesy, Professor of Computer Science at Stanford University and Chair of the Department of Linguistics (2020–present). He is a co-author of the **Agent Management Science** position paper and an ASRI collaborator; his group is the Stanford NLP home of compound-AI-system work (he advises Dilara Soylu, who "lead[s] the fine-tuning infrastructure for DSPy").

## Career Timeline
- **1999**: B.A., New York University (Linguistics major, German minor)
- **2000**: M.A., University of California, Santa Cruz (Linguistics)
- **2003**: Ph.D., University of California, Santa Cruz (Linguistics)
- **2003–2008**: Assistant Professor, Department of Linguistics, University of Massachusetts Amherst
- **2008–2009**: Associate Professor (untenured), UMass Amherst
- **2009–2016**: Associate Professor (tenured), Department of Linguistics, Stanford University
- **2016–present**: Professor, Department of Linguistics, Stanford University
- **2020–present**: Chair, Department of Linguistics; Member, Bio-X; Faculty Affiliate, Stanford HAI

## Research Focus
- **Computational semantics and pragmatics**; the "Foundation Models and Linguistic Theory" research lab and courses (LINGUIST 289R/282) — the linguistics side of what language models encode.
- **Compound AI systems / agents**: through his group's work on self-improving compound AI systems and DSPy fine-tuning infrastructure; this is the connection to the ASRI AMS agenda.
- **LLM evaluation** in the "does the system actually do the task" sense, which is the part of AMS that a control theorist can contribute to (benchmarks, generalisation, failure modes).

## Key Publications
- **"Agent Management Science"** — Lattimer, Chong, Nandi, Li, Soylu, Yu, Sun, Manning, Karunakaran, Shi. ASRI Research, 1 Dec 2026.
- Potts' own publication list is maintained on his site (web.stanford.edu/~cgpotts/papers); not exhaustively re-verified in this pass.

## Funding & PhD Opportunities
- **Active PhD supervision — evidenced**: Dilara Soylu's page states "I am a second-year Ph.D. student at Stanford University advised by Christopher Potts"; Potts chairs a PhD-granting department (Linguistics) and holds a courtesy appointment in Computer Science.
- **UNKNOWN, must be checked before applying**: Stanford PhD funding package (tuition + stipend) is not stated on the fetched pages; application fee, GRE policy and age limits are not stated on the fetched pages.
- **Recruitment signal**: none captured in this pass — his site has a "Group" section but the group page was not fetched (404 on the guessed URL).

## Relevance to My Work
- **Weak on mathematics, strong on evaluation and language.** The bridge to a control/world-model profile is through *evaluation of agent systems* (does the managed organisation actually improve the metric, and does the improvement generalise?) rather than through stability analysis.
- **Second-order value**: his group is where the AMS paper's "self-improving compound AI systems" thread is developed, so he is a sensible second contact if Shi/Manning do not respond.
```

### 4.4 Optional — one lab page (`data/wiki/researchers/` sibling: `data/wiki/labs/agent_sciences_research_initiative.md`)

Lab frontmatter has no fixed key set; this uses the keys present in `ami_labs.md`
(`tags`, `aliases`, `institution`, `country`, `first_seen`, `last_updated`). `funding_models` is deliberately
**omitted** because no funding evidence exists.

```markdown
---
tags: [lab]
aliases: ["ASRI", "Agent Sciences Research Initiative", "agent-sciences.org"]
institution: Distributed — Stanford University / Northeastern University / UC Berkeley
country: USA
first_seen: 2026-12-04
last_updated: 2026-12-04
---

# Agent Sciences Research Initiative (ASRI)

**ASRI** is a distributed research initiative described on its site as "a team of researchers at Stanford, Northeastern, and UC Berkeley" working on "understanding agents and how to work with them". It publishes the **Agent Management Science** position paper (1 Dec 2026), hosts the open-source **Shepherd** meta-agent framework (`shepherd-agents.ai`), and runs the NeurIPS 2026 workshop *Managing Agents that Manage Agents*. IEEE Spectrum describes it as "cofounded by [Derek] Chong and [Weiyan] Shi".

## People
Faculty: [[Christopher D. Manning]], [[Christopher Potts]], [[Arvind Karunakaran]], [[Weiyan Shi]].
Researchers/students: Derek Chong, Ananjan Nandi, Dilara Soylu, Barrett Lattimer, Simon Yu, Xu Li, Jiuding Sun, Eunice Yiu (postdoc).

## Relevance
ASRI is the institutional anchor for the "agent management science / agent orchestration" search extension. It is **not** a degree-granting body — PhD supervision happens through the members' home departments (Stanford CS/Linguistics/MS&E, Northeastern ECE/Khoury CS, CMU LTI).
```

### 4.5 Ingestion command (the load path) and verification

The wiki is a **filesystem store**, not a database: `data/wiki/researchers/*.md` is read directly by
`adverge/opportunity_explorer.py:20` (`RESEARCHERS = ROOT / "data" / "wiki" / "researchers"`), by
`scripts/wiki_manager.py:93` (`list_pages`), and served by `scripts/wiki_server.py`. "Ingestion" is
therefore: put the file at the slug path, then rebuild `index.md` + append `log.md` **through
`WikiManager`**, which is the atomic/validated path (`scripts/wiki_manager.py:81 write_page`,
`:118 update_index`, `:165 append_log`).

```bash
cd ../supervisor-prep

# 1. create the three pages exactly as in §4.1–4.3 (bytes matter only for frontmatter validity)
#    e.g. via the editor/diff this document was prepared for:
#      data/wiki/researchers/weiyan_shi.md
#      data/wiki/researchers/christopher_d_manning.md
#      data/wiki/researchers/christopher_potts.md

# 2. rebuild the index from disk and append the wiki log (no LLM, no network)
python3 - <<'PY'
import sys; sys.path.insert(0, ".")
from pathlib import Path
from scripts.wiki_manager import WikiManager

wm = WikiManager("data/wiki")
pages = {
    "weiyan_shi": ("Weiyan Shi",
        "Northeastern ECE/Khoury CS; CHATS Lab PI; Agent Management Science, meta-agents, agent safety"),
    "christopher_d_manning": ("Christopher D. Manning",
        "Stanford Siebel Professor; Stanford NLP Group founder; AMS co-author, meta-agent governance"),
    "christopher_potts": ("Christopher Potts",
        "Stanford Linguistics chair; compound AI systems, self-improving agents; AMS co-author"),
}
for slug, (name, summary) in pages.items():
    path = Path("data/wiki/researchers") / f"{slug}.md"
    assert path.exists(), f"missing page: {path}"
    wm.update_index("researchers", name, summary)   # rebuilds index.md from disk
    wm.append_log("sync", f"researcher page added: {name} (ASRI/AMS extraction 2026-12-04)")
print("researchers now:", len(wm.list_pages("researchers")))
PY
```

Verification that the pages are live for the pipeline (works with today's profile, before §6 is applied —
it will rank Shi only; after §6 all three rank):

```bash
cd ../supervisor-prep
python3 - <<'PY'
import sys; sys.path.insert(0, ".")
from adverge.opportunity_explorer import _supervisors, _profile_terms
for r in _supervisors(_profile_terms()):
    print(r["match"], "|", r["title"], "|", r["org"][:70])
PY
# expected before §6:  20 | Weiyan Shi | ...      (Manning/Potts 0)
# expected after  §6:  60 | Weiyan Shi | ...
#                      30 | Christopher D. Manning | ...
#                      10 | Christopher Potts | ...
python -m pytest tests/test_wiki_manager.py -q     # CRUD/index/log suite still green
```

**Integration note:** `data/wiki` is a shipped path — `../supervisor-prep/guidelines/ARCHITECTURE.md:782–786`
lists it among paths that "silently make the existing artifact stale". Adding these pages means the packaged
`.deb` in `dist/` should be rebuilt before shipping (not reinstalled, per the repo's own rule).

---

## 5. D — Job-search additions

Read: `../job-search/config/default.yaml` (1669 lines, 12 scenarios) and
`../job-search/config/opportunity_sources.json` (18 lines).

### 5.1 Required change — scenario `research` only (smallest set)

`research` is described as *"Deep research and AI safety roles"* and is the scenario whose
`approved_titles`/`tech_safety_keywords` already frame the applicant's research vocabulary
(`default.yaml:12–153`). Adding AMS to one scenario makes both terms searchable and keeps the diff minimal.

**Insertion A — `../job-search/config/default.yaml`, after line 23 (`    - Reinforcement Learning Scientist`),
before line 24 (`    tech_safety_keywords:`):**

```yaml
    - Agent Systems Researcher
    - Multi-Agent Systems Researcher
    - Agent Management Researcher
    - Agent Orchestration Engineer
    - Agent Evaluation Researcher
    - Meta-Agent Researcher
```

Context after the edit (lines 12–24 become):

```yaml
  research:
    description: Deep research and AI safety roles
    approved_titles:
    - AI Safety Engineer
    - AI Control Engineer
    - Control Engineer
    - Research Scientist
    - AI Scientist
    - ML Optimization
    - World Model Researcher
    - Reasoning & Planning Scientist
    - Reinforcement Learning Scientist
    - Agent Systems Researcher          # ← new
    - Multi-Agent Systems Researcher    # ← new
    - Agent Management Researcher       # ← new
    - Agent Orchestration Engineer      # ← new
    - Agent Evaluation Researcher       # ← new
    - Meta-Agent Researcher             # ← new
    tech_safety_keywords:
```

**Insertion B — same file, after line 142 (`    - robotics residency`), before line 143
(`    deal_breakers:`):**

```yaml
    # Agent Management Science / agent orchestration (ASRI extraction, 2026-12-04)
    - agent management science
    - agent orchestration
    - meta-agent
    - meta-agents
    - multi-agent systems
    - agent supervision
    - supervisor agent
    - agent harness
    - agentic systems
    - agent evaluation
    - agent reliability
    - agent runtime
    - agent swarms
    - orchestration policy
```

Both blocks were YAML-validated by splicing them into a copy of the real `default.yaml`
(`yaml.safe_load`): `scenarios.research.approved_titles` becomes **15 entries** (9 existing + 6 new) and
`scenarios.research.tech_safety_keywords` becomes **131 entries** (117 existing + 14 new), with all 12
scenarios still parsing.

### 5.2 Optional second scenario — `ai_lab_research` (only if frontier-lab roles matter)

`ai_lab_research` targets "Research Scientist roles at frontier AI labs" (`default.yaml:557–691`).
It uses 6-space indentation. **Insertion A — after line 571 (`      - Research Intern`), before line 572
(`    tech_safety_keywords:`):**

```yaml
      - Agent Systems Researcher
      - Meta-Agent Researcher
      - Agent Orchestration Engineer
```

**Insertion B — after line 677 (`      - state estimation`), before line 678 (`    deal_breakers:`):**

```yaml
      - agent management science
      - agent orchestration
      - meta-agent
      - multi-agent systems
      - agent supervision
      - agent harness
      - agent evaluation
```

### 5.3 Why not the other scenarios / not `opportunity_sources.json`

- `general`, `corporate`, `sre`, `data_ai`, `oil_gas`, `startup`, `residency` — wrong role family; adding
  AMS there would dilute their title filters (and `sre`'s `salary_min: 150000` would reject research pay).
- `academic` / `phd_excellence` — these are PhD *opportunity* scenarios; "agent management science" is not
  yet an advertised PhD title anywhere in the corpus, so adding it there creates empty queries. Revisit once
  §4 pages and §6 query generation have run for a cycle.
- `../job-search/config/opportunity_sources.json` is a **sector → source-family map** ("contract_env",
  "dataset_bounty", "employment", "eval_contract") whose values are prose descriptions, not keyword lists.
  There is no keyword/field slot to extend; changing it would mean inventing schema. **No change proposed
  here.** If AMS-specific *sources* are wanted later, the correct targets are `employment`'s source registry
  (`src/discovery`) and `config/curated_sources.yaml` (§5.4).
- Optional code-level follow-on (not required for searchability): `src/discovery/queries.py:84 ROLE_FAMILIES`
  drives the Layer-2 title fan-out; without a new family, the new titles produce only exact-quoted Layer-1
  queries. Add a family only if Layer-1 recall proves too thin.

### 5.4 Optional — scan ASRI's own pages as sources

`../job-search/config/curated_sources.yaml` (`lab_pages`, read at the start of every run) is the natural place
to pick up future AMS postings. Append under `lab_pages:` (after the `generatorresidency.org` entry):

```yaml
- url: https://agent-sciences.org/
  name: Agent Sciences Research Initiative (ASRI)
  enabled: true
- url: https://meta-agents-workshop.github.io/
  name: NeurIPS Meta-Agents Workshop
  enabled: true
- url: https://github.com/shepherd-agents/shepherd
  name: Shepherd (meta-agent substrate)
  enabled: true
```

---

## 6. E — Supervisor-prep additions

### 6.1 Exact JSON block for `../supervisor-prep/config/profile.json`

**Insert at line 166** — between the closing `],` of `"bridge_terms"` (line 165) and `"target_roles": [`
(line 167). Keep the 2-space indent and the comma after the new array.

```json
  "agent_management_science": [
    "agent management science",
    "agent orchestration",
    "meta-agent",
    "meta-agents",
    "agent supervision",
    "supervisor agent",
    "agent harness",
    "multi-agent orchestration",
    "multi-agent system",
    "agent evaluation",
    "agent reliability",
    "agentic system",
    "orchestration policy",
    "agent workflow optimization",
    "agent system design"
  ],
```

Validated: the block parses as JSON in place and is picked up automatically by
`adverge/opportunity_explorer.py:72–84` (`_profile_terms` iterates every list value in the profile) and by
`scripts/context_tools.py:663–676` (dumps the whole profile into the skill-gap prompt). No other change is
needed for those two consumers.

### 6.2 Consumers that hard-code the group list and must learn the new key

| File | Lines (today) | What to add |
|---|---|---|
| `../supervisor-prep/scripts/profile_scorer.py` | `:41–51` `DIMENSION_WEIGHTS` | `"agent_management_science": 1.0,` after `"bridge_terms": 1.5,` (`:49`) |
| `../supervisor-prep/scripts/opportunity_ops/scoring.py` | `:55–65` `ALIGNMENT_GROUPS` | same line after `"bridge_terms": 1.5,` (`:63`); leave `SKILL_GROUPS` (`:67–76`) unchanged — AMS is alignment, not a technical skill |
| `../supervisor-prep/scripts/opportunity_ops/discovery.py` | `:628–631` vocabulary tuple | add `"agent_management_science"` to the tuple |
| **`../supervisor-prep/scripts/opportunity_ops/discovery.py`** — **the query-generation file** | `:755–766` `anchors`/`bridge` | `+ _profile_value(profile, "agent_management_science")[:3]` in `anchors` and `+ _profile_value(profile, "agent_management_science")[:3]` in `bridge` |
| `../supervisor-prep/scripts/source_adapter.py` | `:368–375` field/cap tuple | `("agent_management_science", 2),` after `("safety_reliability", 2),` (`:374`) — this is what turns the group into `"…" "PhD position"` search phrases (`:378–390`) |
| `../supervisor-prep/scripts/deep_matcher.py` | `:115–123` `dimension_labels` | `"agent_management_science": "Agent Management Science",` after `"bridge_terms"` (`:122`) so the LLM matcher prompt shows it |

The single **query-generation** file that must also know the new field is
`scripts/opportunity_ops/discovery.py` — specifically `:628–631` (field vocabulary used to tag the intent)
and `:755–766` (anchor/bridge terms that become the actual quoted queries). Without those two edits the
profile group exists but never reaches a query. `scripts/source_adapter.py:368–375` is the second
query-generating site and needs the same knowledge.

### 6.3 Optional — a technical-clusters bridge (not required)

`config/technical_clusters.json` currently has `control_world_model_bridge`, `jepa_mpc_bridge`,
`embodied_world_models`, `frontier_keywords`, `search_patterns`, `role_taxonomy`. A new
`"agent_management_bridge"` cluster would feed only `source_adapter.py:402` (which reads
`control_world_model_bridge`), so it is **not needed** for the field to work; add it only if AMS queries
prove too generic.

### 6.4 Order of operations

1. `config/profile.json` (§6.1) → 2. the six consumer edits (§6.2) → 3. the three wiki pages (§4) →
2. run `python -m pytest tests/test_profile_scorer.py tests/test_opportunity_ops.py tests/test_source_adapter.py tests/test_wiki_manager.py -q`
3. run the `_supervisors` verification in §4.5 and expect the 60/30/10 ranking.

---

## 7. F — Did not pass / do not add

### 7.1 Faculty — FAIL or HOLD

| Person | Verdict | Specific criterion / reason |
|---|---|---|
| **Akari Asai** (CMU LTI) | **FAIL — application fee** | Passes §1.2 affiliation and supervision ("I am hiring PhD students… Fall 2027 start") and is a strong future contact, but CMU SCS charges **$80 early / $100 final per program** (`admissions.scs.cmu.edu/portal/apply_gr`, fetched); the page only says "some programs may choose to waive". §1.1 `:8` is a hard exclusion. **Do not add to the wiki as a viable target**; revisit only if a CMU fee waiver is confirmed. |
| **Graham Neubig** (CMU) | **FAIL — application fee + UNKNOWN** | Same CMU SCS fee. Also only speaker-level evidence here: CMU LTI pages 404'd, so title/recruitment are UNKNOWN. |
| **Arvind Karunakaran** (Stanford MS&E) | **FAIL — research alignment** | §1.2 `:23`: organizational sociology / ethnographic methods; "human-AI augmentation in the workplace". AMS's management-science anchor, but not a technical PhD supervisor for a control/embodied-AI proposal. Keep as a *collaboration* contact, not a supervisor target. |
| **Hamid Mazloomi** (Rennes SB) | **FAIL — domain + supervision + health UNK** | Business school, "Department: Management and Strategy"; PhD route is "PhD in Management" (site nav), not CS/ML; research is AI-enabled business-model innovation / interfirm knowledge transfer — **no agent-systems work**. Funding UNKNOWN. France is in `profile.json:239` but in neither viability list (`guidelines:24`, `super-prompt:18`) → health-ecosystem **UNKNOWN**. The X bio ("Strategy & innovation professor @RennesSB. I decode AI capex, neoclouds, and chips…", §1.2) does not change this. |
| **Chelsea Finn** (Stanford) | **HOLD — not AMS-core** | Supervisor-grade PASS and **strong** core-profile alignment (robot learning/RL), but the only evidence in these eleven sources is a workshop speaker slot. Add in a core-profile pass after verifying her recruitment/funding, not from this extraction. |
| **Bo Li** (UIUC) | **HOLD — not AMS-core** | Supervisor-grade PASS (SL², recruiting form) and partial alignment via `safety_reliability`, but speaker-level evidence only. Separate safety pass. |

### 7.2 Not supervisors — do not add (17)

Ananjan Nandi (founder/stealth, Master's), Derek Chong (researcher, status unconfirmed), Dilara Soylu
(PhD student), Barrett Lattimer (PhD student), Simon Yu (PhD student), Xu Li (PhD student), Jiuding Sun
(student; affiliation discrepancy), Eunice Yiu (**postdoc**, CBAI Fellow), Apurva Gandhi (PhD student),
Zichen Liu (Google DeepMind), Jenny Zhang (PhD candidate + Recursive), Yuandong Tian (Recursive), Chen Sun
(Google DeepMind), Darvin Yi (Scale AI), Jess Bergs (UK AISI), Rishi Bommasani (Senior Research Scholar,
not faculty), Yi Tay (Google DeepMind).

They are legitimate **contacts** — Shi's PhD students, Asai's future cohort, and the Shepherd maintainers —
and are recorded in §2 so a later outreach pass can use them. None satisfies §1.2 `:22`.

### 7.3 Ethics and accuracy cautions

1. **No funding claim anywhere.** Not one fetched page promises a tuition waiver or stipend. The
   supervisor-prep guideline demands *guaranteed 100% full funding*; that fact is missing for every
   candidate. The wiki pages say UNKNOWN; do not upgrade them to "fully funded" without an admissions page.
2. **ASRI is not a degree-granting institution.** It is a distributed initiative (Stanford / Northeastern /
   UC Berkeley). Do not write "PhD at ASRI"; supervision goes through a member's home department.
3. **Health-ecosystem viability is jurisdiction-level only.** USA is accepted by the operator's own prompt
   but absent from the guideline's example list; **specific Ivonescimab / HoP access is unverified**. Do not
   claim a location "passes" the medical criterion.
4. **The `#people` roles are not on the page.** `agent-sciences.org` lists names + institutions only; every
   role in §2 is backed by a separate fetched page (and marked UNKNOWN where it is not). Do not infer
   "faculty" from a name on an initiative page — Jiuding Sun is the cautionary case (ASRI says Stanford;
   his own site says Northeastern undergraduate, last updated 2023).
5. **Hamid Mazloomi has no AI/agent research and no CS PhD route.** The evidence shows a triple-accredited
   business school (Management & Strategy department; research on interfirm collaboration and AI-enabled
   business models; X bio about AI capex/chips commentary). Saying "likely no CS PhD funding" is itself an
   inference — what is *documented* is: no CS/ML department, a "PhD in Management" programme, and no funding
   statement. Treat as not viable, not as "proven unfunded".
6. **The workshop page may change.** The speakers/organizers in §2.3 are as fetched 2026-12-04; a later
   snapshot already shows an additional Scale AI talk ("Ying Liu… Environments Are the New Data"). Re-fetch
   before quoting to a third party.
7. **Do not record the X bio as a research statement.** The `og:description` was readable, the timeline was
   not; nothing in §2.4 attributes a position to a tweet.
8. **Citation hygiene for the PASS pages.** The pages quote only what the fetched sites say; the "Relevance"
   sections are analysis and are labelled as such. If the wiki's adversarial reviewer
   (`WIKI_REVIEW_ENABLED=true`) is run, those sections are the ones to scrutinise.

---

## 8. Evidence index — which source supports which claim

| Claim | Source |
|---|---|
| ASRI = "team of researchers at Stanford, Northeastern, and UC Berkeley"; 12 people; contact Derek Chong `derekch@stanford.edu` | `agent-sciences.org/` (`#people` anchor) |
| AMS definition, 35%→78% prover result, author/footnote split (†Northeastern, ‡Stanford) | `agent-sciences.org/blog/ams/` |
| Workshop title, date (11 Dec 2026, Sydney), topics, 10 speakers/panelists, 9 organizers | `meta-agents-workshop.github.io` |
| Shepherd description, MIT licence, 2.7k stars, `shepherd-agents.ai`, Python 3.11+/macOS+Linux | `github.com/shepherd-agents/shepherd` |
| Shepherd paper authorship + arXiv id | `ananjan-nandi-9.github.io` (BibTeX) and `arxiv.org/html/2605.10913` |
| Derek Chong at Stanford NLP; ASRI "cofounded by Chong and Shi" | IEEE Spectrum Shepherd article (`spectrum.ieee.org`), surfaced via search |
| Shi position/interests/recruitment pointer; CHATS Lab roster + funding block | `wyshi.github.io`, `wyshi.github.io/group.html` |
| Manning title, HAI senior fellowship, Stanford NLP founder, explicit PhD statement | `ai.stanford.edu/~manning/` |
| Potts title, chair, appointments, career timeline | `web.stanford.edu/~cgpotts/`, `profiles.stanford.edu/christopher-potts` |
| Potts advises Soylu | `dilarasoylu.github.io` |
| Karunakaran title/department/affiliations/research | `profiles.stanford.edu/arvind-karunakaran` |
| Asai position, affiliations, three research directions, "hiring PhD students… Fall 2027", career | `akariasai.github.io` |
| CMU SCS cycle, deadlines, fees, GRE note | `admissions.scs.cmu.edu/portal/apply_gr` |
| Lattimer advised by Shi; AMS BibTeX | `lattimer7.github.io` |
| Xu Li advised by Shi; ICML 2026 agent-safety paper | `xuli0929.github.io` |
| Nandi bio (Master's, stealth founder, Shepherd abstract) | `ananjan-nandi-9.github.io` |
| Sun status (2023 undergrad snapshot) | `jiudingsun01.github.io` |
| Yiu PhD Berkeley; CHATS postdoc/CBAI | `ey242.github.io/about.html`, `wyshi.github.io/group.html` |
| Gandhi CMU PhD, advisors, Amazon fellowship | `apga.github.io` |
| Finn title/fellowship/research | `profiles.stanford.edu/chelsea-finn` |
| Bo Li title, SL², recruiting form | `aisecure.github.io` |
| Bommasani Senior Research Scholar (not faculty) | `cs.stanford.edu/~rishibommasani/` |
| Mazloomi position, department, degrees, research, PhD-in-Management nav | `rennes-sb.com/faculty-directory/mazloomi-hamid/` |
| Mazloomi X bio (timeline unreadable) | `x.com/Hamid_Mazloomi` meta/og tags |
| Jenny Zhang PhD thesis defence 25 Nov 2026 (UBC) | `cs.ubc.ca/event/2026/11/phd-thesis-defence-jenny-zhang` (search result) |
| Applicant criteria (fees, GRE, funding, age, health, supervision, alignment) | `../supervisor-prep/prompts/viability-classification-guidelines.md:8–24`, `prompts/research-without-reference/super-prompt-research.md:18,21` |
| Researcher page schema + frontmatter keys | `../supervisor-prep/prompts/wiki-schema.md:98–140`, `data/wiki/researchers/mahmoud_assran.md`, `randall_balestriero.md` |
| Load path / ingestion API | `../supervisor-prep/adverge/opportunity_explorer.py:20,72–84,144–192`, `scripts/wiki_manager.py:81,93,118,165` |
| Deb staleness on `data/wiki` change | `../supervisor-prep/guidelines/ARCHITECTURE.md:782–786` |
| Job-search scenarios/keys | `../job-search/config/default.yaml:12–153,557–691`; `src/query_optimizer.py:23–24,477–490`; `src/discovery/queries.py:84,238`; `src/recruiter.py:1947,2013` |
| Job-search source map | `../job-search/config/opportunity_sources.json`; `config/curated_sources.yaml` |

---

*Prepared 2026-12-04 by the `people-extract` research subagent. No existing file in
`supervisor-prep`, `job-search`, or this repository was modified. Every fetch, failure and inference is
recorded above; unknowns are labelled UNKNOWN rather than filled in.*
