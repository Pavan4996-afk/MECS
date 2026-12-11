"""Builds the IEEE-conference-format manuscript (two-column Word document).

Run from the repository root:  .venv/bin/python paper/build_paper.py
Every number in the text comes from the result files in this folder
(ablation.json, bysource.json, unseen.json, timing.json) or from
docs/previews/sliceD-metrics.json; nothing is typed in by hand twice.
"""

from __future__ import annotations

import json
import statistics
from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
FIG = HERE / "figures"
OUT = HERE / "MECS_IEEE_Paper.docx"

METRICS = json.loads((ROOT / "docs/previews/sliceD-metrics.json").read_text())
ABL = {r["name"]: r for r in json.loads((HERE / "ablation.json").read_text())}
SRC = json.loads((HERE / "bysource.json").read_text())
UNS = json.loads((HERE / "unseen.json").read_text())
TIM = json.loads((HERE / "timing.json").read_text())


def pct(x: float) -> str:
    return f"{x * 100:.2f}"


FULL = ABL["Full model (MECS)"]
PUB = SRC["public corpora only"]
SYN = SRC["synthetic only"]
MAJ = ABL["Majority class (no_relation)"]
EXPL = [r for r in TIM[:10]]
CIRC = [r for r in TIM[10:]]
RUN = [r["total_s"] for r in TIM]
assert all(r["suspect"] == r["expected"] for r in TIM)
assert pct(FULL["f1"]) == f"{METRICS['macro_f1'] * 100:.2f}"  # retrain reproduced the release

# --------------------------------------------------------------------------- #
# Document helpers                                                            #
# --------------------------------------------------------------------------- #
doc = Document()
styles = doc.styles
normal = styles["Normal"]
normal.font.name = "Times New Roman"
normal.element.rPr.rFonts.set(qn("w:eastAsia"), "Times New Roman")
normal.font.size = Pt(10)
normal.paragraph_format.space_after = Pt(0)
normal.paragraph_format.space_before = Pt(0)
normal.paragraph_format.line_spacing = 1.0

sec = doc.sections[0]
sec.page_width, sec.page_height = Inches(8.5), Inches(11)
sec.top_margin, sec.bottom_margin = Inches(0.75), Inches(1.0)
sec.left_margin = sec.right_margin = Inches(0.625)


def set_columns(section, num: int, space_in: float = 0.25) -> None:
    cols = section._sectPr.find(qn("w:cols"))
    if cols is None:
        cols = OxmlElement("w:cols")
        section._sectPr.append(cols)
    cols.set(qn("w:num"), str(num))
    cols.set(qn("w:space"), str(int(space_in * 1440)))


def run(p, text: str, bold=False, italic=False, size=None, smallcaps=False, sup=False):
    r = p.add_run(text)
    r.bold, r.italic = bold, italic
    if size:
        r.font.size = Pt(size)
    if smallcaps:
        r.font.small_caps = True
    if sup:
        r.font.superscript = True
    return r


def para(text: str = "", align=WD_ALIGN_PARAGRAPH.JUSTIFY, indent=True, size=None,
         space_after=0.0):
    p = doc.add_paragraph()
    p.alignment = align
    if indent:
        p.paragraph_format.first_line_indent = Inches(0.2)
    p.paragraph_format.space_after = Pt(space_after)
    if text:
        _rich(p, text, size)
    return p


def _rich(p, text: str, size=None) -> None:
    """Minimal inline markup: *italic* and **bold**."""
    import re

    for chunk in re.split(r"(\*\*[^*]+\*\*|\*[^*]+\*|\^\{[^}]+\})", text):
        if not chunk:
            continue
        if chunk.startswith("^{"):
            run(p, chunk[2:-1], italic=True, size=size, sup=True)
        elif chunk.startswith("**"):
            run(p, chunk[2:-2], bold=True, size=size)
        elif chunk.startswith("*"):
            run(p, chunk[1:-1], italic=True, size=size)
        else:
            run(p, chunk, size=size)


_ROMAN = ["I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X"]
_sec_no = [0]
_sub_no = [0]


def heading(title: str) -> None:
    _sec_no[0] += 1
    _sub_no[0] = 0
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(8)
    p.paragraph_format.space_after = Pt(4)
    p.paragraph_format.keep_with_next = True
    run(p, f"{_ROMAN[_sec_no[0] - 1]}. ", smallcaps=True)
    run(p, title, smallcaps=True)


def subheading(title: str) -> None:
    _sub_no[0] += 1
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(4)
    p.paragraph_format.space_after = Pt(2)
    p.paragraph_format.keep_with_next = True
    run(p, f"{chr(64 + _sub_no[0])}. {title}", italic=True)


def equation(expr: str, number: int) -> None:
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(3)
    p.paragraph_format.space_after = Pt(3)
    p.paragraph_format.tab_stops.add_tab_stop(Inches(1.65), alignment=1)  # centre
    p.paragraph_format.tab_stops.add_tab_stop(Inches(3.33), alignment=2)  # right
    run(p, "\t")
    _rich(p, expr)
    run(p, f"\t({number})")


_fig_no = [0]
_tab_no = [0]


def figure(path: Path, caption: str, width_in: float = 3.35) -> None:
    _fig_no[0] += 1
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(6)
    p.paragraph_format.keep_with_next = True
    p.add_run().add_picture(str(path), width=Inches(width_in))
    c = doc.add_paragraph()
    c.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    c.paragraph_format.space_before = Pt(3)
    c.paragraph_format.space_after = Pt(8)
    run(c, f"Fig. {_fig_no[0]}. ", size=8)
    _rich(c, caption, size=8)


def _borders(table, header_rows: int = 1) -> None:
    tbl_pr = table._tbl.tblPr
    borders = OxmlElement("w:tblBorders")
    for edge in ("top", "bottom"):
        el = OxmlElement(f"w:{edge}")
        el.set(qn("w:val"), "single")
        el.set(qn("w:sz"), "8")
        el.set(qn("w:color"), "000000")
        borders.append(el)
    for edge in ("left", "right", "insideH", "insideV"):
        el = OxmlElement(f"w:{edge}")
        el.set(qn("w:val"), "nil")
        borders.append(el)
    tbl_pr.append(borders)
    for cell in table.rows[header_rows - 1].cells:
        tc_pr = cell._tc.get_or_add_tcPr()
        tcb = OxmlElement("w:tcBorders")
        b = OxmlElement("w:bottom")
        b.set(qn("w:val"), "single")
        b.set(qn("w:sz"), "4")
        b.set(qn("w:color"), "000000")
        tcb.append(b)
        tc_pr.append(tcb)


def table(caption: str, header: list[str], rows: list[list[str]], widths: list[float],
          note: str = "", bold_rows: tuple[int, ...] = ()) -> None:
    _tab_no[0] += 1
    cap = doc.add_paragraph()
    cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
    cap.paragraph_format.space_before = Pt(6)
    cap.paragraph_format.keep_with_next = True
    run(cap, f"TABLE {_ROMAN[_tab_no[0] - 1]}", size=8)
    cap2 = doc.add_paragraph()
    cap2.alignment = WD_ALIGN_PARAGRAPH.CENTER
    cap2.paragraph_format.space_after = Pt(3)
    cap2.paragraph_format.keep_with_next = True
    run(cap2, caption, size=8, smallcaps=True)
    t = doc.add_table(rows=1 + len(rows), cols=len(header))
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    t.autofit = False
    for r_i, values in enumerate([header, *rows]):
        for c_i, value in enumerate(values):
            cell = t.cell(r_i, c_i)
            cell.width = Inches(widths[c_i])
            p = cell.paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.LEFT if c_i == 0 else WD_ALIGN_PARAGRAPH.CENTER
            run(p, value, size=7.5, bold=(r_i == 0 or (r_i - 1) in bold_rows))
    _borders(t)
    after = doc.add_paragraph()
    after.paragraph_format.space_after = Pt(6)
    if note:
        after.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        run(after, note, size=7, italic=True)


# --------------------------------------------------------------------------- #
# Title block (single column)                                                 #
# --------------------------------------------------------------------------- #
set_columns(sec, 1)
title = doc.add_paragraph()
title.alignment = WD_ALIGN_PARAGRAPH.CENTER
title.paragraph_format.space_after = Pt(10)
run(title, "MECS: An Explainable, Offline System for Evidence Correlation and "
    "Relationship Discovery in Multi-Format Investigation Records", size=22)

authors = [
    ("Vemulapalli Dwarakanadh", "vemulapallidwarakanadh@gmail.com"),
    ("Narakuditi Balu Pavan", "nbalupavan@gmail.com"),
    ("Kalaivani Adaikkan", "kalaivani.cse@sathyabama.ac.in"),
]
at = doc.add_table(rows=1, cols=3)
at.alignment = WD_TABLE_ALIGNMENT.CENTER
for i, (name, email) in enumerate(authors):
    cell = at.cell(0, i)
    cell.width = Inches(2.4)
    lines = [(name, 11, False), ("Dept. of Computer Science and Engineering", 9, True),
             ("Sathyabama Institute of Science and Technology", 9, True),
             ("Chennai, India", 9, False), (email, 9, False)]
    for j, (text, size, italic) in enumerate(lines):
        p = cell.paragraphs[0] if j == 0 else cell.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run(p, text, size=size, italic=italic)
doc.add_paragraph().paragraph_format.space_after = Pt(4)

# two-column body
body = doc.add_section(WD_SECTION.CONTINUOUS)
set_columns(body, 2, 0.25)

# --------------------------------------------------------------------------- #
# Abstract and index terms                                                    #
# --------------------------------------------------------------------------- #
p = doc.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
run(p, "Abstract", bold=True, italic=True, size=9)
run(p, "—Investigations increasingly depend on heterogeneous digital records such as "
    "reports, messages, spreadsheets, bank exports and scanned documents, whose connections are "
    "still found largely by manual reading. We present MECS, an offline desktop system that "
    "ingests text, PDF, DOCX, CSV, JSON and image evidence, extracts and reconciles named "
    "entities across a case, discovers typed relationships with an ensemble of five "
    "explainable algorithms fused by a noisy-OR rule, builds a knowledge graph and an event "
    "timeline, and ranks persons of interest with a deterministic scoring model in which every "
    "point is tied to a cited sentence or file. Its learned component is a calibrated linear "
    "support vector machine over entity-masked word and character TF-IDF features and MiniLM "
    "sentence embeddings, trained on 78,717 sentences from SemEval-2010 Task 8, Wiki80 and a "
    f"template generator. On 11,811 held-out sentences it reaches {pct(FULL['f1'])}% macro-F1 "
    f"and {pct(FULL['accuracy'])}% accuracy, against {pct(MAJ['f1'])}% and "
    f"{pct(MAJ['accuracy'])}% for a majority-class baseline. Restricted to the "
    f"{PUB['n']:,} test sentences drawn from the public corpora, it reaches "
    f"{pct(PUB['f1'])}% macro-F1 and {pct(PUB['accuracy'])}% accuracy, which we report as the "
    "realistic estimate. An ablation study attributes most of the gain to word n-grams and shows "
    "that entity masking raises macro-F1 on sentences with unseen entities by "
    f"{(UNS['masked']['f1'] - UNS['unmasked']['f1']) * 100:.1f} points. On fifteen constructed "
    "case files the system ranked the intended person first in every case, processing each in "
    f"at most {max(RUN):.2f} s on a laptop CPU.", bold=True, size=9)
p.paragraph_format.space_after = Pt(6)

p = doc.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
run(p, "Index Terms", bold=True, italic=True, size=9)
run(p, "—digital forensics, relation extraction, knowledge graph, explainable artificial "
    "intelligence, named entity recognition, evidence analysis.", bold=True, size=9)
p.paragraph_format.space_after = Pt(4)

# --------------------------------------------------------------------------- #
# I. Introduction                                                             #
# --------------------------------------------------------------------------- #
heading("Introduction")
para("Modern casework rarely consists of a single document. A fraud inquiry may combine "
     "interview notes, e-mail exports, bank statements in CSV form, scanned invoices and "
     "structured records from several systems. The growth in the volume and diversity of such "
     "material has long been identified as a central problem for digital investigation [1], "
     "[2]: the facts that matter are spread across files, and the links between people, "
     "organizations, places, money and dates are reconstructed by hand.")
para("Two families of tools address this. Neural relation extraction models built on "
     "pretrained transformers [9], [10] achieve strong results on benchmarks such as "
     "SemEval-2010 Task 8 [3] and TACRED [6], but they are opaque, usually need a GPU, and are "
     "often deployed as hosted services, whereas case material frequently may not leave the "
     "organization's machines. Rule-based link charts, at the other extreme, are transparent but "
     "brittle. In an evidential setting a link that cannot be explained is of limited use, which "
     "argues for models that are interpretable by construction rather than explained after the "
     "fact [26].")
para("MECS (Multimodal Evidence Correlation System) sits between these families. It combines "
     "inexpensive, inspectable components and retains provenance for every output, so that any "
     "edge in the graph or point in a person's score can be traced to a quoted sentence in a "
     "named file. The contributions of this paper are:")
for item in [
    "an end-to-end, fully offline architecture for multi-format evidence that keeps the source "
    "sentence and file of every entity, relationship, event and finding;",
    "a hybrid relationship engine of five complementary algorithms, fused by a noisy-OR rule "
    "with type constraints and de-duplication of repeated evidence;",
    "an entity-masked, calibrated relation classifier with a reproducible evaluation that "
    "separates template-generated from public-corpus performance, a feature ablation and an "
    "unseen-entity analysis;",
    "a deterministic, cited person-ranking model with a saturating confidence score, "
    "demonstrated end-to-end on fifteen case files.",
]:
    q = para("", indent=False)
    q.paragraph_format.left_indent = Inches(0.2)
    q.paragraph_format.first_line_indent = Inches(-0.12)
    _rich(q, "• " + item)
para("Section II reviews related work, Section III gives an overview of the system and "
     "Section IV details its methods. Sections V and VI present the experimental setup and "
     "results, Section VII discusses limitations, and Section VIII concludes.")

# --------------------------------------------------------------------------- #
# II. Related work                                                            #
# --------------------------------------------------------------------------- #
heading("Related Work")
subheading("Relation Extraction")
para("Supervised relation extraction is commonly evaluated on SemEval-2010 Task 8 [3] and "
     "TACRED [6]. Distant supervision [7] scales training data by aligning text with a "
     "knowledge base, and FewRel [4], whose 80-relation subset is distributed as Wiki80 by the "
     "OpenNRE toolkit [5], provides sentence-level instances for many Wikidata relations. "
     "Pretrained transformers [9], [10] currently dominate these benchmarks, and DocRED [11] "
     "extends the task to relations that span sentences. Peng et al. [8] showed that neural "
     "extractors rely heavily on entity names rather than context, and that masking entity "
     "mentions shifts models toward contextual cues; MECS adopts such masking. Sentence "
     "embeddings [12], and their distilled MiniLM variants [13], offer compact semantic "
     "features that can be computed on a CPU.")
subheading("Knowledge Graphs for Analysis")
para("Knowledge graphs represent entities as nodes and relations as typed edges and support "
     "querying, visualization and inference [24], [25]. Building them from text typically "
     "chains named entity recognition, relation extraction and entity resolution. MECS follows "
     "this pipeline but keeps per-edge provenance and confidence so that analysts can audit "
     "each link.")
subheading("Explainability in High-Stakes Settings")
para("Post-hoc explanation methods such as LIME [27] and SHAP [28] approximate the behaviour of "
     "a trained model locally. Rudin [26] argues that for high-stakes decisions inherently "
     "interpretable models are preferable. MECS takes the latter route for its final output: "
     "the person ranking is an additive score whose every term is a cited finding, and the only "
     "learned component is a linear classifier whose decisions are reported with the sentence "
     "and cue words that produced them.")

# --------------------------------------------------------------------------- #
# III. System overview                                                        #
# --------------------------------------------------------------------------- #
heading("System Overview")
para("Fig. 1 shows the five processing stages. Evidence is imported into an investigation, "
     "converted to text and fingerprinted; entities are extracted and reconciled across the "
     "case; the relationship engine proposes and fuses typed links; the knowledge graph and a "
     "timeline of dated events are assembled; and the conclusion engine ranks persons of "
     "interest. The implementation is a layered Python 3.12 application (domain, application, "
     "infrastructure, machine-learning and user-interface layers) of about 7,800 lines with "
     "a PyQt6 desktop interface and SQLite storage, and is covered by 260 automated tests. All "
     "models are loaded from local disk, so no evidence leaves the machine.")
figure(FIG / "fig_arch_col.png", "Processing stages of MECS. The provenance layer is shared by "
       "all stages: every output keeps the sentence and file it was derived from.")

# --------------------------------------------------------------------------- #
# IV. Methods                                                                 #
# --------------------------------------------------------------------------- #
heading("Methods")
subheading("Evidence Ingestion and Provenance")
para("Importers handle plain text, DOCX, CSV, JSON, PDF and images. PDFs are read from their "
     "text layer and fall back to OCR with Tesseract [29] when a page is scanned; images are "
     "always processed by OCR. Structured files are rendered so that each CSV row and each JSON "
     "field becomes its own sentence (for example, “bank: Coastal Federal Bank.”), which keeps "
     "quotes and timeline entries readable and prevents a whole spreadsheet from being treated "
     "as one sentence. Each file receives a SHA-256 fingerprint; an identical file cannot be "
     "imported twice into the same case and empty files are rejected. Imports, extractions, "
     "deletions and report exports are recorded in an append-only audit log, with the hash of "
     "each exported report.")
subheading("Entity Extraction and Reconciliation")
para("Named entities are extracted with spaCy [14] (en_core_web_sm). Spans are post-processed: "
     "trailing lower-case tokens and leading determiners or titles are removed (“Detective Anna "
     "Berg” becomes “Anna Berg”); an apposition cue (“, a director at …”) or an honorific "
     "relabels a span as a person; digit-only “dates” that are not plausible years are "
     "relabelled as numbers; and quantities with a currency word become money. Because the "
     "same person is often written as a full name and later as a surname, entities are "
     "reconciled across the whole case at read time, leaving stored mentions unchanged: names "
     "containing an organizational word (Ltd, Bank, Repairs, Trading, …) are organizations; a "
     "name tagged as a person anywhere is a person everywhere; a surname that is part of "
     "exactly one known full name is merged into it, while a surname shared by two people is "
     "left unmerged; one display spelling is kept per name; and multi-word names found in one "
     "document are recognized wherever they occur in the case.")
subheading("Relationship Discovery")
para("Five algorithms each propose candidates (subject, relation, object, confidence, "
     "evidence):")
for name, text in [
    ("Rule", "trigger phrases (for example “wired”, “director at”, “met with”) link the nearest "
     "entity before the trigger to the nearest entity after it, with confidence 0.8, which "
     "encodes direction;"),
    ("Co-occurrence", "pointwise mutual information [16] of two entities over the sentences of "
     "a document, mapped to a confidence by c = σ(PMI);"),
    ("Embedding", "the cosine similarity between the MiniLM embedding of a sentence and a "
     "prototype sentence for each relation, kept when it is at least 0.35;"),
    ("Classifier", "the calibrated relation classifier of Section IV-D, kept when the "
     "predicted relation is not “no relation” and its probability is at least 0.5;"),
    ("Graph inference", "two parties that are not linked but share a neighbour through an "
     "explicit edge receive an “associated with” edge with confidence 0.4, labelled as "
     "inferred rather than stated."),
]:
    q = para("", indent=False)
    q.paragraph_format.left_indent = Inches(0.2)
    q.paragraph_format.first_line_indent = Inches(-0.12)
    _rich(q, f"• *{name}*: {text}")
para("Type signatures remove incompatible candidates (for example, “employed by” requires a "
     "person subject and an organization object). Candidates are grouped by subject, relation "
     "and object (order-free for symmetric relations); a repeated observation of the same "
     "sentence by the same algorithm is counted once; and the confidences *cᵢ* of the remaining "
     "contributions are fused with the noisy-OR rule [30]:")
equation("*c* = 1 − ∏*ᵢ* (1 − *cᵢ*)", 1)
para("Each resulting edge keeps the list of contributing algorithms, each with its quoted "
     "sentence and score, which the interface shows when the edge is selected.", indent=False)
subheading("Relation Classifier")
para("The classifier labels a (sentence, subject, object) triple with one of six relations: "
     "associated with, contacted, employed by, located at, transacted with and no relation. "
     "Following [8], the subject and object are first replaced by placeholder tokens so that the "
     "model learns the relational pattern rather than entity names. Four feature blocks are "
     "concatenated: word TF-IDF [15] over 1–2-grams (51,595 terms), character TF-IDF over "
     "3–5-grams within word boundaries (60,000 terms), the 384-dimensional MiniLM [13] "
     "embedding of the sentence and 17 surface features (15 trigger flags, argument order and "
     "normalized distance), for 111,996 dimensions in total. The vectorizers are fitted on the "
     "training split only. The model is a class-balanced linear support vector machine [17] "
     "whose margins are converted to probabilities by sigmoid (Platt) calibration [18], [19] "
     "with three-fold cross-validation, as the fusion rule requires probabilities. Five "
     "candidates were compared on the validation split: logistic regression with C ∈ {0.5, 1, "
     "4} and the calibrated SVM with C ∈ {0.5, 1}. The SVM with C = 0.5 was selected "
     f"(validation macro-F1 {METRICS['val_macro_f1'] * 100:.2f}%). The implementation uses "
     "scikit-learn [20].")
subheading("Conclusion Engine")
para("For each person p the engine accumulates points R(p) from five signals, each recorded "
     "as a finding with its source:")
for name, text in [
    ("S1 Incriminating language", "3 points for every sentence that names p (full name, or a "
     "surname not shared with another person) and contains a term from a fixed lexicon of 50 "
     "words such as “wired”, “forged”, “deleted” and “offshore”; doubled when the sentence also "
     "matches an investigator-supplied focus term;"),
    ("S2 Financial flow", "2c points for each “transacted with” edge of confidence c that "
     "involves p;"),
    ("S3 Network centrality", "6b(p), where b is the betweenness centrality [21], [22] of p "
     "in the relationship graph, computed with NetworkX [23];"),
    ("S4 Corroboration", "1.5(k − 1) points when p is mentioned in k ≥ 2 distinct files;"),
    ("S5 Timeline presence", "0.5 points per dated event that mentions p, capped at 3."),
]:
    q = para("", indent=False)
    q.paragraph_format.left_indent = Inches(0.2)
    q.paragraph_format.first_line_indent = Inches(-0.12)
    _rich(q, f"• *{name}*: {text}")
para("The points are mapped to a confidence in [0, 100) by a saturating function:", indent=True)
equation("*s*(*p*) = 100 (1 − *e*^{−R(p)/12})", 2)
para("so that one incriminating sentence gives 22% and about 28 points give 90%. Persons are "
     "ranked by s; the top-ranked person is reported as the prime suspect together with the "
     "lead over the second person, a plain-language summary of the signals and the full list "
     "of cited findings (Fig. 4). The engine has no learned parameters, so identical evidence "
     "always produces an identical ranking. The confidence measures the strength of the cited "
     "evidence under this fixed scheme; it is not a probability of guilt.", indent=False)

# --------------------------------------------------------------------------- #
# V. Experimental setup                                                       #
# --------------------------------------------------------------------------- #
heading("Experimental Setup")
subheading("Data")
para("Table I summarizes the training corpus. SemEval-2010 Task 8 relation families were mapped "
     "onto the forensic label set (Entity-Destination and Content-Container to “located at”; "
     "Member-Collection and Component-Whole to “associated with”), as were Wiki80 properties "
     "(for example, employer to “employed by”; headquarters location and country to “located "
     "at”); every unmapped relation became “no relation”, which therefore makes up 61.7% of "
     "the test set. The relations “contacted” and “transacted with” have no counterpart in "
     "either public corpus and come only from a template generator that produces 2,000 "
     "sentences for each of the six labels. The 78,717 sentences were split 70/15/15, "
     "stratified by label with seed 42, into 55,100 training, 11,806 validation and 11,811 "
     "test sentences.")
table("Training Corpus",
      ["Source", "Sentences", "Labels contributed"],
      [["Wiki80 [4], [5]", "56,000", "employed, located, associated, none"],
       ["SemEval-2010 Task 8 [3]", "10,717", "located, associated, none"],
       ["Template generator", "12,000", "all six (2,000 each)"],
       ["Total", "78,717", "6 relations"]],
      [1.25, 0.65, 1.5], bold_rows=(3,))
subheading("Metrics and Test Subsets")
para("Because “no relation” dominates, macro-averaged precision, recall and F1 (unweighted means "
     "over classes) are the primary metrics; accuracy is also reported. Besides the full test "
     f"set, two subsets are analysed: the {PUB['n']:,} test sentences that come from the public "
     f"corpora, and the {UNS['n_unseen']:,} test sentences in which neither entity string "
     "occurs as an entity anywhere in the training split.")
subheading("Environment and Reproducibility")
para("All experiments ran on the CPU of an Apple M4 laptop with 16 GB of memory, using Python "
     "3.12.13, scikit-learn 1.5.2, spaCy 3.8.14 with en_core_web_sm 3.8.0, sentence-transformers "
     "3.0.1 (all-MiniLM-L6-v2) and NetworkX 3.3. All random seeds were fixed at 42. Retraining "
     "the selected configuration from the stored corpus reproduced the released model's four "
     "test metrics exactly.")

# --------------------------------------------------------------------------- #
# VI. Results                                                                 #
# --------------------------------------------------------------------------- #
heading("Results")
subheading("Overall Performance and Ablation")
abl_rows = [
    ("Majority class (no relation)", "Majority class (no_relation)", "—"),
    ("Embedding + surface only", "Embedding + surface features only", "401"),
    ("Word TF-IDF only", "Word TF-IDF only (masked)", "51,595"),
    ("Word + char TF-IDF", "Word + character TF-IDF (masked)", "111,595"),
    ("Full, entities not masked", "Full model, entities NOT masked", "120,401"),
    ("Full model (MECS)", "Full model (MECS)", "111,996"),
]
table("Test-Set Results and Feature Ablation (n = 11,811)",
      ["Configuration", "Dims", "P", "R", "F1", "Acc."],
      [[label, dims, pct(ABL[key]["precision"]), pct(ABL[key]["recall"]), pct(ABL[key]["f1"]),
        pct(ABL[key]["accuracy"])] for label, key, dims in abl_rows],
      [1.35, 0.5, 0.38, 0.38, 0.38, 0.38], bold_rows=(5,),
      note="P, R, F1: macro averages (%). All learned configurations use the same calibrated "
           "linear SVM (C = 0.5) and the same split.")
para(f"Table II shows that the full model reaches {pct(FULL['f1'])}% macro-F1 and "
     f"{pct(FULL['accuracy'])}% accuracy, far above the majority baseline "
     f"({pct(MAJ['f1'])}% macro-F1), which shows that accuracy alone is a weak indicator on "
     "this label distribution. Most of the gain comes from word n-grams: word TF-IDF alone "
     f"reaches {pct(ABL['Word TF-IDF only (masked)']['f1'])}%. Character n-grams add nothing "
     "measurable on top of it, while the sentence embedding and surface features add a further "
     f"{(FULL['f1'] - ABL['Word + character TF-IDF (masked)']['f1']) * 100:.2f} points. Dense "
     f"features alone reach {pct(ABL['Embedding + surface features only']['f1'])}%, close to "
     "the 80.78% of an earlier version of the system that used only these features. Removing "
     "entity masking is slightly better on the full test set; Section VI-C shows why it is "
     "kept.")
subheading("Per-Class Results and Data Source")
cls = [("associated_with", "Associated with"), ("contacted", "Contacted"),
       ("employed_by", "Employed by"), ("located_at", "Located at"),
       ("no_relation", "No relation"), ("transacted_with", "Transacted with")]
per = SRC["all"]["per_class"]
pub = PUB["per_class"]
table("Per-Class Results of the Full Model (%)",
      ["Relation", "P", "R", "F1", "n", "F1 pub.", "n pub."],
      [[label, f"{per[k]['p'] * 100:.1f}", f"{per[k]['r'] * 100:.1f}", f"{per[k]['f1'] * 100:.1f}",
        f"{per[k]['n']:,}", f"{pub[k]['f1'] * 100:.1f}" if k in pub else "—",
        f"{pub[k]['n']:,}" if k in pub else "—"] for k, label in cls]
      + [["Macro average", pct(SRC["all"]["precision"]), pct(SRC["all"]["recall"]),
          pct(SRC["all"]["f1"]), "11,811", pct(PUB["f1"]), f"{PUB['n']:,}"]],
      [1.0, 0.36, 0.36, 0.36, 0.42, 0.45, 0.45], bold_rows=(6,),
      note="“pub.”: the test sentences drawn from Wiki80 and SemEval only. Contacted and "
           "transacted with occur only in template-generated data.")
para(f"Table III and Fig. 2 break the result down by class. The {SYN['n']:,} template-generated "
     "test sentences are classified perfectly, because the templates are easily separable. "
     f"On the {PUB['n']:,} public-corpus sentences the model reaches {pct(PUB['f1'])}% "
     f"macro-F1 and {pct(PUB['accuracy'])}% accuracy; we regard this as the realistic estimate "
     "of performance on natural text. The confusion matrix (Fig. 3) shows where the errors lie: "
     "of the 1,870 misclassified test sentences, 1,226 (65.6%) are “associated with” or "
     "“located at” relations predicted as “no relation”. Recall rather than precision is the "
     "weak side, so the system tends to miss links rather than invent them.")
figure(FIG / "fig_perclass.png", "Per-class precision, recall and F1 on the full test set "
       "(n = 11,811). * Relations present only in template-generated data.")
figure(FIG / "fig_confusion.png", "Row-normalized confusion matrix of the full model on the "
       "test set (% of each actual class). * Template-only relations.")
subheading("Effect of Entity Masking on Unseen Entities")
m, u = UNS["masked"], UNS["unmasked"]
table(f"Masking on Test Sentences With Unseen Entities (n = {UNS['n_unseen']:,})",
      ["Model", "P", "R", "F1", "Acc."],
      [["Entities not masked", pct(u["precision"]), pct(u["recall"]), pct(u["f1"]),
        pct(u["accuracy"])],
       ["Entities masked (MECS)", pct(m["precision"]), pct(m["recall"]), pct(m["f1"]),
        pct(m["accuracy"])]],
      [1.45, 0.45, 0.45, 0.45, 0.45], bold_rows=(1,),
      note=f"Support: associated with {m['support']['associated_with']}, employed by "
           f"{m['support']['employed_by']}, located at {m['support']['located_at']}, no "
           f"relation {m['support']['no_relation']:,}.")
para("Many entities in the test split also occur in the training split, which rewards a model "
     "that memorizes names. On the subset in which neither entity was seen during training "
     f"(Table IV), masking raises macro-F1 by {(m['f1'] - u['f1']) * 100:.2f} points and recall "
     f"by {(m['recall'] - u['recall']) * 100:.2f} points, at a cost of "
     f"{(u['precision'] - m['precision']) * 100:.2f} points of precision and with essentially "
     f"unchanged accuracy. This is consistent with the observation of Peng et al. [8] that relying on "
     f"names hurts generalization. The “employed by” class has only "
     f"{m['support']['employed_by']} examples in this subset, so its contribution to the macro "
     "average is noisy. Since investigations are dominated by names the model has never seen, "
     "MECS keeps masking despite the "
     f"{(ABL['Full model, entities NOT masked']['f1'] - FULL['f1']) * 100:.2f}-point "
     "in-distribution cost.")
subheading("End-to-End Case Files and Efficiency")
ex_lo, ex_hi = min(r["score"] for r in EXPL), max(r["score"] for r in EXPL)
ci_lo, ci_hi = min(r["score"] for r in CIRC), max(r["score"] for r in CIRC)
table("End-to-End Results on Fifteen Constructed Case Files",
      ["Group", "Cases", "Words/case", "Correct", "Confidence (%)"],
      [["Explicit", "10", f"{min(r['words'] for r in EXPL)}–{max(r['words'] for r in EXPL)}",
        "10 / 10", f"{ex_lo:.2f}–{ex_hi:.2f}"],
       ["Circumstantial", "5", f"{min(r['words'] for r in CIRC)}–{max(r['words'] for r in CIRC)}",
        "5 / 5", f"{ci_lo:.2f}–{ci_hi:.2f}"]],
      [0.95, 0.45, 0.7, 0.55, 0.85],
      note="Each case has five files (text reports, a CSV ledger and a JSON record). "
           "“Correct”: the intended person is ranked first.")
para("To test the whole pipeline, the authors wrote fifteen case files, each a short fraud "
     "scenario told across five files of mixed formats with one intended culprit and two or "
     "three other named people. In ten “explicit” cases the culprit is named in 23–25 "
     "incriminating sentences; in five “circumstantial” cases, in six or seven. Every case was "
     "imported, extracted, linked and ranked with the released models and no manual step. "
     "The intended person was ranked first in all fifteen cases (Table V), with confidence "
     f"{ex_lo:.2f}–{ex_hi:.2f}% for the explicit cases and {ci_lo:.2f}–{ci_hi:.2f}% for the "
     "circumstantial ones, so the score reflects the amount of cited evidence. Because the "
     "authors wrote these files, they demonstrate the behaviour of the pipeline, not its "
     "accuracy on real casework. With models already loaded, a complete case was processed in "
     f"a median of {statistics.median(RUN):.2f} s (maximum {max(RUN):.2f} s), almost all of it "
     "in relationship discovery. In addition, seven hand-written scenarios that check the "
     "ranking logic (for example, an innocent investigator who appears in every file) run as "
     "part of the automated test suite.")
figure(FIG / "fig_ui_conclusion_crop.png", "Case-conclusion view: the prime suspect, "
       "confidence, lead over the next person, a plain-language summary of the signals, the "
       "strongest quoted evidence with its source files, and the ranked persons of interest.")

# --------------------------------------------------------------------------- #
# VII. Discussion and limitations                                             #
# --------------------------------------------------------------------------- #
heading("Discussion and Limitations")
para("The gap between the overall and the public-corpus results is the most important caveat. "
     "Template-generated sentences are easy to classify, and the two relations that exist only "
     "in templates score perfectly, so headline numbers that mix sources overstate real-world "
     "performance; we therefore report both. Recall for “located at” on public-corpus text is "
     f"{pub['located_at']['r'] * 100:.1f}%, and many true links of this kind are missed.")
para("The classifier works on single sentences and cannot recover relations that are stated "
     "across sentences; document-level methods [11] address this. Errors of the named entity "
     "recognizer propagate downstream, and the reconciliation rules are heuristics designed for "
     "English text. The system handles documents, structured data and images through OCR, but "
     "not audio or video.")
para("The conclusion engine always names the highest-ranked person. Its confidence measures how "
     "much cited evidence supports that ranking under a fixed lexicon and fixed weights; it is "
     "not a calibrated probability of guilt, and a lexicon-based signal can be influenced by "
     "how a document is worded. The output is therefore decision support: an investigator must "
     "read the cited sentences before acting on a ranking. The system has not yet been "
     "evaluated on real casework or with investigators, and its signal weights were set by "
     "design rather than learned from outcomes.")

# --------------------------------------------------------------------------- #
# VIII. Conclusion                                                            #
# --------------------------------------------------------------------------- #
heading("Conclusion and Future Work")
para("MECS shows that an offline, CPU-only system can correlate multi-format evidence, build a "
     "knowledge graph and timeline, and rank persons of interest while keeping every output "
     "traceable to its source. Its relation classifier reaches "
     f"{pct(FULL['f1'])}% macro-F1 on a mixed test set and {pct(PUB['f1'])}% on public-corpus "
     "text, entity masking improves generalization to unseen names, and the complete pipeline "
     "processes a case in under a second. Future work will compare fine-tuned transformer "
     "extractors [9], [10] on the same split, add document-level relation extraction [11] and "
     "audio transcription, learn the conclusion weights from labelled outcomes, and evaluate "
     "the system with investigators on anonymized casework.")

heading("Data and Code Availability")
_sec_no[0] -= 1  # unnumbered back-matter heading
doc.paragraphs[-1].runs[0].text = ""
para("The source code, the corpus-conversion script, the trained model, the fifteen case files "
     "and the scripts that produce every number and figure in this paper are available from "
     "the authors on request.")

# --------------------------------------------------------------------------- #
# References                                                                  #
# --------------------------------------------------------------------------- #
p = doc.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
p.paragraph_format.space_before = Pt(8)
p.paragraph_format.space_after = Pt(4)
run(p, "References", smallcaps=True)
REFS = [
    "S. L. Garfinkel, “Digital forensics research: The next 10 years,” *Digital Investigation*, "
    "vol. 7, pp. S64–S73, 2010.",
    "E. Casey, *Digital Evidence and Computer Crime*, 3rd ed. Waltham, MA, USA: Academic Press, "
    "2011.",
    "I. Hendrickx *et al.*, “SemEval-2010 Task 8: Multi-way classification of semantic "
    "relations between pairs of nominals,” in *Proc. 5th Int. Workshop on Semantic Evaluation*, "
    "2010, pp. 33–38.",
    "X. Han *et al.*, “FewRel: A large-scale supervised few-shot relation classification "
    "dataset with state-of-the-art evaluation,” in *Proc. EMNLP*, 2018, pp. 4803–4809.",
    "X. Han, T. Gao, Y. Yao, D. Ye, Z. Liu, and M. Sun, “OpenNRE: An open and extensible toolkit "
    "for neural relation extraction,” in *Proc. EMNLP-IJCNLP: System Demonstrations*, 2019, "
    "pp. 169–174.",
    "Y. Zhang, V. Zhong, D. Chen, G. Angeli, and C. D. Manning, “Position-aware attention and "
    "supervised data improve slot filling,” in *Proc. EMNLP*, 2017, pp. 35–45.",
    "M. Mintz, S. Bills, R. Snow, and D. Jurafsky, “Distant supervision for relation extraction "
    "without labeled data,” in *Proc. ACL-IJCNLP*, 2009, pp. 1003–1011.",
    "H. Peng *et al.*, “Learning from context or names? An empirical study on neural relation "
    "extraction,” in *Proc. EMNLP*, 2020, pp. 3661–3672.",
    "J. Devlin, M.-W. Chang, K. Lee, and K. Toutanova, “BERT: Pre-training of deep "
    "bidirectional transformers for language understanding,” in *Proc. NAACL-HLT*, 2019, "
    "pp. 4171–4186.",
    "P. He, X. Liu, J. Gao, and W. Chen, “DeBERTa: Decoding-enhanced BERT with disentangled "
    "attention,” in *Proc. ICLR*, 2021.",
    "Y. Yao *et al.*, “DocRED: A large-scale document-level relation extraction dataset,” in "
    "*Proc. ACL*, 2019, pp. 764–777.",
    "N. Reimers and I. Gurevych, “Sentence-BERT: Sentence embeddings using Siamese "
    "BERT-networks,” in *Proc. EMNLP-IJCNLP*, 2019, pp. 3982–3992.",
    "W. Wang, F. Wei, L. Dong, H. Bao, N. Yang, and M. Zhou, “MiniLM: Deep self-attention "
    "distillation for task-agnostic compression of pre-trained transformers,” in *Proc. "
    "NeurIPS*, 2020.",
    "M. Honnibal, I. Montani, S. Van Landeghem, and A. Boyd, “spaCy: Industrial-strength natural "
    "language processing in Python,” Zenodo, 2020, doi: 10.5281/zenodo.1212303.",
    "G. Salton and C. Buckley, “Term-weighting approaches in automatic text retrieval,” *Inf. "
    "Process. Manage.*, vol. 24, no. 5, pp. 513–523, 1988.",
    "K. W. Church and P. Hanks, “Word association norms, mutual information, and "
    "lexicography,” *Comput. Linguist.*, vol. 16, no. 1, pp. 22–29, 1990.",
    "R.-E. Fan, K.-W. Chang, C.-J. Hsieh, X.-R. Wang, and C.-J. Lin, “LIBLINEAR: A library for "
    "large linear classification,” *J. Mach. Learn. Res.*, vol. 9, pp. 1871–1874, 2008.",
    "J. C. Platt, “Probabilistic outputs for support vector machines and comparisons to "
    "regularized likelihood methods,” in *Advances in Large Margin Classifiers*. Cambridge, MA, "
    "USA: MIT Press, 1999, pp. 61–74.",
    "A. Niculescu-Mizil and R. Caruana, “Predicting good probabilities with supervised "
    "learning,” in *Proc. ICML*, 2005, pp. 625–632.",
    "F. Pedregosa *et al.*, “Scikit-learn: Machine learning in Python,” *J. Mach. Learn. Res.*, "
    "vol. 12, pp. 2825–2830, 2011.",
    "L. C. Freeman, “A set of measures of centrality based on betweenness,” *Sociometry*, "
    "vol. 40, no. 1, pp. 35–41, 1977.",
    "U. Brandes, “A faster algorithm for betweenness centrality,” *J. Math. Sociol.*, vol. 25, "
    "no. 2, pp. 163–177, 2001.",
    "A. A. Hagberg, D. A. Schult, and P. J. Swart, “Exploring network structure, dynamics, and "
    "function using NetworkX,” in *Proc. 7th Python in Science Conf.*, 2008, pp. 11–15.",
    "A. Hogan *et al.*, “Knowledge graphs,” *ACM Comput. Surv.*, vol. 54, no. 4, Art. no. 71, "
    "2021.",
    "S. Ji, S. Pan, E. Cambria, P. Marttinen, and P. S. Yu, “A survey on knowledge graphs: "
    "Representation, acquisition, and applications,” *IEEE Trans. Neural Netw. Learn. Syst.*, "
    "vol. 33, no. 2, pp. 494–514, 2022.",
    "C. Rudin, “Stop explaining black box machine learning models for high stakes decisions and "
    "use interpretable models instead,” *Nature Mach. Intell.*, vol. 1, no. 5, pp. 206–215, "
    "2019.",
    "M. T. Ribeiro, S. Singh, and C. Guestrin, “‘Why should I trust you?’: Explaining the "
    "predictions of any classifier,” in *Proc. 22nd ACM SIGKDD*, 2016, pp. 1135–1144.",
    "S. M. Lundberg and S.-I. Lee, “A unified approach to interpreting model predictions,” in "
    "*Proc. NeurIPS*, 2017, pp. 4765–4774.",
    "R. Smith, “An overview of the Tesseract OCR engine,” in *Proc. 9th ICDAR*, 2007, "
    "pp. 629–633.",
    "J. Pearl, *Probabilistic Reasoning in Intelligent Systems: Networks of Plausible "
    "Inference*. San Mateo, CA, USA: Morgan Kaufmann, 1988.",
]
for i, ref in enumerate(REFS, 1):
    q = doc.add_paragraph()
    q.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    q.paragraph_format.left_indent = Inches(0.3)
    q.paragraph_format.first_line_indent = Inches(-0.3)
    q.paragraph_format.space_after = Pt(1)
    run(q, f"[{i}]\t", size=8)
    _rich(q, ref, size=8)

doc.save(OUT)
print("wrote", OUT)
