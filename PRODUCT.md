# Product

## Register

product

## Users

Investigators and intelligence analysts (financial-crime, fraud, forensic) working
**offline** on sensitive case evidence. Their context: long, focused sessions — often in a
dim operations room — moving between dense source documents and a sprawling entity graph,
under time pressure and scrutiny. The job to be done: import multimodal evidence, surface and
**verify** the relationships between people, organizations, places, accounts, and events, and
assemble a defensible, reportable picture of a case. They are domain experts, not data
scientists; the tool must explain itself, never ask them to trust a black box.

## Product Purpose

MECS (Multimodal Evidence Correlation System) is an offline-first desktop investigation
platform. It imports evidence (text, PDF, DOCX, CSV, JSON, images, scanned documents),
extracts entities, discovers relationships through an **explainable multi-algorithm engine**,
visualizes a knowledge graph, builds timelines, supports advanced search, and produces
investigation reports. Success = the investigator can trace every surfaced relationship back
to its evidence, accept or reject it, and export a reproducible report — entirely offline.

## Brand Personality

Three words: **precise, trustworthy, calm.** Voice is factual and unembellished — it states
what the evidence says and what the system inferred, with confidence but never bravado. No
marketing tone, no exclamation, no persuasion. The interface should feel like a well-made
instrument: quiet until you need it, exact when you do.

## Anti-references

- Generic SaaS dashboards: gradient hero-metric tiles, identical icon+heading+text card grids.
- Consumer-flashy analytics products that prioritize spectacle over legibility.
- The **navy-and-gold fintech** cliché and the **terminal green-on-black hacker** aesthetic —
  both are the obvious reflex for "serious forensic tool" and both are tells.
- Black-box AI that asserts an answer with a single confidence number and no evidence.

## Design Principles

1. **Evidence over assertion.** Every inference shows its reasoning and its source span. The
   system proposes; it never just declares.
2. **The investigator is in control.** Accept, reject, and edit are first-class. Human
   decisions override the engine and are audit-logged.
3. **Legible under fatigue.** Optimized for hours of low-light reading: high contrast, calm
   surfaces, no visual noise competing with the data.
4. **Reproducible and auditable.** Same inputs produce the same outputs; actions are logged;
   reports are regenerable.
5. **The data is the color; the chrome is quiet.** Color carries meaning (entity type,
   confidence), not decoration.

## Accessibility & Inclusion

Target **WCAG 2.1 AA** contrast for all text. Entity categories are never distinguished by hue
alone — each also carries a label and/or icon, so the graph is usable with color-vision
deficiency. All motion honors `prefers-reduced-motion`. Core workflows are keyboard navigable.
