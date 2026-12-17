# Commercial landscape: interview practice and AI interviewing

Researched 2026-12-17 from public web pages. Prices and features change often. Every figure below names its source, and third-party price pages disagree with each other.

## Summary: what matters for us

1. **The market splits in two.** Candidate-paid practice tools (interviewing.io, Aced, Final Round AI, Hello Interview) sell feedback for $25 to $99 a month, or $179 and up for one human mock. Employer-paid screening tools (BrightHire, HeyMilo, HackerRank Chakra, Eightfold, micro1 at first) sell AI interviewers and scorecards on quotes only. We start on the practice side and want to move to the hiring side later. No product in this set does both openly.
2. **No vendor publishes its AI scoring rubric or prompts.** Aced says feedback is "evaluated against hiring rubrics" and does not show them. HeyMilo, Chakra and Final Round AI are the same. This is the clearest gap we can fill. An open rubric, open scoring prompts, and a scorer anyone can rerun on a saved transcript.
3. **Evidence-linked scores and replay are already standard.** BrightHire ("structured scoring and cited evidence for every candidate"), HackerRank Chakra ("a clear 'why' for every score, backed by direct proof from the transcripts", plus full-session replay), and interviewing.io's public replay library all ship them. We need them, but they will not set us apart.
4. **Published validation is thin everywhere.** The best public items are one micro1-co-authored field experiment, one LL144 bias audit (Eightfold, race results on synthetic data), and interviewing.io blog posts showing that human interview scores are noisy. Nobody publishes how well their AI scores agree with human raters, or how stable a score is when you score the same transcript twice. Open, rerunnable numbers of that kind would be new. A bare "we publish validation" claim would not.
5. **Humans are a noisy baseline.** interviewing.io found only about 25% of repeat candidates score consistently, and candidates with a mean around 3 of 4 fail about 22% of the time (inferred from their 2016 data, 299 interviews). Our evaluator should be measured against human-to-human agreement, not against a perfect score.
6. **Interview format is shifting toward AI-assisted coding.** Meta piloted AI-enabled coding rounds from 2025, and HackerRank Chakra lets candidates use an AI assistant during the interview. Practice tools are still mostly algorithm drills. Practising the AI-assisted format is a plausible early niche (inferred).
7. **Cheating copilots are a live threat to the later hiring use.** Final Round AI's main paid product is a live copilot that stays hidden from screen shares. Any score we produce for real hiring has to assume the candidate may have such a tool.

## Product by product

Each entry separates what the vendor claims from what someone else checked.

### interviewing.io

- **What it does.** Anonymous mock interviews with senior engineers from large tech companies, a free AI interviewer on 200+ problems from *Beyond Cracking the Coding Interview*, free peer mocks, and dedicated multi-session coaching. Audio plus a shared coding editor, no video, anonymous unless both sides unmask. ([home](https://interviewing.io/))
- **Who pays.** Candidates. There is an employer side ([employer FAQ](https://interviewing.io/employers/faq)) that I did not research in depth.
- **Price.** Human mocks from $179 a session, 10% off for four or more, per a third-party read of their FAQ and checkout in October 2026 ([Noon.ai](https://www.noon.ai/blog/articles/441-interviewing-io-pricing-2026)). Older reviews quote $225 standard and $339 company-specific ([DEV](https://dev.to/alex_hunter_44f4c9ed6671e/is-interviewingio-worth-it-in-2025-an-honest-review-3ne5)). AI interviewer and peer practice are free.
- **Interview types.** Algorithms, coding, system design, ML, front-end, behavioral, engineering management, staff-plus.
- **How it scores.** The human interviewer gives a yes/no hire decision and rates several dimensions on a 1 to 4 scale, including technical ability, problem solving and communication. A technical score of 3 or more is roughly the hire line. The candidate rates their own performance and the interviewer. ([self-assessment post](https://interviewing.io/blog/people-cant-gauge-their-own-interview-performance-and-that-makes-them-harder-to-hire), [arbitrary post](https://interviewing.io/blog/technical-interview-performance-is-kind-of-arbitrary-heres-the-data))
- **Evidence behind scores.** Written feedback from the interviewer. A public library of recorded mock interviews, shared with both sides' permission, filterable by company, topic, level and language ([replays](https://interviewing.io/mocks)). The AI interviewer gives "detailed, actionable feedback"; no sample report is public.
- **Validation.** The strongest public data in this set, all self-published.
  - Interviewers get an accuracy score that compares their hire calls with candidates' later real-interview results, on a -4 to 4 scale. Interviewers outside -1 to 1 are warned or paused. Top 20% of interviewers do 80% of mocks. ([interviewer rating post](https://interviewing.io/blog/our-business-depends-on-having-the-best-interviewers-so-we-built-an-interviewer-rating-system-and-you-can-too))
  - Only about 25% of repeat candidates perform consistently; "Many people who scored at least one 4 also scored at least one 2." ([arbitrary post](https://interviewing.io/blog/technical-interview-performance-is-kind-of-arbitrary-heres-the-data))
  - Candidate self-assessment predicts the interviewer's score weakly (R² about 0.24). ([self-assessment post](https://interviewing.io/blog/people-cant-gauge-their-own-interview-performance-and-that-makes-them-harder-to-hire))
- **Bias audit.** None found.
- **Complaints.** Price of human sessions. Third-party reviewers call the AI interviewer limited next to the human sessions ([Final Round AI blog review](https://www.finalroundai.com/blog/interviewing-io-review-pros-cons), a competitor). Refund terms differ between the FAQ and the terms of use ([directory](https://www.techinterview.org/bootcamp_directory/p/interviewing-io/)).

### Aced (formerly Exponent, which owns Pramp)

- **Rename verified.** Exponent's own post "Exponent is becoming Aced" now 301-redirects from tryexponent.com to aced.io. The brand family includes InterviewCake, Pramp, Resumes.fyi and APM List. Date is likely August 2026, from a dated screenshot on the post; not confirmed. ([announcement](https://www.aced.io/blog/exponent-is-becoming-aced)) Pramp joined Exponent in November 2021 ([PR Newswire](https://prnewswire.com/news-releases/technical-interview-practice-pramp-joins-forces-with-exponent-301428106.html)).
- **What it does.** Courses, an AI study assistant called Ace, an AI mock interviewer, free peer mocks (the Pramp lineage), paid 1:1 coaching, a job board.
- **Who pays.** Candidates, plus university licences (Rochester and Penn career centres list it).
- **Price.** Free Basic; Pro $79 a month or $149 a year; Expert $99 a month or $249 a year, which adds AI mocks and AI feedback; coaching about $249 a session. All per a third-party snapshot from October 2026 ([PracHub](https://prachub.com/resources/exponent-pricing)). The official pricing page returned 404 to my fetch. Pramp gives five free peer credits a month per reviewers.
- **Interview types.** AI mocks cover PM, behavioral, system design, data structures and algorithms, SQL, investment banking. DSA and SQL sessions have a runnable code editor. Sessions are 10 to 20 minutes of audio with live transcription. ([AI mock page](https://www.aced.io/practice/ai-mock-interviews))
- **How it scores.** "The transcript is evaluated against hiring rubrics" after the session, giving scores on skills such as communication, problem solving and structured thinking, plus tips. Feedback is labelled beta. The rubric for the AI is not published. Aced publishes human-facing rubrics in its courses (for example a Google coding rubric, four categories scored 1 to 4) ([Google rubric](https://www.tryexponent.com/blog/google-coding-interview-rubric)). Peer mocks use a platform feedback form that I could not find publicly.
- **Evidence behind scores.** Transcript and rubric are available on the dashboard. The page does not say feedback links to transcript moments.
- **Note on architecture.** Scoring happens after the session over the transcript, so conducting and evaluating are already separate steps here.
- **Validation and bias audit.** None found.
- **Complaints.** Trustpilot has only 9 reviews (4.2/5), one 1-star about a surprise $200 auto-renewal ([Trustpilot](https://www.trustpilot.com/review/aced.io)). Peer-mock quality depends on who shows up ([DEV review of Pramp](https://dev.to/alex_hunter_44f4c9ed6671e/is-pramp-worth-it-in-2026-my-review-after-23-sessions-19dj)).

### Final Round AI

- **What it does.** Its main paid product is a live "Interview CoPilot" that listens during real interviews and suggests answers, plus "Screen Help" that "reads the problem on your screen and writes a full solution" for coding rounds. Also AI mock interviews and auto-written debriefs. ([home](https://www.finalroundai.com/))
- **Who pays.** Candidates. No employer product found.
- **Price.** Official page: Free tier, Pro "$25+/mo", "Save up to 40%", "There is no free trial" ([pricing](https://www.finalroundai.com/pricing)). Third-party pages report monthly prices from $90 to $150 and $25 a month only on annual billing ([LoopCV](https://blog.loopcv.pro/final-round-ai-review/), [Interview Coder blog](https://www.interviewcoder.co/blog/final-round-ai-review), both competitors).
- **Interview types.** Coding, system design, behavioral, product case, salary negotiation; claims support inside Zoom, Meet, Teams, HireVue, HackerRank, CoderPad, CodeSignal, LeetCode.
- **How it scores.** No method published. Debriefs cover "what worked, what to fix and how ready you sound."
- **Evidence behind scores.** Not described.
- **Validation and bias audit.** None.
- **Integrity.** "CoPilot's windows stay hidden from screen sharing and screen recording", Stealth Mode on by default. Employers widely treat undisclosed live AI help as cheating, and detection is imperfect ([IEEE Spectrum](https://spectrum.ieee.org/technical-interview-ai-arms-race), [Fortune](https://fortune.com/2024/10/23/elon-musks-xai-cofounder-calls-out-cheating-interviewee-and-now-employers-are-outing-the-ai-tools-being-abused-by-savvy-job-seekers/)).
- **Complaints.** Billing and refunds dominate. Trustpilot around 3.5 to 3.9 over about 250 reviews, about 17% one-star; reports of refunds refused for "substantial usage"; some users say Stealth Mode showed up in screen captures ([Trustpilot](https://www.trustpilot.com/review/finalroundai.com?page=2), [G2](https://www.g2.com/products/final-round-ai/reviews)). CNET called the free-versus-paid framing misleading (via [Yahoo Tech](https://tech.yahoo.com/ai/articles/ai-help-ace-job-interview-130002859.html)).

### micro1 (Zara)

- **What it did.** Zara was an AI interviewer for tech hiring: candidates list skills and seniority, Zara asks voice questions and runs live coding, and writes a per-skill assessment report. It "cannot say this candidate passed or failed." ([VentureBeat, May 2024](https://venturebeat.com/ai/how-micro1s-ai-interviewer-could-make-tech-hiring-more-efficient-and-fair))
- **Current status.** micro1 pivoted in early 2025 to AI training data for AI labs ([TechCrunch](https://techcrunch.com/2025/09/12/micro1-a-competitor-to-scale-ai-raises-funds-at-500m-valuation/)). Its site no longer describes Zara; the Zara and ethics pages I fetched were empty or 404. Zara now mainly vets experts for micro1's own data work (secondary sources). Treat it as a past model, not a live competitor.
- **Who paid / price.** Employers; no public price found.
- **Validation (vendor-authored).** A field experiment co-authored by micro1's founder: recruiters who saw the AI interview report shortlisted candidates who passed a blind final human interview 17.5 to 20 points more often than resume-only shortlists. 75% of invited candidates did not finish the AI interview. No demographic fairness analysis in the abstract. ([arXiv 2507.08029](https://arxiv.org/abs/2507.08029))
- **Bias audit.** None found. The founder said "some bias is inevitable" and aimed for less than humans.

### HeyMilo

- **What it does.** Employer-side AI screener over forms, SMS, voice and video, 20+ languages, plus "scenario-based" skill assessments. No coding interview mentioned. ([home](https://www.heymilo.ai/))
- **Who pays / price.** Employers; demo only, no public price ([G2](https://g2.com/products/heymilo-ai/pricing)).
- **How it scores.** Configurable fit scores against employer criteria. "Every score comes with detailed reasoning explaining why it was given," with per-question rationale and competency breakdowns. Does not say rationales quote the transcript. Cheating detection gives a "trust score."
- **Validation and bias audit.** Claims "3rd party bias audit checks" with no auditor named and no results published. SOC 2 and GDPR badges. Candidate satisfaction 4.6/5 with no method.
- **Complaints.** Few reviews (G2 about 4.8 over about 10); integrations and learning curve ([G2](https://www.g2.com/products/heymilo-ai/reviews)).

### BrightHire (now Zoom)

- **What it does.** Interview intelligence: records and transcribes human interviews, writes notes "linked to the moments they came from," structured interview plans, interviewer coaching. Adds an AI screening interviewer (Screen) and AI application review (Inbound). Zoom announced the acquisition on 2025-11-13; it closed in December 2025 ([Zoom](https://www.zoom.com/en/blog/zoom-acquires-brighthire/)).
- **Who pays / price.** Employers. Quote-based; Vendr reports a median buyer pays about $18,350 a year ([Vendr](https://vendr.com/marketplace/brighthire)).
- **How it scores.** Screen gives "structured scoring and cited evidence for every candidate." "Scores are explainable, auditable, and reviewed by your team." A person decides who moves forward. ([home](https://brighthire.com/))
- **Validation and bias audit.** Its blog says it runs independent third-party bias audits; I found no published report ([how to choose an AI interviewer](https://brighthire.com/blog/how-to-choose-an-ai-interviewer/)). Performance numbers cite "a study across 25,000+ candidates" with no design given.
- **Complaints.** Expensive if you only need recording and notes ([rfp.wiki](https://www.rfp.wiki/vendors/brighthire)).

### Stronger or more relevant ones found

- **HackerRank Chakra.** General availability 2026-10-05 after a beta HackerRank says ran 500,000+ interviews. A single repo-based task with an AI assistant the candidate may use; the AI interviewer asks follow-ups about choices. Reports give per-competency scores with "a clear 'why' for every score, backed by direct proof from the transcripts and work," transcript references and full-session replay. Scores problem solving, judgment, communication, "AI fluency." Humans decide. Claims fairness testing and 70 to 80% fewer suspicious-activity flags; neither independently checked. No public price. ([TechCrunch](https://techcrunch.com/2026/10/05/hackerranks-ai-interviewer-offers-a-glimpse-into-what-job-interviews-could-become/), [RuntimeWire](https://runtimewire.com/article/hackerrank-chakra-ai-interviewer-launch)) This is the closest commercial match to where a hiring version of our product would land.
- **Eightfold AI Interviewer.** Publishes the most detailed LL144 bias audit found (auditor BABL AI, June 2026). Gender impact ratio 0.990 on 1,645 real applicants, with about 43% of applicants excluded for unknown gender. Race results use synthetic LLM role-played candidates because real data was insufficient. The audit says it does not certify the model is bias-free. ([audit](https://eightfold.ai/trust/ai-interviewer-bias-audit-results/)) Shows what a published audit looks like and how weak it can still be.
- **Karat.** Human interviewers employed by Karat run first-round technical interviews for employers. Publishes its rubric approach, including separate "Code Correctness" and "Implementation Quality" sections for AI-era interviews ([rubric paper](https://karat.com/resource/human-ai-technical-interview-rubrics/)). Validity claims are its own. No public price.
- **Hello Interview.** Candidate-paid; "Guided Practice" gives step-by-step AI feedback on coding and system design, including reading a whiteboard diagram. Human mocks ended 2026-05-31, so it is AI-only now. About $47 a month, $89 to $95 a year, $299 to $319 lifetime (sources disagree). ([pricing](https://www.hellointerview.com/pricing), [review](https://prachub.com/resources/hellointerview-review-2026)) Strong evidence that AI-only practice is commercially viable.
- **CodeSignal.** Markets "validated evaluations" and reduced bias ([datasheet](https://codesignal.com/resource/reducing-bias-datasheet/)); argues it is likely not an AEDT under NYC LL144 ([blog](https://codesignal.com/blog/nyc-law-automated-employment-decision-tools/)). No technical report found.

## Independent evidence (not from the vendor)

- **AI versus human raters in real hiring.** A natural field experiment (Avery, Ip, Leibbrandt, Vecci; Monash working paper 2026) had recruiters and a commercial AI tool score the same interviews. The AI scored women and underrepresented minorities higher than humans did; human and AI scores were highly correlated. Asynchronous interviews cut application continuation by over 50%, most for women. ([EconPapers](https://econpapers.repec.org/RePEc:mos:moswps:paper_1775627424263_198)) Lesson for us: a one-way AI interview loses candidates.
- **LLM scoring of interview transcripts.** In medical interview (OSCE) scoring, LLMs were consistent at temperature zero, but exact-score accuracy was 0.27 to 0.44 and off-by-one accuracy 0.67 to 0.87 ([arXiv 2501.13957](https://arxiv.org/abs/2501.13957v2)). Other studies find LLM-human agreement close to human-human agreement on coarse judgments ([arXiv 2610.12023](https://arxiv.org/pdf/2610.12023), [arXiv 2508.14764](https://arxiv.org/abs/2508.14764v2)). I read abstracts and snippets only. Inferred lesson: coarse bands with quoted evidence are more defensible than fine numeric scores.
- **LL144 audits are weak.** The New York State Comptroller found enforcement "ineffective" (December 2025, via [DLA Piper](https://www.dlapiper.com/en/insights/publications/2026/01/critical-audit-of-nyc-ai-hiring-law-signals-increased-risk-for-employers)). An academic study found very few employers post audits ([arXiv 2406.01399](https://arxiv.org/html/2406.01399v1)). The law does not require validity testing.
- **AI-assisted interviews are real.** Meta confirmed AI-enabled coding interviews in July 2025 ([404 Media](https://www.404media.co/meta-is-going-to-let-job-candidates-use-ai-during-coding-tests/), [TechRadar](https://www.techradar.com/pro/meta-is-going-to-let-candidates-use-ai-in-job-interviews)); rollout scope since then comes from prep blogs only.

## Comparison table

| Product | Payer | Public price | Coding | Scores cite evidence | Replay | Scoring separate from interviewing | Published validation | Published bias audit |
|---|---|---|---|---|---|---|---|---|
| interviewing.io | Candidate | Yes, from $179/human mock; AI free | Yes | Human written feedback | Yes, public library | No, the interviewer scores | Blog data, self-published | No |
| Aced | Candidate | Third-party only, $79–$99/mo | Yes (AI DSA, SQL) | Not stated | Transcript | Yes, post-session over transcript | No | No |
| Final Round AI | Candidate | $25+/mo | Yes | No | No | Not stated | No | No |
| micro1 Zara (pivoted) | Employer | No | Yes | Per-skill report | Not stated | Report for recruiter | Founder-co-authored paper | No |
| HeyMilo | Employer | No | No | Rationale per question | Transcript to ATS | Yes, human reviews | No | Claimed, unpublished |
| BrightHire | Employer | No, ~$18k/yr median | No | Yes, "cited evidence", notes linked to moments | Recordings | Yes, team reviews | No | Claimed, unpublished |
| HackerRank Chakra | Employer | No | Yes, repo task with AI | Yes, transcript proof | Yes | Yes, humans decide | No | No |
| Eightfold | Employer | No | Not checked | Not checked | Not checked | Not checked | No | Yes (LL144, BABL AI) |

## Gaps a small open source project could fill

Ordered by how much each would set us apart. Labels say how sure I am.

1. **Open, rerunnable scoring.** Publish the rubric, the evaluator prompts and model settings, and let anyone rescore a saved transcript and get the same bands. No vendor here does this. (Measured from public pages.)
2. **Open agreement numbers on an open transcript set.** Report AI-to-human and human-to-human agreement, and score stability across reruns, on transcripts anyone can download. interviewing.io shows humans are noisy; nobody shows how their AI compares. (Inferred gap.)
3. **Candidate-owned data and self-hosting.** Every product here keeps transcripts on vendor servers. A practice tool that runs locally or self-hosted, with the user's own model key, serves privacy-minded candidates and later lets an employer keep hiring data in-house. (Inferred.)
4. **Practice for the AI-assisted interview format.** Meta and HackerRank now test how people work with an AI assistant. Candidate-side practice tools found here are still mostly algorithm drills and system design. (Inferred; Aced and Hello Interview could add it quickly.)
5. **No cheating features.** A practice tool that refuses live-copilot use is a clear stance next to Final Round AI. It costs nothing to adopt but it is a values position, not a product moat. (Judgment.)
6. **Calibration made public.** interviewing.io's interviewer accuracy score (hire calls compared with later real outcomes) is a good model. Applied openly to an AI evaluator it would be new, but it needs outcome data a small project will not have for a long time. (Inferred; likely out of first-version scope.)

## Which claims are not differentiators

- **Evidence-linked scores. Not a differentiator.** BrightHire, HackerRank Chakra and HeyMilo already ship scores with cited transcript evidence or per-question rationale. It is table stakes for the hiring side and should be in our v1, but it is not why anyone would choose us.
- **Replay. Not a differentiator.** interviewing.io has a public replay library; Chakra has full-session replay; BrightHire records every interview.
- **Separate interviewer and evaluator. Not a differentiator.** Aced scores the transcript after the session; Chakra, BrightHire, HeyMilo and micro1 all separate the AI that talks from the scoring and the human decision. It is a sound design choice, invisible to users, and common.
- **Published validation. Only a weak differentiator, and only in one form.** Vendors already publish something: a founder-co-authored field experiment (micro1), an LL144 audit (Eightfold), noise data (interviewing.io). Saying "we publish validation" is not new. What is new is validation anyone can rerun: open transcripts, open rubric, open evaluator, reported agreement and stability numbers. With friends-and-family testers our sample will be small, so the honest claim for v1 is a reproducible method, not proof of validity.

What actually differentiates us is openness end to end: open rubric, open evaluator, rerunnable scores, self-hostable data. The four claims above are features we should have, not reasons to pick us.

## Not covered

- Employer sides of interviewing.io and Aced, CoderPad, Metaview, HireVue and Mercor were not researched in depth.
- Official price pages for Aced and Hello Interview did not load for me; their prices come from third-party snapshots.
- EU AI Act obligations for hiring tools (employment is a high-risk category) matter for the later hiring use and were not researched here.
