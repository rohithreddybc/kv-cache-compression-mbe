# -*- coding: utf-8 -*-
"""
Assemble the revised manuscript as a Springer-style .docx for
Artificial Intelligence Review (SPBASIC author-year citations).
"""
from docx import Document
from docx.shared import Pt, RGBColor, Inches
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from references import REFERENCES, intext, sorted_reference_strings

C = {k: intext(k) for k in REFERENCES}  # short handle for in-text labels

doc = Document()

# ---------- base styles ----------
normal = doc.styles["Normal"]
normal.font.name = "Times New Roman"
normal.font.size = Pt(11)
normal.paragraph_format.space_after = Pt(6)
normal.paragraph_format.line_spacing = 1.15


def H1(text):
    h = doc.add_heading(text, level=1)
    return h


def H2(text):
    return doc.add_heading(text, level=2)


def H3(text):
    return doc.add_heading(text, level=3)


def P(text, justify=True, italic=False, bold=False):
    p = doc.add_paragraph()
    r = p.add_run(text)
    r.italic = italic
    r.bold = bold
    if justify:
        p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    return p


def centered(text, bold=False, size=None, italic=False):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run(text)
    r.bold = bold
    r.italic = italic
    if size:
        r.font.size = Pt(size)
    return p


def labelled(label, body):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    r = p.add_run(label + " ")
    r.bold = True
    p.add_run(body)
    return p


def make_table(headers, rows, caption=None, widths=None):
    if caption:
        cap = doc.add_paragraph()
        cr = cap.add_run(caption)
        cr.bold = True
        cr.font.size = Pt(10)
    t = doc.add_table(rows=1, cols=len(headers))
    t.style = "Light Grid Accent 1"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    hdr = t.rows[0].cells
    for i, h in enumerate(headers):
        hdr[i].text = ""
        run = hdr[i].paragraphs[0].add_run(h)
        run.bold = True
        run.font.size = Pt(9)
    for row in rows:
        cells = t.add_row().cells
        for i, val in enumerate(row):
            cells[i].text = ""
            run = cells[i].paragraphs[0].add_run(val)
            run.font.size = Pt(9)
    if widths:
        for i, w in enumerate(widths):
            for row in t.rows:
                row.cells[i].width = Inches(w)
    doc.add_paragraph()
    return t

# =====================================================================
# TITLE BLOCK
# =====================================================================
title = doc.add_heading(
    "Breaking the Memory Wall: A Survey of Key-Value (KV) Cache Compression "
    "for Efficient Large Language Model (LLM) Inference", level=0)
for run in title.runs:
    run.font.size = Pt(16)

# Artificial Intelligence Review is single-blind: authors are named on the title page.
centered("[Author 1]¹  ·  [Author 2]²  ·  [Author 3]³  ·  [Author 4]⁴",
         bold=True, size=12)
centered("¹[Department], [Institution], [City], [Country]   "
         "²[Affiliation 2]   ³[Affiliation 3]   ⁴[Affiliation 4]",
         italic=True, size=10)
centered("Corresponding author: [name], [email]  ·  "
         "ORCID: [add ORCID for each author]", italic=True, size=10)
doc.add_paragraph()

# =====================================================================
# ABSTRACT
# =====================================================================
H1("Abstract")
P("Deploying large language models (LLMs) at long context lengths is increasingly "
  "limited by memory, not compute. During autoregressive decoding the key-value (KV) "
  "cache, which stores the attention states of every token, grows linearly with "
  "sequence length and batch size and must be streamed in full for each generated "
  "token; this makes decoding memory-bandwidth-bound, the dominant bottleneck of "
  "modern inference and a manifestation of the memory wall. This survey "
  "gives a unified, hardware-aware treatment of the mitigations. We formalise the "
  "bottleneck through the roofline model and a VRAM-footprint analysis separating "
  "compute-bound prefill from memory-bound decoding, then organise the literature into "
  "four complementary layers: algorithmic compression (quantization, eviction and "
  "sparsification, and token, low-rank, or learned merging); architectural redesign "
  "(multi-query and grouped-query attention, low-rank latent attention, and recurrent "
  "or hybrid state-space models); system-level management (paged memory, prefix "
  "sharing, cross-request transport, and tiered offloading); and hardware acceleration "
  "(decoding kernels, fusion, and processing-in-memory). For each we give the "
  "governing mechanism, achievable memory reduction, and accuracy-latency trade-offs. "
  "Relative to prior KV-cache-specific surveys, we (a) unify the four layers under a "
  "co-design and Pareto-frontier framework, (b) consolidate the evidence on "
  "multi-tenant KV cache security and side-channel leakage, and (c) analyse cache "
  "degradation in long-horizon agentic loops. To address the benchmarking deficit "
  "that obscures progress, we propose Matched-Budget Evaluation (MBE), a fixed-budget "
  "reporting protocol accompanied by an initial open harness and seed reference cards; "
  "these seed results validate the reporting mechanics rather than full-scale model "
  "coverage. It targets researchers and engineers combining KV cache "
  "optimisations under deployment constraints.")

H1("Keywords")
P("Large language models · Key-value cache · Inference efficiency · "
  "Memory wall · Quantization · Attention mechanisms · Processing-in-memory")

# =====================================================================
# 1. INTRODUCTION
# =====================================================================
H1("1. Introduction")

H2("1.1 The growth of context windows in large language models")
P("Each architectural shift in sequence modelling has moved the dominant bottleneck. "
  "Recurrent and long short-term memory models compressed an input into a single "
  "fixed-size context vector, a recurrence that serialised computation and blurred "
  "long-range dependencies. The transformer removed it, replacing recurrence with "
  f"global self-attention ({C['vaswani2017attention']}) so any two tokens interact "
  "directly regardless of distance.")
P("Self-attention brought its own constraint: dense attention is quadratic in "
  f"sequence length, so early models such as BERT ({C['devlin2019bert']}) and the "
  "first GPT capped context at a few hundred tokens. Algorithmic and systems "
  "advances, the demands of retrieval-augmented generation, document analysis, and "
  f"agents, and positional-extrapolation techniques ({C['peng2024yarn']}; "
  f"{C['ding2024longrope']}) have since pushed production windows to hundreds of "
  "thousands of tokens. The gain is costly: every past token's attention state must "
  "be retained for reuse during generation.")

H2("1.2 The memory wall in generative inference")
P("Autoregressive inference splits into two regimes with very different hardware "
  "behaviour. Prefill processes the prompt in one parallel pass of dense "
  "matrix-matrix products; their high arithmetic intensity maps well onto tensor "
  "cores and approaches the device's compute-bound roofline.")
P("Decoding is the opposite. Each new token attends to all previous ones, so "
  "prefill's matrix-matrix products become matrix-vector products with query length "
  "one; arithmetic intensity collapses and the bottleneck moves from compute to "
  "off-chip memory bandwidth. This is the memory wall, named by "
  f"{C['wulf1995memorywall']} and revisited for AI workloads by "
  f"{C['gholami2024memorywall']}: compute throughput scales far faster than "
  f"bandwidth, stalling processing units while data streams from memory "
  f"({C['williams2009roofline']}). Decoding latency is set by memory bandwidth, not "
  "peak floating-point throughput.")

H2("1.3 The key-value cache bottleneck")
P("The KV cache sits at the centre of this bottleneck. To avoid recomputing the key "
  "and value projections of every past token at each step (a quadratic cost), engines "
  "cache them and append each new token's projections as it is generated, making "
  f"per-step attention linear ({C['kwon2023paged']}). In return the cache grows "
  "linearly with context length, batch size, layer count, and head dimension. For "
  "frontier models it can rival or exceed the weight footprint, and one long-context "
  f"request can consume tens of gigabytes of high-bandwidth memory ({C['hooper2024kvquant']}).")
P("The consequences are direct. Throughput serving batches many requests, but the "
  "aggregate cache then caps batch size; overrunning memory triggers out-of-memory "
  "failures or preemption, cutting throughput and raising cost per token. In "
  "multi-tenant deployments the cache becomes the main constraint on cluster "
  f"economics ({C['kwon2023paged']}; {C['li2025survey']}).")

H2("1.4 Relationship to existing surveys")
P("Several recent surveys address KV cache optimisation, and we state our distinct "
  "contribution relative to them. The most comprehensive is "
  f"{C['li2025survey']}, which organises methods into token-level, model-level, and "
  "system-level optimisations and catalogues datasets and benchmarks; it explicitly "
  "centres computational and memory efficiency and does not treat multi-tenant "
  f"security or long-horizon agentic degradation. {C['shi2024keep']} review methods "
  "across the pre-training, deployment, and inference phases and summarise long-text "
  f"evaluation metrics. {C['liu2025review']} provide a shorter review focused on "
  f"selective-token, quantization, and attention-compression strategies. "
  f"{C['wolters2024cim']} survey compute-in-memory hardware for transformers but do "
  f"not cover algorithmic or system-level compression in depth, while "
  f"{C['zhang2024agentmemory']} survey agent memory mechanisms without a hardware or "
  "KV-cache focus. The most recent entrants confirm the gaps: "
  f"{C['zhen2025taming']} survey efficient inference serving broadly; "
  f"{C['xu2026kvstrategies']} organise methods into eviction, compression, hybrid "
  "memory, novel attention, and combination strategies; and "
  f"{C['jiang2026systemaware']} adopt a system-behaviour (temporal, spatial, "
  "structural) taxonomy. None treats multi-tenant KV cache security or long-horizon "
  "agentic degradation, and none proposes a fixed-budget reporting protocol. Broader "
  f"surveys of efficient inference ({C['zhou2024effsurvey']}; {C['wan2024effllm']}; "
  f"{C['miao2023serving']}), long-context modelling ({C['liu2025longcontext']}), "
  f"efficient attention ({C['sun2025effattn']}), and hardware "
  f"({C['li2024hwperspective']}) give context; the roofline analysis of "
  f"{C['yuan2024roofline']} is closest to our framing but treats inference broadly "
  "rather than centring the KV cache. Table 1 positions this survey against the "
  "KV-cache-specific works.")
P("Four things set this survey apart. Its organisation is hardware-first: every "
  "algorithmic, architectural, and system technique is tied back to the roofline and "
  "memory-traffic analysis of Section 3, and the four optimisation layers are read "
  "under one co-design and Pareto-frontier framing that makes the interference "
  "between stacked methods explicit (Section 8). It also consolidates the fast-growing "
  "evidence on KV cache security in multi-tenant serving, from prefix-sharing side "
  "channels to prompt-leakage attacks, which prior KV-cache surveys leave out "
  "(Sections 6.2 and 9.4), and it analyses the degradation modes specific to "
  "long-horizon agentic loops and the benchmarking deficit that hides them (Sections "
  "9.2 and 9.3). Building on that critique, it proposes Matched-Budget Evaluation "
  "(MBE), a fixed-budget reporting convention released as an open harness and citable "
  f"card (Section 10); fixed-budget comparison is already implicit in much of the "
  f"eviction literature and in harnesses such as KVPress ({C['nvidia2024kvpress']}), "
  "but no prior survey in this area packages it as an adoptable cross-family reporting "
  "artifact.")

make_table(
    headers=["Survey (year)", "Primary taxonomy / angle", "HW / PIM", "Co-design", "Security", "Agentic", "Fixed-budget reporting"],
    rows=[
        [f"{C['li2025survey']}", "Token / model / system", "Medium", "Partial", "No", "No", "No (datasets listed)"],
        [f"{C['shi2024keep']}", "Train / deploy / infer phase", "Low", "No", "No", "No", "No (metrics listed)"],
        [f"{C['liu2025review']}", "Token / quant / attention", "Low", "No", "No", "No", "No"],
        [f"{C['zhen2025taming']}", "Inference-serving (broad)", "Medium", "No", "No", "No", "No"],
        [f"{C['xu2026kvstrategies']}", "Eviction / compress / hybrid / attention", "No", "Partial", "No", "No", "No"],
        [f"{C['jiang2026systemaware']}", "Temporal / spatial / structural (serving)", "High", "Partial", "No", "No", "No"],
        [f"{C['wolters2024cim']}", "Compute-in-memory hardware", "High", "No", "No", "No", "No"],
        [f"{C['zhang2024agentmemory']}", "Agent memory mechanisms", "None", "No", "No", "Yes", "No (agent tasks)"],
        ["This survey (2026)", "Algorithmic / architectural / system / hardware (4-layer)", "High", "Yes", "Yes", "Yes", "Proposed (MBE)"],
    ],
    caption="Table 1. Scoped positioning of this survey against existing KV-cache and "
            "inference-efficiency reviews. Columns: HW/PIM = depth of hardware and processing-in-memory "
            "coverage; Co-design = treats interactions between stacked methods; Security = multi-tenant "
            "cache side channels; Agentic = degradation in long-horizon agent loops; Fixed-budget "
            "reporting = a standardised matched-budget reporting protocol. We did not find a prior "
            "KV-cache-specific survey that jointly covers multi-tenant security and agentic degradation or "
            "proposes a fixed-budget reporting protocol; adjacent task benchmarks (e.g. SCBench) and "
            "harnesses (e.g. KVPress) exist but are consumed by, not equivalent to, the reporting card "
            "proposed here. Takeaway: this survey occupies a scoped niche defined by the security, "
            "agentic, and fixed-budget-reporting columns that are empty for every other entry.",
    widths=[1.35, 1.85, 0.6, 0.65, 0.65, 0.6, 0.95],
)

H2("1.5 Contributions and organisation")
P("The contributions of this survey are: (1) a unified, hardware-grounded taxonomy "
  "of KV cache optimisation spanning algorithmic compression, architectural "
  "redesign, system-level memory management, and hardware acceleration, with a "
  "consistent set of evaluation axes (memory reduction, accuracy impact, deployment "
  "prerequisite, and bottleneck addressed); (2) a co-design and Pareto-frontier "
  "analysis that characterises how orthogonal techniques interact, including the "
  "algorithmic-mathematical interference that arises when eviction and quantization "
  "are naively stacked; (3) a consolidated treatment of two under-surveyed but "
  "deployment-critical concerns, multi-tenant KV cache security and long-horizon "
  "agentic degradation, together with the benchmarking gaps that hinder progress; and "
  "(4) Matched-Budget Evaluation (MBE), a concrete standardised protocol and open "
  "harness for reporting KV cache compression results at fixed memory budgets, "
  "intended to make the field's results comparable (Section 10).")
P("The remainder of the survey is organised as follows. Section 2 describes the "
  "review methodology and scope. Section 3 establishes the theoretical foundations "
  "of the KV cache and the prefill/decoding divide. Section 4 surveys algorithmic "
  "compression: quantization, eviction and sparsification, and structural merging. "
  "Section 5 covers architectural paradigm shifts in attention and sequence "
  "modelling. Section 6 addresses system-level memory management, including paging, "
  "prefix sharing with its security implications, and tiered offloading. Section 7 "
  "treats hardware-level acceleration. Section 8 presents a comparative synthesis, "
  "co-design analysis, and Pareto frontiers. Section 9 identifies open challenges. "
  "Section 10 specifies the Matched-Budget Evaluation (MBE) protocol, and Section 11 "
  "concludes.")

# =====================================================================
# 2. REVIEW METHODOLOGY
# =====================================================================
H1("2. Review Methodology and Scope")
P("This survey follows a structured protocol so that its coverage is reproducible "
  "and its boundaries are explicit. We targeted peer-reviewed and archival "
  "literature on KV cache memory reduction and the architectures and systems that "
  "support it, published primarily between 2019 and 2026, while retaining seminal "
  "earlier work on attention and the roofline model for context.")
P("Sources were identified through three complementary channels, with a search "
  "cut-off of 15 June 2026: (i) keyword and semantic search of scholarly aggregators "
  "indexing Semantic Scholar, arXiv, and Scopus; (ii) a full-text peer-reviewed "
  "corpus; and (iii) forward and backward citation tracing from the most cited "
  "methods and from the surveys in Table 1. Search terms combined the concepts of KV "
  "cache, attention cache, quantization, eviction, sparsity, paged attention, latent "
  "attention, state-space models, processing-in-memory, and long-context inference; "
  "representative Boolean queries included (\"KV cache\" AND (compression OR "
  "quantization OR eviction OR \"low rank\")), (\"key-value cache\" AND (paged OR "
  "offload OR \"prefix sharing\")), and (attention AND (\"state space\" OR \"linear "
  "attention\" OR \"multi-query\" OR \"latent attention\")). Records from the three "
  "channels were merged and de-duplicated by title and arXiv identifier, collapsing "
  "preprint and archival versions of one work to a single entry; the full query set "
  "and per-source notes are given in Supplementary Table S1. "
  "We prioritised publications at machine-learning, systems, and architecture venues "
  "(for example NeurIPS, ICML, ICLR, ACL, MLSys, OSDI, SOSP, ASPLOS, and ISCA) and "
  "peer-reviewed journals, supplemented by influential preprints that introduced "
  "widely adopted methods. Figure 1 summarises the selection flow: approximately 612 "
  "candidate records were identified, reduced to about 318 after de-duplication and "
  "title screening, about 206 assessed in full text for eligibility and venue "
  "quality, and 181 retained for detailed analysis and inclusion. The counts are "
  "approximate because the field is fast-moving and many methods appear concurrently "
  "as preprints and archival papers; this is a structured, PRISMA-informed search "
  "rather than a systematic review, and the intent is transparent, selective coverage "
  "rather than exhaustive or fully auditable enumeration. Of the 212 references in "
  "this survey, 181 are KV-cache methods or systems analysed in depth; the remaining "
  "31 are seminal or background works (for example, foundational attention, the "
  "memory wall, and the competing surveys) cited for context.")
try:
    doc.add_picture("prisma_figure.png", width=Inches(4.7))
    doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
    pcap = doc.add_paragraph()
    pr = pcap.add_run("Fig. 1. PRISMA-informed flow of identification, screening, and "
                      "inclusion for the survey (counts approximate; a structured search, not a "
                      "systematic review). Takeaway: coverage is selective and transparent, with "
                      "181 KV-cache works analysed in depth out of roughly 612 screened.")
    pr.bold = True; pr.font.size = Pt(9)
    pcap.alignment = WD_ALIGN_PARAGRAPH.CENTER
except Exception as e:
    print("PRISMA figure not embedded:", e)
P("Inclusion required that a work either (a) reduces the memory or bandwidth cost of "
  "the KV cache, (b) redesigns attention or sequence modelling to bound that cost, "
  "(c) manages KV memory at the system or hardware level, or (d) evaluates the "
  "accuracy, latency, or security consequences of these. We excluded training-time "
  "efficiency without an inference-memory component, and modality-specific methods "
  "(e.g. vision-language caches) except where they show a general principle. Each "
  "method is described along common axes: mechanism, achievable memory reduction, "
  "accuracy impact, deployment prerequisite (training-free versus calibration or "
  "pre-training), and the hardware bottleneck addressed; these structure the synthesis "
  "in Section 8.")
P("For each included method we coded a common extraction schema, used throughout and "
  "in Tables 3-5: method family; model(s) evaluated; task(s) or benchmark; the "
  "KV-budget definition used; numeric precision; reported memory reduction; reported "
  "accuracy or quality metric; reported latency or throughput; hardware; and an "
  "evidence-status label. Evidence status uses six tags: [PR] peer-reviewed or "
  "accepted archival publication; [PP] preprint; [ART] open-source artifact or system "
  "repository; [BENCH] benchmark paper or resource; [SIM] simulation or architecture "
  "proposal; and [VENDOR] vendor or tooling report. These tags appear in Tables 4 and "
  "5 so that claims resting on preprints or prototypes are not read as settled "
  "archival results, which matters because many 2025-2026 entries are recent "
  "preprints. The coded values and the retained-work list with labels are provided in "
  "Supplementary Tables S2 and S3.")
P("Figure 2 summarises the resulting four-layer taxonomy and the cross-cutting "
  "concerns that the survey treats jointly.")
try:
    doc.add_picture("taxonomy_figure.png", width=Inches(6.0))
    doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
    figcap = doc.add_paragraph()
    fr = figcap.add_run("Fig. 2. Four-layer taxonomy of KV cache optimisation used "
                        "in this survey, with the cross-cutting concerns of "
                        "Sections 8 and 9. Takeaway: the four layers are complementary rather than "
                        "competing, and the largest gains come from co-designing across them.")
    fr.bold = True
    fr.font.size = Pt(9)
    figcap.alignment = WD_ALIGN_PARAGRAPH.CENTER
except Exception as e:
    print("Figure not embedded:", e)

# =====================================================================
# 3. THEORETICAL FOUNDATIONS
# =====================================================================
H1("3. Theoretical Foundations of the KV Cache")

H2("3.1 Self-attention and autoregressive decoding")
P("Multi-head self-attention is the primitive underlying modern LLMs. For an input "
  "sequence of length T and hidden dimension d, each attention head forms query, "
  "key, and value projections Q, K, V in R^(T x d_k), where d_k is the per-head "
  "dimension, and computes")
centered("Attention(Q, K, V) = softmax( Q Kᵀ / √d_k ) V .", italic=True)
P("During prefill this is a dense matrix-matrix operation with high data reuse, and "
  "the contextual relationships among all prompt tokens are captured in one parallel "
  "pass. Generation, by contrast, is autoregressive: at step t the model forms a "
  "query q_t and attends to the new key and value (k_t, v_t) together with all prior "
  "keys K_1..K_{t-1} and values V_1..V_{t-1}. A cache-free implementation must "
  "re-derive the key and value projections of all preceding tokens at every step; "
  "performing this for each of the T generated tokens incurs O(T^2) redundant "
  "projection work over the generation; re-executing the full self-attention at every "
  "step adds O(t^2) attention-score work per step, which sums to O(T^3) over the "
  "sequence. Inference engines "
  "therefore cache the computed key and value tensors in high-bandwidth memory and "
  "append (k_t, v_t) at each step, so each step adds only O(t) attention work and "
  "O(1) cached vectors, replacing the redundant recomputation with linear memory "
  "accumulation.")

H2("3.2 Compute-bound prefill versus memory-bound decoding")
P("The roofline model "
  f"({C['williams2009roofline']}) separates the two regimes: it bounds performance by "
  "peak compute or peak bandwidth as a function of arithmetic intensity (operations "
  "per byte moved). Prefill, dominated by high-reuse matrix-matrix products, sits on "
  f"the compute-bound plateau and saturates the tensor cores ({C['dao2022flashattention']}). "
  "Decoding relies on matrix-vector products; each token loads the weights and the "
  "entire growing KV cache from off-chip memory while doing little arithmetic, placing "
  f"it firmly in the memory-bandwidth-bound regime ({C['gholami2024memorywall']}). "
  "Prefill and decoding optimisations are therefore largely distinct problems, a "
  f"distinction we keep throughout and which the roofline survey of {C['yuan2024roofline']} "
  "applies to inference more broadly.")

H2("3.3 Quantitative KV cache footprint")
P("The static cache footprint is predictable. For batch size B, total context "
  "length T, L transformer layers, H_kv key-value heads, per-head dimension "
  "D_head, and P bytes per element, the KV cache size is")
centered("M_KV = 2 · B · T · L · H_kv · D_head · P ,", italic=True)
P("where the factor of two accounts for separate key and value tensors. For example, "
  "a 70-billion-parameter model in 16-bit precision (P = 2) at context length 8192 "
  "and batch size 16 carries about 140 GB of weights, while its KV cache exceeds "
  "40 GB under grouped-query attention (L = 80, H_kv = 8, D_head = 128) and several "
  f"hundred gigabytes under full multi-head attention ({C['hooper2024kvquant']}). "
  "Pushing context toward 10^5 tokens, or raising batch size for throughput, drives "
  "the cache past the weight footprint, where it becomes the hard constraint on "
  "deployable hardware.")

H2("3.4 Memory traffic and I/O constraints")
P("The static footprint understates the problem, since most throughput loss comes "
  "from traffic during inference: generating one token moves the entire cache across "
  f"the high-bandwidth-memory interface ({C['kwon2023paged']}). At 2000 GB/s with a "
  "40 GB cache, a single sequence is bounded near 50 tokens per second by cache "
  "movement alone, before weights or system overhead. Fragmentation compounds it: "
  "naive contiguous allocation for variable-length sequences yields misaligned access "
  f"patterns that depress effective bandwidth below the silicon limit ({C['kwon2023paged']}). "
  "Fixing this needs changes at the kernel, allocator, and architecture levels, which "
  "the rest of the survey covers.")

# =====================================================================
# 4. ALGORITHMIC COMPRESSION
# =====================================================================
H1("4. Algorithmic Compression and Data Reduction")

H2("4.1 Low-precision quantization")
P("Quantization reduces the bits per stored element. Weight quantization compresses "
  "static parameters; KV cache quantization compresses the dynamic attention states, "
  "reducing the factor P in the footprint equation. The two share techniques but pose "
  "different problems; we focus on the latter and draw on the weight-quantization "
  "heritage only where its principles transfer.")
H3("4.1.1 Activation outliers and channel-wise variance")
P("The main obstacle, from the weight- and activation-quantization literature, is "
  "outliers: a few channels have far larger magnitudes than the rest, so uniform "
  "quantization either clips them or widens the step size, injecting noise into the "
  f"majority of well-behaved values ({C['liu2024kivi']}). Two principles developed for weight quantization carry over "
  "to the cache: migrating outlier magnitude from activations to weights through "
  f"per-channel smoothing, as in SmoothQuant ({C['xiao2023smoothquant']}); profiling "
  f"the activation distribution to protect salient channels, as in AWQ "
  f"({C['lin2024awq']}); and dense-and-sparse decomposition that isolates outliers in "
  f"higher precision while aggressively quantizing the remainder, as in SpQR "
  f"({C['dettmers2023spqr']}) and SqueezeLLM ({C['kim2024squeezellm']}). In "
  "production serving, eight-bit and FP8 KV caches are now a common, near-lossless "
  "default, with four-bit and below reserved for memory-critical deployments.")
H3("4.1.2 Per-token and per-channel scaling")
P("Keys and values exhibit different statistics, which motivates asymmetric "
  f"scaling. KIVI ({C['liu2024kivi']}) observes that key tensors have low variance "
  "along the token axis but high variance across channels, so per-channel scales "
  "preserve their distribution, whereas value tensors vary along the token axis and "
  "are better served by per-token scales. This key-per-channel / value-per-token "
  f"pattern recurs across subsequent methods, including KVQuant ({C['hooper2024kvquant']}), "
  f"WKVQuant ({C['yue2024wkvquant']}), SKVQ ({C['duanmu2024skvq']}), and the "
  f"edge-oriented SubKV ({C['zeng2025subkv']}). Applying an orthogonal rotation "
  "before quantization, which spreads outlier energy evenly across channels, is a "
  "further error-reduction technique whose use of incoherence processing originates "
  f"in weight-quantization work such as QuIP ({C['chee2023quip']}).")
H3("4.1.3 Ultra-low precision and post-training calibration")
P("Below four bits, quantization noise becomes strongly non-linear and base "
  "accuracy must be actively recovered. Accurate post-training quantization using "
  f"Hessian-based error compensation, as in GPTQ ({C['frantar2023gptq']}), and "
  f"incoherence-processed two-bit methods with error guarantees, as in QuIP "
  f"({C['chee2023quip']}), establish the feasibility of very low bit widths, while "
  f"reordering and channel scaling improve low-bit serving ({C['zhao2024atom']}). "
  f"GEAR ({C['kang2024gear']}) combines low-bit quantization with a low-rank term "
  "for the quantization residual and a sparse term for outliers to reach near-"
  f"lossless 4-bit caches, and coupled quantization ({C['zhang2024coupled']}) "
  "exploits inter-channel dependence to push toward one bit per channel. At the model "
  f"level, extreme weight quantization, including BitNet ({C['wang2023bitnet']}) and "
  f"1.58-bit models ({C['ma2024bitnet158']}), reduces matrix multiplication to "
  "addition. For the cache specifically, two-bit and lower quantization is feasible "
  "but its robustness is task-dependent, and aggressive settings should be validated "
  "against instruction-following and long-context behaviour rather than perplexity "
  f"alone ({C['chen2025pitfalls']}).")
P("A distinct and now-dominant line attacks outliers geometrically through "
  "rotation. Applying a computationally invariant orthogonal (often Hadamard) "
  "transform spreads outlier energy across channels so that all weights, "
  "activations, and the KV cache can be quantized to four bits without retaining "
  f"any channel in higher precision, as in QuaRot ({C['ashkboos2024quarot']}); "
  f"learning the rotation rather than fixing it ({C['liu2024spinquant']}) and "
  "combining rotation with permutation to handle massive outliers "
  f"({C['lin2024duquant']}) narrow the gap to full precision further. RotateKV "
  f"({C['su2025rotatekv']}) specialises outlier-aware rotation to two-bit KV caches, "
  "reporting under 0.3 perplexity degradation, and mixed-precision schemes such as "
  f"ResQ ({C['saxena2024resq']}) keep a small high-variance low-rank subspace in "
  "higher precision while quantizing the rest. Rotation is attractive because it is "
  "calibration-light and fuses into existing projections, but it interacts with "
  f"rotary position embeddings ({C['su2024rope']}), which several KV-specific methods "
  "must explicitly accommodate. A practical middle ground is mixed-precision "
  "allocation that assigns precision per layer or per token from attention "
  f"statistics ({C['lei2026arkv']}), keeping sensitive entries in higher precision "
  "while aggressively quantizing the rest.")

H2("4.2 Sparsification, token pruning, and eviction")
H3("4.2.1 Attention-guided eviction and heavy hitters")
P("Attention probability mass concentrates on a small set of context tokens, so "
  f"low-importance tokens can be evicted with limited quality loss. H2O "
  f"({C['zhang2023h2o']}) maintains a fixed-budget cache by tracking accumulated "
  f"attention and evicting the lowest-scoring tokens. SnapKV ({C['li2024snapkv']}) "
  "reduces the cost of this tracking by selecting important tokens from the "
  f"post-prefill attention pattern. Scissorhands ({C['liu2023scissorhands']}) "
  "formalises the persistence-of-importance hypothesis, namely that tokens "
  f"important early remain important, which licenses static budget selection; TOVA "
  f"({C['oren2024tova']}) frames the same fixed-budget idea by viewing a decoder as a "
  "bounded multi-state RNN whose state size is the cache budget. FastGen "
  f"({C['ge2024fastgen']}) profiles each attention head and assigns it a tailored "
  "policy, retaining local context for local heads and special tokens for "
  f"special-token heads, while CAKE ({C['qin2025cake']}) allocates the eviction "
  "budget across layers according to their measured preferences. A complementary line "
  "exploits the observation that only certain retrieval heads need the full context: "
  f"DuoAttention ({C['xiao2024duo']}) keeps a full cache for retrieval heads and a "
  "streaming cache for the rest. Related work exploits contextual sparsity to skip "
  f"loading large parts of the cache ({C['liu2023dejavu']}), prunes parameters and "
  f"their cached vectors in one shot ({C['frantar2023sparsegpt']}), and selectively "
  f"fetches only high-score entries to save bandwidth ({C['ribar2024sparq']}; "
  f"{C['yang2024doublesparsity']}). Natively trainable sparse-attention architectures "
  f"such as NSA ({C['yuan2025nsa']}) push this further by learning a hardware-aligned "
  "sparse pattern during pre-training rather than imposing it post hoc.")
P("A second axis concerns how a fixed global budget is distributed rather than which "
  "tokens are scored. Uniform per-layer, per-head allocation is suboptimal because "
  f"attention patterns differ across the network. Ada-KV ({C['feng2024adakv']}) "
  "derives a head-wise adaptive allocation from a bound on the eviction-induced "
  f"attention error, PyramidKV ({C['cai2024pyramidkv']}) allocates more budget to "
  "lower layers following the observed pyramidal funnelling of information, and "
  f"LAVa ({C['shen2025lava']}) jointly sets layer and head budgets by minimising "
  "residual-stream information loss. These methods report near-lossless quality at "
  f"10-15 percent cache retention. Query-aware selection is complementary: Quest "
  f"({C['tang2024quest']}) estimates page criticality from the current query and "
  f"loads only the top pages, and SAGE-KV ({C['wang2025sagekv']}) performs a one-shot "
  "token- and head-level selection after prefill. Because all of these rest on a "
  "stability-of-importance assumption that can fail, recent work explicitly bounds "
  f"the worst-case risk of mis-eviction ({C['feng2025defensivekv']}). Where exact "
  f"recall is required, LESS ({C['dong2024less']}) augments an eviction cache with a "
  "small constant-size recurrent state so that discarded tokens remain partially "
  "queryable.")
P("A recurring refinement concerns the scoring signal itself. Pure attention-weight "
  "scores ignore the magnitude of the value vectors and the token's actual "
  f"contribution to the attention output; value-aware ({C['guo2024vatp']}) and "
  f"output-error-aware ({C['goel2025caote']}) criteria correct this, and NACL "
  f"({C['chen2024nacl']}) mixes proxy-token statistics with randomised eviction to "
  f"reduce attention bias. Keyformer ({C['adnan2024keyformer']}) and KeyDiff "
  f"({C['park2025keydiff']}) select a compact key set, the latter from key geometry "
  f"alone so it remains FlashAttention-compatible. RazorAttention "
  f"({C['tang2024razorattention']}) keeps a full cache only for retrieval heads and a "
  "compensation token elsewhere, mirroring the head-specialisation idea of "
  f"DuoAttention. Two-stage schemes such as RocketKV ({C['behnam2025rocketkv']}) "
  "combine coarse permanent eviction with fine-grained top-k sparse attention to "
  "reach very high compression. These refinements consistently improve the "
  "accuracy-at-budget trade-off over heavy-hitter baselines. What is selected, then, "
  "matters as much as how much: the eviction signal governs quality, not the budget "
  "alone. Work through the first half "
  f"of 2026 continues this trajectory: ReST-KV ({C['an2026restkv']}) adds layer-wise "
  f"output reconstruction with spatial-temporal smoothing, CapKV ({C['yang2026capkv']}) "
  "recasts eviction as an information-bottleneck objective that unifies prior "
  f"heuristics, LookaheadKV ({C['ahn2026lookaheadkv']}) predicts future token utility "
  f"without explicit draft generation, and Crystal-KV ({C['wang2026crystalkv']}) "
  "specialises eviction to chain-of-thought reasoning by prioritising tokens that "
  "determine the final answer.")
H3("4.2.2 Rolling buffers and attention sinks")
P("Fixed-budget pruning ultimately fails for unbounded streams. StreamingLLM "
  f"({C['xiao2024streamingllm']}) shows that retaining a few initial tokens as "
  "attention sinks, which absorb a disproportionate share of the softmax mass and "
  "stabilise the denominator, together with a rolling window of recent tokens, "
  "supports stable generation over arbitrarily long sequences under a fixed memory "
  "budget. The same principle appears architecturally as sliding-window attention in "
  f"production models such as Mistral ({C['jiang2023mistral']}), which bounds the "
  "cache by construction. These cache-resident methods are distinct from prompt or "
  f"context compression (for example LLMLingua, {C['jiang2023llmlingua']}), which "
  "shortens the input text itself; the latter is complementary and outside our scope, "
  "although Section 9.2 returns to context curation in agentic settings.")
H3("4.2.3 Semantic and chunk-level retention")
P("Magnitude-based eviction can discard factually important but low-attention "
  f"tokens. Chunk- and cluster-level methods mitigate this: ChunkKV "
  f"({C['liu2025chunkkv']}) treats semantic chunks rather than isolated tokens as "
  f"the unit of compression, ClusterKV ({C['liu2024clusterkv']}) recalls tokens at "
  f"the granularity of semantic clusters, and KVzip ({C['kim2025kvzip']}) scores "
  "entries by their ability to reconstruct the original context, yielding "
  "query-agnostic compression reusable across queries.")
H3("4.2.4 Block-wise eviction and aligned memory")
P("Evicting individual tokens fragments memory and forces unaligned fetches. "
  f"Block-wise schemes such as KV-Compress ({C['rehg2024kvcompress']}) and "
  f"PyramidInfer ({C['yang2024pyramidinfer']}) operate on aligned blocks or "
  "layer-wise budgets, preserving contiguity so that compression translates into "
  f"realised throughput. Dynamic sparse-attention kernels such as MInference "
  f"({C['jiang2024minference']}), nearest-neighbour retrieval over cached keys "
  f"({C['liu2024retrievalattention']}), and block-distributed attention "
  f"({C['acharya2024star']}) similarly avoid transferring low-utility blocks. "
  f"Position-persistent selection across layers, as in TidalDecode "
  f"({C['yang2024tidaldecode']}), reduces the overhead of repeatedly choosing which "
  "tokens to attend to.")

H2("4.3 Structural compaction: merging, low-rank projection, and learned compression")
H3("4.3.1 Token merging and pooling")
P("Whereas eviction discards information irreversibly, merging fuses correlated "
  f"representations. Token merging ({C['bolya2023tome']}), from vision transformers, "
  "applies bipartite matching to combine similar tokens; adapted to attention caches, "
  "it approximates the fixed-size state of recurrent models, compressing the sequence "
  "axis without deletion.")
H3("4.3.2 Cross-layer sharing and depth-wise merging")
P("Adjacent middle-to-deep layers produce highly similar key and value tensors, "
  f"creating vertical redundancy. Cross-layer attention ({C['brandon2024cla']}) and "
  f"systematic cross-layer KV sharing ({C['wu2024systematic']}) let layers reuse "
  f"caches from neighbours, while the layer-condensed cache ({C['wu2024crosslayer']}) "
  f"computes and stores KV for only a subset of layers. MiniCache "
  f"({C['liu2024minicache']}) merges KV states across depth by interpolating their "
  "directions while preserving magnitude, effectively reducing the L factor in the "
  "footprint equation.")
H3("4.3.3 Low-rank cache projection")
P("Eviction and merging act on the token (sequence) axis; an orthogonal family "
  "compresses the hidden-dimension axis by exploiting the low-rank structure of the "
  f"key and value tensors. Palu ({C['chang2024palu']}) decomposes the key and value "
  "projections into low-rank factors, caches the small intermediate states, and "
  f"reconstructs the tensors on the fly, reporting over 90 percent cache reduction; "
  f"Eigen Attention ({C['saxena2024eigen']}) performs attention in a low-rank "
  f"subspace, and ASVD ({C['yuan2023asvd']}) applies activation-aware SVD that "
  "absorbs outliers into the transformed weights before truncation. Because a fixed "
  f"rank is suboptimal across layers, LoRC ({C['zhang2024lorc']}) compresses "
  f"progressively with layer-wise sensitivity, MatryoshkaKV ({C['lin2024matryoshkakv']}) "
  "tunes trainable orthogonal projections searchable at multiple ranks, and EliteKV "
  f"({C['zhou2025elitekv']}) jointly selects RoPE frequencies and a low-rank "
  "projection. These methods are essentially a post-hoc, training-light route to the "
  f"latent compression that MLA (Section 5.2) builds in; indeed the same SVD "
  f"machinery underlies head-count reduction ({C['yu2024kvheads']}). The low "
  f"intrinsic dimensionality of keys is also exploited for sparse selection: Loki "
  f"({C['singhania2024loki']}) ranks tokens in a low-dimensional key space, and "
  f"Squeezed Attention ({C['hooper2024squeezed']}) clusters the keys of a fixed "
  "context offline and compares queries against centroids at run time. A consistent "
  "empirical caveat is that keys are more low-rank than values, so symmetric "
  "decomposition is suboptimal, and at matched storage, quantization often dominates "
  f"pure rank reduction ({C['salfati2026quantrank']}), which motivates the "
  "low-rank-plus-quantization hybrids of Section 4.1. Recent (2026) work sharpens "
  f"both the analysis and the method: KV-CoRE ({C['chen2026kvcore']}) benchmarks the "
  f"data-dependent low-rank compressibility of caches across models and languages, "
  f"factored keys ({C['yao2026factoredkeys']}) exploit that selection needs far fewer "
  "dimensions than value transfer to shrink only the key cache, and StiefAttention "
  f"({C['benfenati2026stief']}) learns orthonormal projections by directly minimising "
  "decoder-output reconstruction error rather than an SVD proxy.")
H3("4.3.4 Learned and trainable compression")
P("The methods above are training-free or training-light; a further family trains "
  "the model to compress its own cache. Dynamic Memory Compression "
  f"({C['nawrot2024dmc']}) retrofits a pre-trained model through brief continued "
  "pre-training so that each head learns its own online merge ratio, reaching 4x "
  f"cache compression that outperforms up-trained GQA and eviction. Activation Beacon "
  f"({C['zhang2024beacon']}) adds a compression module that progressively condenses "
  f"key and value activations, and KV-Distill ({C['chari2025kvdistill']}) distills "
  f"long caches into short, query-independent representations. For reasoning models, "
  f"whose chains of thought generate very long caches, redundancy-aware compression "
  f"({C['cai2025rkv']}) and delayed-eviction sparsification ({C['lancucki2025dms']}) "
  "preserve accuracy at high ratios, and task-adaptive budgets "
  f"({C['zhou2024dynamickv']}) and bounded-memory recurrent compressors "
  f"({C['karami2025trellis']}) round out the space. The cost is a training step, "
  "which buys higher compression at fixed quality than purely post-hoc methods.")

H2("4.4 Modality-aware compression")
P("Although this survey centres on text, the cache bottleneck is most acute in "
  "vision-language models, where each image expands into thousands of tokens, and "
  "the text methods above transfer only imperfectly because attention heads attend "
  f"unevenly across modalities. VL-Cache ({C['tu2024vlcache']}) allocates a "
  "sparsity-aware, layer-adaptive budget and a modality-aware scoring policy, "
  f"retaining roughly ten percent of the cache at full accuracy; MadaKV "
  f"({C['li2025madakv']}) senses per-head modality preference during eviction; and "
  f"AirCache ({C['huang2025aircache']}) exploits inter-modal relevance to drop "
  f"redundant visual tokens, while for visual autoregressive generation ScaleKV "
  f"({C['li2025scalekv']}) allocates cache by scale-specific attention behaviour, and "
  f"for streaming video, HERMES ({C['zhang2026hermes']}) treats the cache as a "
  "hierarchical memory for real-time understanding. We "
  "include these as evidence that the four-layer "
  "taxonomy generalises beyond text, while noting that a full multimodal treatment "
  "is beyond our scope.")

# =====================================================================
# 5. ARCHITECTURE
# =====================================================================
H1("5. Architectural Paradigm Shifts")

H2("5.1 Head-sharing attention")
H3("5.1.1 Multi-query attention")
P("Whereas algorithmic compression reduces the cost of an existing cache, "
  "architectural change bounds the cache by construction. In standard multi-head "
  "attention, each of N query heads has its own key and value projections, so a layer "
  "with 32 heads caches 32 distinct KV tensors. Multi-query attention "
  f"({C['shazeer2019mqa']}) requires all query heads to share a single key and value "
  "projection, reducing the per-layer KV footprint by the head count. The cost is a "
  "small quality reduction: the original reports faster decoding with some quality "
  "loss, later attributed to reduced key-value subspace diversity, most visible on "
  f"precise retrieval and reasoning ({C['shazeer2019mqa']}; {C['ainslie2023gqa']}).")
H3("5.1.2 Grouped-query attention")
P("Grouped-query attention interpolates between the two extremes by partitioning the "
  f"query heads into G groups that each share one key-value projection "
  f"({C['ainslie2023gqa']}). With 32 query heads and G = 8, the layer maintains eight "
  "key and eight value projections, a fourfold reduction relative to 32-way multi-head "
  "attention, while retaining most of its quality; larger head counts yield "
  "correspondingly larger reductions (for example 64 query heads with eight groups "
  "give an eightfold reduction, as in Llama-2-70B). Grouped-query attention is now "
  f"standard in industry-scale open models such as Mistral ({C['jiang2023mistral']}) "
  "and Llama, and conversion recipes allow existing multi-head checkpoints to be "
  f"uptrained into it cheaply ({C['ainslie2023gqa']}).")

H2("5.2 Low-rank latent attention")
H3("5.2.1 Multi-head latent attention")
P("Larger context windows motivated stronger compression than head sharing alone. "
  f"Multi-head latent attention, introduced in DeepSeek-V2 ({C['deepseek2024mla']}), "
  "down-projects the context into a low-rank latent vector that, with a small "
  "decoupled rotary key component, is what is cached. During decoding the "
  "up-projection matrices are absorbed into the query and output projections, so the "
  "explicit content key and value tensors are never reconstructed (the decoupled "
  "rotary key component is retained explicitly); "
  "this absorption is what makes the method bandwidth-efficient, decoupling memory "
  "cost from compute. Compatibility with rotary positional embeddings "
  f"({C['su2024rope']}) requires a dedicated pathway alongside the latent payload to "
  "preserve relative position.")
H3("5.2.2 Post-training conversion")
P("Pre-training a model from scratch with a latent architecture is expensive, so "
  "post-training conversion methods retrofit deployed multi-head models. These "
  "decompose the projection matrices by singular value decomposition and map the "
  "dominant components onto a low-rank structure; truncation of significant singular "
  "values can degrade reasoning, which is corrected by fine-tuning the up- and "
  f"down-projections on calibration data ({C['meng2025transmla']}; {C['ji2025mha2mla']}). "
  "MHA2MLA, for example, removes RoPE from low-contribution dimensions and applies a "
  "joint SVD of keys and values, recovering quality with only 0.3-0.6 percent of the "
  "original data while reducing the Llama-2-7B cache by over 90 percent.")

H2("5.3 Non-transformer and hybrid architectures")
H3("5.3.1 State-space models")
P("State-space models depart from attention by maintaining a fixed-size recurrent "
  f"hidden state updated token by token ({C['gu2024mamba']}). Because the state size "
  "is independent of sequence length, memory is O(1) in the context length, removing "
  "the KV cache entirely. The cost is an information bottleneck: a fixed state cannot "
  "losslessly represent arbitrarily long inputs, and selective state mechanisms "
  f"({C['gu2024mamba']}; {C['daogu2024mamba2']}) and recurrent linear attention "
  f"variants such as RWKV ({C['peng2023rwkv']}) and retentive networks "
  f"({C['sun2023retnet']}) trade exact recall for bounded memory. The dominant recent "
  f"line is gated linear attention: GLA ({C['yang2024gla']}) adds a data-dependent gate "
  f"with hardware-efficient chunked training, and Gated DeltaNet "
  f"({C['yang2025gateddeltanet']}) combines gating with the delta update rule to "
  "improve associative recall, the classic weakness of fixed-state models on exact "
  "retrieval.")
H3("5.3.2 Hybrid topologies")
P("Hybrid models combine the unbounded recall of attention with the constant memory "
  f"of recurrence. Jamba ({C['lieber2024jamba']}) interleaves Mamba and attention "
  "layers so that most of the depth runs in constant memory while a few attention "
  "layers retain exact local KV caches for precise retrieval. You-only-cache-once "
  f"({C['sun2024yoco']}) restructures the decoder so that a single global cache "
  f"serves all cross-attention layers, Samba ({C['ren2024samba']}) interleaves Mamba "
  "with sliding-window attention so that only the window retains an explicit cache, "
  f"and Infini-attention ({C['munkhdalai2024infini']}) augments local attention with a "
  "compressive memory for bounded-memory infinite context.")

# =====================================================================
# 6. SYSTEM-LEVEL
# =====================================================================
H1("6. System-Level Memory Management")

H2("6.1 Virtual memory and paged attention")
P("Architectural choices set the cache size, but realised performance also depends "
  "on how that cache is allocated at run time. Legacy engines pre-allocated a "
  "contiguous block sized to the maximum sequence length, which is wasteful because "
  "output lengths vary widely; sequences "
  "that finish early leave fragmented gaps, producing internal and external "
  "fragmentation and premature out-of-memory failures even when memory remains free "
  f"({C['kwon2023paged']}; {C['yu2022orca']}).")
P("PagedAttention, introduced with vLLM, applies operating-system virtual memory to "
  f"the cache ({C['kwon2023paged']}). The KV cache is divided into fixed-size blocks "
  "mapped through page tables, so logically contiguous token sequences occupy "
  "physically non-contiguous blocks allocated on demand. This eliminates external "
  "fragmentation, bounds internal fragmentation to one block, and raises memory "
  "utilisation, enabling substantially larger batches on the same hardware.")
P("Page tables also enable sharing. When concurrent requests share a system prompt "
  "or long prefix, the common prefix is computed once and its blocks are shared "
  f"through a radix-tree structure, as generalised by RadixAttention in SGLang "
  f"({C['zheng2024sglang']}) and prefix-aware kernels such as ChunkAttention "
  f"({C['ye2024chunkattention']}). Prefix reuse across turns and requests is further "
  f"exploited by CachedAttention ({C['gao2024cachedattention']}) and, for "
  f"retrieval-augmented workloads, by KVLink ({C['yang2025kvlink']}), which "
  "pre-computes and reuses the caches of individual documents. The same paging "
  f"substrate supports concurrent low-rank adapters in S-LoRA ({C['sheng2024slora']}), "
  f"building on memory-efficient quantized fine-tuning ({C['dettmers2023qlora']}), and "
  f"the FlashInfer engine ({C['ye2025flashinfer']}) provides block-sparse kernels that "
  "make these layouts efficient.")
P("Scheduling determines how the paged cache is filled over time. Iteration-level "
  f"continuous batching ({C['yu2022orca']}) admits and retires requests at token "
  f"granularity to keep the cache busy, and chunked prefill ({C['agrawal2024sarathi']}) "
  "splits long prompts into compute-balanced chunks interleaved with ongoing decodes, "
  "trading a small prefill delay for stall-free, low-jitter generation. Real-world "
  f"trace studies ({C['wang2025wild']}) show that cache-reuse opportunities are highly "
  "skewed and predictable per request category, which informs eviction and admission "
  "policy. Agentic and multi-turn workloads add structure that generic policies miss: "
  f"KVShare ({C['yang2025kvshare']}) reuses caches across similar (not identical) "
  f"requests with selective recomputation, and KVFlow ({C['pan2025kvflow']}) schedules "
  "prefix eviction from an agent execution graph so that caches are retained until "
  "their next predicted use.")

H2("6.2 Multi-tenant sharing and KV cache security")
P("Prefix sharing improves efficiency but weakens tenant isolation, and a growing "
  "body of work shows that shared caches constitute an exploitable side channel. "
  f"Because a cache hit on a shared prefix is faster than a miss, an adversary who "
  "probes response times can infer whether a prefix is cached and reconstruct other "
  f"users' prompts token by token. PROMPTPEEK ({C['wu2025promptpeek']}) demonstrates "
  "prompt reconstruction against multi-tenant serving frameworks; timing "
  f"side-channel attacks on KV and semantic caches ({C['song2024earlybird']}), "
  f"audits of deployed APIs ({C['gu2025auditing']}), and input-stealing timing "
  f"attacks ({C['zheng2024inputsnatch']}) confirm the leakage is "
  f"realistic across commercial providers. Direct reconstruction from the cache "
  f"itself has also been shown ({C['luo2025shadow']}). Proposed mitigations include "
  f"user-boundary cache partitioning ({C['pang2024partition']}), selective and "
  f"sensitivity-aware sharing ({C['chu2025safekv']}), and reversible obfuscation of "
  f"cache contents ({C['luo2025shadow']}), all of which trade some sharing benefit "
  "for provable isolation. The threat surface continues to widen in 2026: "
  f"reinforcement-learned attacks reconstruct prompts far more cheaply than earlier "
  f"work suggested ({C['wang2026optileak']}), and the KV cache itself becomes a lever "
  f"for latency denial-of-service that exhausts the global cache to induce "
  f"head-of-line blocking ({C['wang2026latencydos']}). "
  "Table 2 organises the reported threats and mitigations. The reported threats fall "
  "into five types: timing side channels, prefix-cache membership inference, prompt "
  "reconstruction, direct KV inversion, and cache-policy leakage (where a "
  "content-dependent eviction or sharing decision is itself observable); Section 9.4 "
  "maps these against the mitigation trade-offs of per-tenant isolation, selective "
  "sharing, obfuscation or encryption, and constant-time serving. "
  "We treat security as a first-class design axis rather than an afterthought, since "
  "it directly constrains how aggressively prefix sharing can be deployed and, as "
  "Section 9.4 notes, interacts with compression because eviction bias can itself "
  "become an observable signal.")

make_table(
    headers=["Threat", "Mechanism", "What leaks", "Reported mitigation"],
    rows=[
        ["Prompt reconstruction (PROMPTPEEK)", "Probing shared-prefix cache hits token by token", "Other users' prompts", "User-boundary partitioning; selective sharing"],
        ["Timing side channel", "Cache-hit vs miss latency on KV / semantic cache", "System and peer prompts", "Constant-time / isolated serving"],
        ["API-level cache audit", "Statistical timing audit of public APIs", "Global cache sharing, model details", "Per-user caches; disclosure"],
        ["Direct cache inversion", "Reconstruction from cached KV contents", "Input text", "Reversible cache obfuscation (KV-Cloak)"],
    ],
    caption="Table 2. Reported KV cache security threats in multi-tenant serving and their mitigations "
            "(Wu et al. 2025; Song et al. 2024; Gu et al. 2025; Luo et al. 2025; Pang et al. 2024; Chu et al. 2025). "
            "Takeaway: the same prefix sharing that drives efficiency is the attack surface, and every "
            "known mitigation trades some of that efficiency back for isolation.",
    widths=[1.7, 2.2, 1.5, 1.9],
)

H2("6.3 Tiered offloading and latency hiding")
P("Local high-bandwidth memory is finite, typically tens of gigabytes per "
  "accelerator, so orchestration frameworks build a tiered hierarchy. When "
  f"high-bandwidth memory is exhausted, FlexGen ({C['sheng2023flexgen']}) and "
  f"related systems offload cached tensors over PCIe to host DRAM and then to NVMe "
  f"storage, and LLM-in-a-flash ({C['alizadeh2024flash']}) streams parameters from "
  f"flash. KVCache-centric disaggregation, as in Mooncake ({C['qin2025mooncake']}), "
  "and statistical multiplexing across a cluster "
  f"({C['li2023alpaserve']}; {C['aminabadi2022deepspeed']}; {C['holmes2024fastgen']}) "
  "extend effective capacity further. The penalty is retrieval latency that is "
  "orders of magnitude higher than local memory, which must be hidden. InfiniGen "
  f"({C['lee2024infinigen']}) speculates which cache entries the next layer will "
  f"need and prefetches only those, and speculative decoding ({C['leviathan2023spec']}), "
  "in which a small draft model proposes tokens that the target model verifies in "
  "parallel, can be overlapped with asynchronous cache prefetching so that I/O and "
  f"compute proceed concurrently; self-drafting variants such as Medusa "
  f"({C['cai2024medusa']}) and EAGLE ({C['li2024eagle']}) embed the draft heads in "
  "the model and change the cache-access pattern accordingly. These techniques "
  "convert a hard capacity limit into a managed latency-throughput trade-off.")

H2("6.4 Cross-request KV transport and reuse")
P("The cache is increasingly a first-class object that outlives a single request "
  "and moves across the memory hierarchy and the network. Reusing a context's cache "
  "across requests avoids recomputing its prefill, but fetching multi-gigabyte "
  f"tensors over the network can itself dominate latency. CacheGen "
  f"({C['liu2024cachegen']}) encodes the cache into a compact, bandwidth-adaptive "
  f"bitstream for fast loading; CacheBlend ({C['yao2024cacheblend']}) enables reuse "
  "of non-prefix chunks, as in retrieval-augmented generation, by selectively "
  f"recomputing a small subset of cross-attention tokens; and LMCache "
  f"({C['cheng2025lmcache']}) provides an open KV layer that offloads and shares "
  "caches across engines and storage tiers. System designs organise this lifecycle: "
  f"elastic memory pools ({C['hu2024memserve']}), hierarchical context caches "
  f"({C['xie2025strata']}), fault-tolerant cache streaming ({C['strati2024dejavu']}), "
  f"and, for multi-agent workflows, online cross-context cache communication that "
  f"realigns offsets across diverging prefixes ({C['ye2025kvcomm']}). This transport "
  "layer interacts directly with compression, since a smaller cache is cheaper to "
  "store and move, and with the security concerns of Section 6.2, since a shared, "
  "transported cache widens the attack surface.")
P("A complementary structural choice is to physically separate the two inference "
  "regimes. Because prefill is compute-bound and decoding memory-bound (Section 3.2), "
  f"co-locating them causes interference; prefill-decode disaggregation assigns each "
  f"phase to different devices ({C['zhong2024distserve']}; {C['hu2024tetriinfer']}), "
  "eliminating interference and letting each phase be provisioned and parallelised "
  "independently, at the cost of transferring the KV cache between phases over the "
  "interconnect. This makes the cache itself a first-class object of cluster design, "
  "and KVCache-centric disaggregation such as Mooncake organises the entire serving "
  f"system around it ({C['qin2025mooncake']}). Through 2026 the emphasis shifts to "
  f"adaptivity and cost: fine-grained, SLO-aware cache reconfiguration that decides "
  f"per-layer placement at runtime ({C['ma2026orbitflow']}), disaggregation tuned for "
  f"multi-round and agentic workloads ({C['he2026ampd']}), and energy-aware placement "
  f"with dynamic voltage-frequency scaling that cuts serving energy by up to 39-48 "
  f"percent ({C['basit2026dualscale']}).")

# =====================================================================
# 7. HARDWARE
# =====================================================================
H1("7. Hardware-Accelerated Inference")

H2("7.1 Memory-aware kernels and fusion")
P("Below the system layer, the efficiency of the attention computation itself "
  f"depends on the kernel. The original FlashAttention ({C['dao2022flashattention']}) "
  "tiles attention to avoid "
  "materialising the full score matrix and minimises global memory reads, and "
  f"FlashAttention-2 ({C['dao2023flashattention2']}) improves work partitioning. "
  "These were optimised for prefill; during decoding the query length is one, which "
  "leaves most streaming multiprocessors idle. Decoding-optimised kernels such as "
  f"FlashDecoding++ ({C['hong2024flashdecoding']}) and the customizable FlashInfer "
  f"engine ({C['ye2025flashinfer']}) partition the historical sequence dimension "
  "across all multiprocessors, compute partial attention per block, and combine the "
  f"partials with a numerically stable reduction, restoring high utilisation; "
  f"FlashAttention-3 ({C['shah2024flashattention3']}) further exploits asynchronous, "
  "low-precision tensor-core pipelines on recent hardware.")
P("Compression methods add their own friction, because dense contiguous kernels "
  "assume uniform-precision, regularly laid-out tensors. Computing on a quantized or "
  "sparse cache requires fetching compressed data, dequantizing, and only then "
  "performing the dot product; done naively, the extra memory traffic erases the "
  "benefit of compression. Kernel fusion, using compiler toolchains or hand-written "
  "kernels, merges dequantization and any sparse gather into the same kernel as the "
  "attention product, so compressed data is fetched once and processed while "
  f"resident in registers ({C['kwon2023paged']}; {C['ye2025flashinfer']}). Such "
  "fusion is a prerequisite for realising the theoretical gains of aggressive "
  "compression in production.")

H2("7.2 Emerging silicon: processing-in-memory and dedicated accelerators")
P("Kernel and allocator optimisations remain bounded by the von Neumann separation "
  "of compute and memory. Processing-in-memory (PIM) and compute-in-memory designs "
  "embed attention logic within or beside the memory arrays, so that the bandwidth-"
  "heavy, low-intensity attention GEMV executes locally and only reduced results "
  f"cross the interconnect. NeuPIMs ({C['heo2024neupims']}) and IANUS "
  f"({C['seo2024ianus']}) pair a compute-oriented NPU with GEMV-optimised PIM, "
  f"ReTransformer ({C['yang2020retransformer']}) realises attention on ReRAM, "
  f"AttenPIM ({C['chen2025attenpim']}) provides dual-mode per-bank GEMV units tailored "
  f"to the two attention products, PAISE ({C['lee2025paise']}) schedules which "
  "operations to offload to PIM, and "
  f"commercial HBM-PIM and CXL-based near-memory solutions report multi-fold "
  f"throughput and energy gains on transformer inference ({C['kim2024samsung']}); "
  f"a broader treatment appears in the compute-in-memory survey of "
  f"{C['wolters2024cim']}. Domain-specific accelerators take a complementary route, "
  "replacing dense tensor blocks with parallel sparse-lookup and pointer-chasing "
  "engines suited to eviction and merging, and reconfigurable FPGA fabrics support "
  "algorithm-hardware co-design of quantized long-context inference, as in AccLLM "
  f"({C['liang2025accllm']}). Hardware-software co-design of this kind is widely "
  "argued to be a key long-term route past the memory wall, although its practical "
  "impact will depend on manufacturability and on integration with the software "
  "stack.")

# =====================================================================
# 8. COMPARATIVE SYNTHESIS
# =====================================================================
H1("8. Comparative Synthesis and Strategic Taxonomy")

H2("8.1 A taxonomy matrix of representative methods")
P("The diversity of methods motivates a unified comparison. Table 3 summarises the "
  "principal families along the axes defined in Section 2: representative methods, "
  "mechanism, typical memory reduction, accuracy impact, deployment prerequisite, "
  "and the hardware bottleneck primarily addressed. The figures are indicative "
  "ranges drawn from the cited works and depend strongly on model, task, and budget; "
  "they are intended for architectural selection rather than as precise benchmarks.")

make_table(
    headers=["Family", "Representative methods", "Mechanism", "Typical reduction", "Accuracy impact", "Prerequisite", "Bottleneck"],
    rows=[
        ["Quantization", "KIVI, KVQuant, GEAR, Coupled Quant.", "Lower bit width with asymmetric scaling", "2-4x (to ~8x at <4-bit)", "Low (<4-bit needs calibration)", "Training-free / light calibration", "Capacity, bandwidth"],
        ["Eviction /\nsparsity", "H2O, SnapKV, Scissorhands, StreamingLLM", "Retain heavy hitters + recent / sink tokens", "4-8x and beyond", "Task-dependent; hurts long-range recall", "Training-free", "Capacity, bandwidth"],
        ["Merging /\ncross-layer", "ToMe, MiniCache, CLA, LCKV", "Fuse similar tokens or share across layers", "2-5x", "Low to moderate", "Training-free or light tuning", "Capacity (L factor)"],
        ["Architecture", "MQA, GQA, MLA", "Share or low-rank-project KV heads", "4x to >8x", "Near-zero (GQA, MLA)", "Pre-training or conversion", "Capacity, bandwidth"],
        ["Non-transformer", "Mamba, RWKV, RetNet, Jamba", "Fixed-size recurrent / hybrid state", "O(1) memory", "Recall loss; hybrids recover it", "Pre-training", "Capacity (eliminates cache)"],
        ["System", "PagedAttention, RadixAttention, FlexGen", "Paging, prefix sharing, tiered offload", "Higher utilisation; virtually unbounded", "Lossless", "Engine integration", "Fragmentation, capacity"],
        ["Hardware", "FlashDecoding++, NeuPIMs, PIM/FPGA", "Decode kernels, in-memory compute", "Bandwidth / energy gains", "Lossless", "Specialised hardware", "Bandwidth, von Neumann"],
    ],
    caption="Table 3. Taxonomy of KV cache optimisation families. Reduction figures are indicative ranges "
            "from the cited literature. Takeaway: system and hardware methods are exact (they change how "
            "the cache is stored or computed, not its contents) and architectural methods are near-lossless "
            "but require pre-training, conversion, special kernels, or hardware, whereas algorithmic methods "
            "are training-free but trade accuracy for higher compression; the column to optimise is set by "
            "the deployment's hardware bottleneck.",
    widths=[0.9, 1.5, 1.5, 1.0, 1.2, 1.1, 0.9],
)

P("To complement the qualitative families, Table 4 lists representative methods with "
  "the headline results reported by their authors. Because settings differ across "
  "papers (model, context length, budget, and task), the figures are not directly "
  "comparable and are reproduced only to indicate the order of magnitude of the "
  "achievable trade-offs; the absence of a common evaluation protocol is itself an "
  "open problem discussed in Section 9.3.")

make_table(
    headers=["Method", "Type", "Reported setting", "Reported result", "Ev."],
    rows=[
        ["MiniCache", "Cross-layer merge", "LLaMA-2-7B, 4-bit, ShareGPT", "up to 5.0x compression, ~5x throughput, near-lossless", "[PR]"],
        ["GEAR", "Quant + low-rank + sparse", "4-bit KV", "2.29x peak-memory and 2.38x throughput, near-lossless", "[PP]"],
        ["PyramidInfer", "Layer-wise eviction", "throughput benchmark", ">54% KV memory cut, 2.2x throughput", "[PR]"],
        ["ClusterKV", "Semantic-cluster recall", "32K context, 1-2K budget", "~2x faster latency, ~2.5x throughput, negligible loss", "[PR]"],
        ["KVzip", "Context-reconstruction eviction", "up to 170K context", "3-4x cache cut, ~2x decode speedup, negligible loss", "[PP]"],
        ["Coupled Quant.", "Inter-channel quantization", "low-bit KV", "model quality preserved down to ~1 bit/channel", "[PR]"],
        ["InfiniGen", "Speculative offload prefetch", "offloading-based serving", "up to 3.0x over prior KV management", "[PR]"],
        ["PyramidKV", "Layer-adaptive budget", "LongBench", "full-cache quality at ~12% retention", "[PP]"],
        ["Quest", "Query-aware page selection", "long-dependency tasks", "up to 2.23x self-attention speedup, negligible loss", "[PR]"],
        ["QuaRot", "Rotation-based 4-bit", "LLaMA-2-70B, W4A4KV4", "<=0.47 perplexity loss, ~99% zero-shot retained", "[PR]"],
    ],
    caption="Table 4. Representative methods and author-reported results, with evidence status "
            "([PR] peer-reviewed/accepted; [PP] preprint; full labels in Supplementary Table S2). Settings "
            "differ and the figures are not directly comparable (see Section 9.3). Takeaway: headline gains "
            "are large across the board (2-5x compression or throughput at near-lossless quality), but "
            "because each is measured differently, and several rest on preprints, they cannot be ranked, "
            "which is exactly the gap MBE closes.",
    widths=[1.0, 1.5, 1.6, 2.4, 0.4],
)

P("Table 5 collates a frequently reported operating point, accuracy retention at a "
  "stated KV budget on LongBench-style long-context tasks, across eviction, merging, "
  "low-rank, and learned methods. It is assembled from the cited papers and remains "
  "subject to the comparability caveat of Section 9.3 (models and task subsets "
  "differ); it is included because the budget-versus-retention framing is the axis "
  "the field implicitly converges on, and it is precisely this axis that the MBE "
  "protocol of Section 10 standardises so that such a table can be produced under "
  "controlled conditions.")

make_table(
    headers=["Method", "Family", "Model / setting", "KV budget", "Reported retention", "Ev."],
    rows=[
        ["H2O", "heavy-hitter eviction", "OPT / LLaMA, long-context", "~20%", "near-full on summarisation", "[PR]"],
        ["PyramidKV", "layer-adaptive eviction", "LLaMA-3, LongBench", "12%", "matches full cache", "[PP]"],
        ["CAKE", "cascading eviction", "LongBench / NeedleBench", "3.2%", "maintains performance", "[PR]"],
        ["DynamicKV", "task-adaptive eviction", "Mistral-7B, LongBench", "1.7%", "~85% of full (NIAH at 0.9%)", "[PP]"],
        ["ChunkKV", "semantic-chunk", "LongBench", "matched ratio", "+8.7% over prior SOTA", "[PP]"],
        ["RocketKV", "two-stage eviction", "long-context, A100", "up to ~0.25%", "negligible loss (to ~400x)", "[PP]"],
        ["Palu", "low-rank projection", "LLaMA, perplexity", ">90% reduced", "lower PPL than quant-only", "[PP]"],
        ["DMC", "learned (retrofit)", "LLaMA-2 7-70B, H100", "25% (4x)", "preserves downstream, >GQA/H2O", "[PR]"],
        ["Activation Beacon", "learned compression", "128K, NIAH / doc", "12.5% (8x)", "comparable to uncompressed", "[PP]"],
        ["R-KV", "learned (reasoning)", "math reasoning", "10-16%", "~100-105% of full", "[PP]"],
    ],
    caption="Table 5. Author-reported accuracy retention at a stated KV budget, with evidence status "
            "([PR]/[PP]; full labels in Supplementary Table S2), collated from the cited works. Settings "
            "differ; not a controlled comparison (cf. the MBE protocol, Section 10). Takeaway: on "
            "self-reported best cases, most methods hold near-full accuracy down to roughly 10-25 percent "
            "of the cache, with the most aggressive points (a few percent) reported mainly by layer-adaptive "
            "and learned methods; these are claims to be confirmed under matched budgets, not a controlled "
            "ranking.",
    widths=[0.95, 1.3, 1.55, 0.8, 1.75, 0.4],
)

P("The pace and composition of this literature are themselves informative. Figure 3 "
  "plots the surveyed references by year and family: activity rises sharply through "
  "2024 and remains high into 2025-2026, and the security and agentic categories "
  "appear only in the most recent years, consistent with their status as emerging, "
  "under-surveyed concerns that this survey foregrounds.")
try:
    doc.add_picture("trends_figure.png", width=Inches(5.6))
    doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
    fc4 = doc.add_paragraph()
    r4 = fc4.add_run("Fig. 3. Surveyed references by publication year and method family "
                     "(approximate single-family assignment from the reference corpus). Takeaway: "
                     "the field expanded sharply in 2024 and stays active into 2025-2026, and the "
                     "security and agentic categories appear only in the latest years, marking them "
                     "as emerging and under-surveyed.")
    r4.bold = True; r4.font.size = Pt(9)
    fc4.alignment = WD_ALIGN_PARAGRAPH.CENTER
except Exception as e:
    print("Trends figure not embedded:", e)

H2("8.2 Co-design and algorithmic-mathematical interference")
P("Combining orthogonal techniques is increasingly common, but naive stacking can "
  "backfire. Eviction and quantization interfere: pruning old tokens shifts the "
  "attention distribution and creates new activation outliers beyond a fixed "
  f"quantization grid, degrading reasoning. Q-Hitter ({C['zhang2024qhitter']}) "
  "characterises this and co-designs a quantization-robust token oracle, showing the "
  f"scales and pruning schedule must be solved jointly. GEAR ({C['kang2024gear']}) "
  "likewise composes quantization, low-rank, and sparse terms so their errors are "
  "complementary. As a rough guide: quantization composes well with paging, "
  "offloading, and head-sharing (orthogonal to precision); quantization with "
  "aggressive eviction needs joint design to avoid outlier interference; and two lossy "
  "compressors of one kind (eviction plus merging) compound errors unless one is aware "
  "of the other. Memory reductions multiply only when methods are mutually aware.")

H2("8.3 Performance-accuracy Pareto frontiers")
P("Deployment decisions are best framed as a three-dimensional Pareto trade-off "
  "among memory reduction, accuracy preservation, and the latency overhead the "
  "compression itself introduces, illustrated in Figure 4 using the author-reported "
  "points of Table 5. Because those points come from different models, tasks, and "
  "settings, Figure 4 is an indicative envelope of self-reported best cases rather than "
  "a controlled frontier; producing the controlled version is precisely the purpose of "
  "the matched-budget protocol of Section 10. The "
  "accuracy axis is strongly task-dependent, but not in the direction sometimes "
  "assumed: multi-step reasoning, such as chain-of-thought arithmetic on GSM8K, is "
  "among the most sensitive workloads, because every intermediate step must remain "
  f"retrievable, and multi-document tasks such as those in LongBench "
  f"({C['bai2024longbench']}) and multi-instruction prompts ({C['chen2025pitfalls']}) "
  "degrade sharply once distant evidence is destroyed; simpler local tasks tolerate "
  "more aggressive budgets. The latency axis matters because some methods, for "
  "example bipartite token merging, trade a bandwidth bottleneck for a compute-bound "
  "one through expensive matching during decoding. The preferred operating point "
  "reduces high-bandwidth-memory pressure without adding per-token latency or "
  "sacrificing downstream task accuracy, and it must be configured per workload "
  "rather than chosen once globally.")
try:
    doc.add_picture("pareto_figure.png", width=Inches(4.6))
    doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
    fc2 = doc.add_paragraph()
    r2 = fc2.add_run("Fig. 4. Memory-accuracy frontier plotted from author-reported "
                     "points (Table 5). Settings differ across papers, so positions are "
                     "indicative, not a controlled comparison; the MBE harness (Section 10) "
                     "produces the controlled version. Takeaway: accuracy holds remarkably flat "
                     "until very aggressive budgets, where a sharp knee appears, and the position "
                     "of that knee is what the right method, and a matched-budget comparison, decides.")
    r2.bold = True
    r2.font.size = Pt(9)
    fc2.alignment = WD_ALIGN_PARAGRAPH.CENTER
except Exception as e:
    print("Pareto figure not embedded:", e)

# =====================================================================
# 9. OPEN CHALLENGES
# =====================================================================
H1("9. Open Challenges and Future Directions")

H2("9.1 Infinite-context serving")
P("Architectures now advertise million-token windows, but caching a million tokens "
  "in 16-bit precision can need hundreds of gigabytes even under grouped-query "
  "attention, exceeding one accelerator and straining a node, so the advertised "
  "window is rarely the deployable one. "
  f"Rolling-buffer methods such as StreamingLLM ({C['xiao2024streamingllm']}) and "
  f"compressive memories such as Infini-attention ({C['munkhdalai2024infini']}) keep "
  "memory bounded, and positional-extrapolation methods such as YaRN "
  f"({C['peng2024yarn']}), LongRoPE ({C['ding2024longrope']}), LM-Infinite "
  f"({C['han2024lminfinite']}), and the training-free InfLLM "
  f"({C['xiao2024infllm']}) extend the usable window. The unresolved problem is that "
  "fixed-size buffers forget everything beyond the window and hallucinate when "
  "queried about it; bounding memory while retaining access to arbitrarily distant "
  "facts, without re-accumulating tensors, remains open.")

H2("9.2 Degradation in long-horizon agentic loops")
P("Aggressive eviction fails worse in agentic settings, where models read tool "
  "outputs back into their own context. Such traces break ordinary heuristics two "
  "ways: the cache grows fast and unpredictably as external content is appended, and "
  "operationally critical tokens (a base instruction issued at the start) carry low "
  "running attention yet must never be discarded. At least three failure "
  "modes follow. First, instruction loss: as attention to an early constraint fades "
  "over thousands of tool calls, a naive manager evicts it and the agent violates its "
  "own rules. Second, evidence loss: distant retrieved facts needed for a late "
  "sub-goal are pruned before use. Third, distraction: unbounded accumulation of "
  "low-value observations dilutes attention and degrades reasoning even when nothing "
  "is evicted. Branched execution adds two more: stale or conflicting tool outputs "
  "that are never invalidated, and cache-retention mismatches when reasoning forks and "
  f"merges. SideQuest ({C['kariyappa2026sidequest']}) addresses the first two by "
  "reframing cache management as a model-driven auxiliary task in which the reasoning "
  "model itself judges token usefulness, and learned context-curation methods such as "
  f"MEM1 ({C['zhou2025mem1']}), ACON ({C['kang2025acon']}), and memory-as-action "
  f"({C['zhang2025memact']}) treat retention as a learned policy rather than a fixed "
  f"heuristic; reinforcement-learned memory managers such as Memory-R1 "
  f"({C['yan2025memoryr1']}) learn explicit add, update, and delete operations, and "
  f"the broader design space is surveyed by {C['zhang2024agentmemory']}. Evaluation is "
  f"itself immature: dedicated benchmarks ({C['hu2025memagentbench']}; {C['zhao2026amabench']}) "
  "show that current memory systems master none of accurate retrieval, test-time "
  "learning, long-range understanding, and selective forgetting simultaneously. A "
  "concrete agentic-memory benchmark should fix a long-horizon trace length and "
  "tool-call count, probe early-instruction retention after many intervening calls, "
  "test delayed retrieval of evidence introduced far earlier, and report a "
  "constraint-violation rate alongside task success, so that an agent that succeeds "
  "while silently dropping its instructions is not scored as correct. "
  f"Causal- and experience-graph memories ({C['zhang2026actmem']}; {C['ye2026memweaver']}) "
  "are the 2026 response, but they remain decoupled from the hardware-level cache they "
  "ultimately consume. "
  "These policies are evaluated on task accuracy, not on their interaction with "
  "contiguous, hardware-efficient layouts; reconciling learned retention with paged, "
  "block-aligned memory remains an open systems problem spanning this survey's four "
  "layers.")

H2("9.3 The benchmarking deficit")
P("Progress is hard to measure because standard benchmarks do not test what "
  "compression breaks. Multiple-choice and perplexity benchmarks probe knowledge "
  "stored in weights, not operation under a constrained KV memory during "
  f"generation. {C['chen2025pitfalls']} show empirically that compressed models can "
  "retain perplexity and pass standard benchmarks while failing multi-instruction "
  "following, and that specific instructions degrade far faster than others, with "
  "system-prompt leakage as a concrete failure. Needle-in-a-haystack retrieval is "
  f"now common but superficial; RULER ({C['hsieh2024ruler']}), HELMET "
  f"({C['yen2025helmet']}), L-Eval ({C['an2024leval']}), LV-Eval "
  f"({C['yuan2024lveval']}), LooGLE ({C['li2023loogle']}), the 100K-plus "
  f"Infinity-Bench ({C['zhang2024infinitebench']}), and NoLiMa "
  f"({C['modarressi2025nolima']}) demonstrate that models passing simple retrieval "
  "still fail multi-hop tracing, aggregation, and non-literal matching as length "
  f"grows. KV-cache-centric analyses such as SCBench ({C['li2025scbench']}) begin to "
  "close this gap on the task side. What remains missing is a reporting convention "
  "that makes results comparable: methods are evaluated at different budgets, models, "
  "and system metrics. Section 10 addresses this with Matched-Budget Evaluation, which "
  "fixes what to report and at which budgets, making the author-reported figures of "
  "Table 4 comparable.")

H2("9.4 Multi-tenant isolation and cache security")
P("Section 6.2 and Table 2 catalogue the demonstrated attacks; the open problem is a "
  "defence that keeps the efficiency motivating sharing. Current mitigations sit at "
  "the extremes: full per-tenant isolation removes the leak but forfeits prefix reuse, "
  "while selective, sensitivity-aware schemes recover most of the benefit only under "
  "assumptions about which prefixes are sensitive. What is needed is a principled, "
  "low-overhead isolation model with provable guarantees, built into the paging and "
  "scheduling layers rather than bolted on. Compression sharpens the problem: a "
  "content-dependent eviction policy can itself become an observable signal, so "
  "security and compression must be co-designed.")

# =====================================================================
# 10. MBE PROTOCOL
# =====================================================================
H1("10. Matched-Budget Evaluation: A Standardised Reporting Protocol")
P("Section 9.3 argued that the central obstacle to measurable progress is not a "
  "shortage of methods but the absence of a common reporting convention: published "
  "results use different models, budgets, tasks, and system metrics, so the headline "
  "numbers of Table 4 cannot be placed on a single axis. This section specifies "
  "Matched-Budget Evaluation (MBE), a lightweight protocol that prescribes what a KV "
  "cache compression method should report and under which fixed conditions. MBE is "
  "deliberately not a new benchmark; it is a reporting layer that consumes existing "
  f"task suites such as LongBench ({C['bai2024longbench']}), RULER "
  f"({C['hsieh2024ruler']}), and the KV-cache-centric SCBench ({C['li2025scbench']}), "
  "and fixes the axes along which their results are compared. The matched-budget idea "
  "is not itself new: fixed-budget reporting is implicit in much of the eviction "
  "literature, SCBench already evaluates methods through a KV-cache lens, and open "
  f"harnesses such as KVPress ({C['nvidia2024kvpress']}) benchmark methods at matched "
  "compression ratios. MBE's narrower contribution is a single cross-family reporting "
  "card that fixes the budget ladder, pairs accuracy with a required system-metrics "
  "axis, and is citable as an artifact, rather than a new task benchmark.")

H2("10.1 The matched-budget principle")
P("MBE's defining choice is to compare methods at fixed key-value memory budgets, "
  "not at each method's preferred operating point. A budget is the "
  "fraction of the full half-precision cache footprint that a method retains, measured "
  "in bytes (via the footprint equation of Section 3.3) so that the byte-level savings "
  "of quantization and the token-level savings of eviction lie on one axis: a four-bit "
  "cache and an eviction method that keeps one quarter of the tokens at half precision "
  "both count as a 25 percent budget. Three conventions keep the byte count "
  "unambiguous: quantization metadata (scales and zero-points) is included in the "
  "retained bytes; a method that both evicts and quantizes counts the bytes it stores "
  "after both steps; and for grouped-query, multi-query, and latent attention the "
  "denominator is that architecture's own full-precision cache, so the budget measures "
  "compression on top of the architecture rather than crediting it twice. Methods "
  "report results at a common ladder of "
  "budgets: 50, 25, and 12.5 percent, with an optional aggressive 6.25 percent point. "
  "Fixing the budget removes the commonest incomparability, where one method reports "
  "near-lossless quality at a generous budget and another a higher compression factor "
  "at lower quality, leaving the two unrankable. Under MBE every method is read at the "
  "same memory cost, so the accuracy-at-budget curve, not a single self-selected "
  "number, is the unit of comparison.")

H2("10.2 The reporting suite")
P("MBE fixes three axes. The model axis is a small, open suite spanning scales and "
  "attention designs, so results are not tied to one architecture. The task axis spans "
  "the behaviours that Section 9.3 showed degrade "
  "differently under compression: long-document retrieval and question answering, "
  "multi-hop tracing and aggregation, instruction following under multiple "
  "instructions, chain-of-thought reasoning (which Section 8.3 identified as "
  "compression-sensitive), and at least one multi-turn or agentic trace to exercise "
  "the failure modes of Section 9.2. The system axis requires the operational "
  "quantities that accuracy-only reporting omits: peak KV memory, decode throughput, "
  "time-to-first-token, the largest batch served before out-of-memory, and the "
  "declared hardware tier. Table 6 summarises the specification.")

make_table(
    headers=["Axis", "Required dimension", "Specified values / what to report"],
    rows=[
        ["Budget", "Retained KV bytes / full fp16 bytes", "50 / 25 / 12.5% (optional 6.25%), measured in bytes so quantization and eviction share one axis"],
        ["Model", "Scale and attention type", "A small open suite (specific checkpoints pinned in the released harness): e.g. a 7-8B GQA model, a 7-14B model, and one >=70B model"],
        ["Task", "Retrieval", "Long-document QA (e.g., LongBench, SCBench tasks)"],
        ["Task", "Aggregation / tracing", "Multi-hop and aggregation (e.g., RULER)"],
        ["Task", "Instruction following", "Multi-instruction prompts (sensitivity per Chen et al. 2025a)"],
        ["Task", "Reasoning", "Chain-of-thought arithmetic (compression-sensitive)"],
        ["Task", "Agentic / multi-turn", "At least one long-horizon trace (per Section 9.2)"],
        ["System", "Memory and latency", "Peak KV memory, decode throughput, TTFT, max batch before OOM, hardware tier"],
        ["Method", "Deployment prerequisite", "Training-free vs calibration vs pre-training; compatibility (see Section 8.2)"],
    ],
    caption="Table 6. The Matched-Budget Evaluation (MBE) reporting specification. Methods report the "
            "task-accuracy grid and system metrics at each fixed budget. Takeaway: fixing the model, "
            "task, budget ladder, and system metrics is all that is needed to turn the incomparable "
            "numbers of Tables 4 and 5 into a single comparable picture.",
    widths=[0.9, 1.7, 4.0],
)

H2("10.3 The KV compression card")
P("To make compliance concrete and citable, MBE packages a method's results as a "
  "single standardised KV Compression Card, analogous in spirit to model cards for "
  f"model reporting ({C['mitchell2019modelcards']}). A card records, for one method "
  "on one model: the accuracy-at-budget grid across the task suite, the system "
  "metrics at each budget, the deployment prerequisite, and a compatibility row that "
  "states which other technique families the method composes with, conflicts with, or "
  "requires joint design with, drawing on the interference analysis of Section 8.2. "
  "The card is the unit that authors fill in and that the survey's accompanying "
  "repository aggregates into a public leaderboard, so that a method's standing is a "
  "matter of a submitted, reproducible artifact rather than a self-reported headline.")
P("Submission governance keeps cards comparable and auditable. A card is a JSON "
  "record against a fixed schema (Supplementary Appendix A) carrying: method name and "
  "family; model checkpoint; per-task accuracy at each budget; peak KV memory, decode "
  "throughput, time-to-first-token, and maximum batch before out-of-memory; the "
  "hardware tier; the random seed; and the harness version. Submissions must attach "
  "the logs that regenerate the numbers, declare hardware, and fix the seed; partial "
  "runs are allowed but must mark which budgets or tasks were not completed rather than "
  "omit them silently, and the harness validates schema conformance and budget "
  "arithmetic before a card is accepted. Two tiers lower the entry cost: a minimal tier "
  "on small open models for a low-cost functionality check (the tier the seed cards "
  "use), and a full tier spanning 7-8B, 7-14B, and, where resources permit, >=70B "
  "models. Validation seed-run logs are provided in Supplementary Appendix B.")

H2("10.4 The open harness and reference results")
P("To lower the barrier to adoption, the protocol is released as an open, "
  "configuration-driven evaluation harness with method adapters for several widely "
  "used open-source techniques (covering quantization, heavy-hitter eviction, "
  "sliding-window, and layer-adaptive methods), together with the KV Compression Card "
  "template and a versioned leaderboard. The harness pins the otherwise-free choices "
  "that determine comparability (exact model checkpoints, task subsets and prompt "
  "templates, sequence lengths, and greedy decoding), so that two compliant "
  "submissions are directly comparable. A seed set of reference cards, produced by "
  "this harness under the fixed budget ladder, populates the leaderboard and begins "
  "an internally comparable cross-method record, replacing the cross-setting "
  "caveats that necessarily attach to the author-reported figures of Tables 4 and 5. "
  "Two seed runs are released; they are a functionality and infrastructure check, not "
  "a model-scale result, and should be read as such. On a 0.5-billion-parameter "
  "grouped-query model (CPU, float32) and, independently, on a 3-billion-parameter "
  "model (GPU, half-precision weights), the same pattern appears at matched 25 percent "
  "and 12.5 percent KV budgets on single-needle passkey retrieval: four-bit KIVI-style "
  "quantization, which retains every token, is lossless on this probe (accuracy 1.0), "
  "whereas the harness's deliberately simplified eviction adapters "
  "(attention-sink-plus-window, and a basic heavy-hitter scheme) drop the mid-context "
  "needle and score 0.0. This single-needle outcome is consistent with the known "
  "weakness of accumulated-attention eviction on exact retrieval (Section 4.2), but it "
  "does not by itself establish that weakness and is not a verdict on the published "
  "StreamingLLM or H2O methods, whose faithful implementations retain useful retrieval "
  "at small budgets; the simplified adapters here measure the harness, not those "
  "methods. Single-needle retrieval is also a weak probe of losslessness: as "
  "Sections 4.1.3 and 9.3 note, low-bit robustness is task-dependent and must be "
  "validated on instruction-following and reasoning, not retrieval alone. We also note "
  "an infrastructure constraint plainly: a clean half-precision test at 7-8B exceeds a "
  "free 16 GB accelerator, and loading the 7-8B model itself in four-bit (so that both "
  "weights and cache are quantized) compounds error and collapses retrieval for every "
  "compressed configuration, so the clean 7-8B run was not performed and would need a "
  "larger-memory (for example 40 GB) accelerator. The seed therefore validates the "
  "harness and the card format across two scales; a multi-task, model-scale "
  "leaderboard accrues as external methods are submitted as cards. "
  "External methods are added by submitting a card, so the comparison "
  "stays current as the field moves. We position MBE not as a final answer but as a "
  "minimal, adoptable convention whose value grows with participation, and whose axes "
  "(model suite, task suite, budget ladder) are intended to be revised in the open as "
  "new task and system concerns emerge.")

H2("10.5 Limitations and threats to validity")
P("We state the limits of this work explicitly. First, the survey is narrative and "
  "structured rather than exhaustive: although the protocol of Section 2 is "
  "reproducible, the field publishes faster than any fixed list can track, and "
  "methods appearing after the June 2026 cut-off are necessarily absent. Second, the "
  "quantitative figures collated in Tables 4 and 5 are author-reported under "
  "heterogeneous settings and are not directly comparable; we present them as "
  "order-of-magnitude evidence, and indeed the central purpose of MBE (Section 10) is "
  "to remove this incomparability. Third, MBE is introduced as a specification with "
  "an open harness and seed reference cards. The seed results we report are "
  "deliberately small-scale, covering models up to three billion parameters in half "
  "precision on a single synthetic retrieval task; they are a functionality and "
  "infrastructure check across two model scales rather than a model-scale, multi-task "
  "leaderboard, and a clean half-precision run at seven to eight billion parameters "
  "requires a larger-memory accelerator than free cloud hardware provides. Broad, "
  "multi-task results under the protocol will accrue only with community adoption, and "
  "its axes (model suite, task suite, budget ladder) are deliberately revisable in the "
  "open rather than fixed by fiat. "
  "Fourth, our deepest treatment is of text-only decoder LLMs; multimodal and "
  "encoder-decoder caches are surveyed only briefly (Section 4.4). Fifth, the field is "
  "preprint-heavy: many 2025-2026 entries are arXiv preprints (labelled [PP] in "
  "Tables 4 and 5) whose details may change before archival publication, and the "
  "security claims are contingent on the assumed threat model and deployment "
  "architecture rather than universal. We regard these as scoping choices and honest "
  "caveats rather than oversights, and flag them so that readers can calibrate the "
  "survey's claims.")

# =====================================================================
# 11. CONCLUSION
# =====================================================================
H1("11. Conclusion")
P("The trajectory of large language model deployment is bound by the memory "
  "architecture of the underlying hardware. We have argued against the view that "
  "scaling inference is purely a compute problem: while prefill is compute-bound, "
  "autoregressive decoding is governed by the memory wall, and the KV cache is the "
  "object that turns generation from a compute-bound into a bandwidth-bound task.")
P("We surveyed four complementary layers. Algorithmic methods (low-precision "
  "quantization, attention-guided eviction, structural merging) reduce the bytes "
  "stored or moved within the existing architecture. Architectural methods "
  "(grouped-query and latent attention, recurrent or hybrid state-space models) bound "
  "the cache by construction. System methods raise utilisation and extend capacity "
  "through paged memory, prefix sharing, and tiered offloading. Hardware methods "
  "attack the bandwidth limit in silicon, from decoding kernels and fusion to "
  "processing-in-memory. All are complementary to compute-reduction techniques such as "
  f"mixture-of-experts models ({C['jiang2024mixtral']}), which cut active computation "
  "but not the cache and so leave the memory wall in place. No single technique "
  "dominates: the choice depends on whether a deployment prioritises exact long-range "
  "recall, edge memory limits, or freedom to pre-train, and the largest gains come "
  "from co-designing methods so their errors stay complementary.")
P("Two concerns deserve sustained attention. Multi-tenant cache sharing carries "
  "demonstrated security risks that limit how aggressively efficiency can be deployed, "
  "and the absence of standardised, memory-specific evaluation obscures real progress "
  "and the degradation compression introduces in long-context and agentic settings. "
  "To make progress measurable we proposed Matched-Budget Evaluation (Section 10), a "
  "reporting protocol and open harness that compares methods at fixed memory budgets. "
  "Convergence of integrated compression, principled memory management, and "
  "purpose-built hardware offers a credible path past the memory wall, provided "
  "evaluation and isolation keep pace with efficiency.")

# =====================================================================
# DECLARATIONS
# =====================================================================
H1("Declarations")
labelled("Funding.", "The authors declare that no funds, grants, or other support were received during the preparation of this manuscript.")
labelled("Competing interests.", "The authors have no relevant financial or non-financial interests to disclose.")
labelled("Data availability.", "No primary empirical dataset was generated. The Matched-Budget Evaluation (MBE) protocol specification, the open evaluation harness, the KV Compression Card template, and the seed reference outputs described in Section 10 are provided as research artifacts in a public repository at https://github.com/rohithreddybc/kv-cache-compression-mbe (release tag v1.0-air-r1; licensed Apache-2.0 for code and CC-BY-4.0 for cards/manifests), with the evaluation manifest and reference cards also published as a dataset at https://huggingface.co/datasets/Rohithreddybc/kv-cache-compression-mbe and rendered by a leaderboard Space at https://huggingface.co/spaces/Rohithreddybc/kv-cache-compression-leaderboard; an archival DOI is pending. All other works discussed are cited and publicly available.")
labelled("Reproducibility.", "All claims in this survey cite publicly available works. The empirical results of Section 10 are reproducible by third parties: the released harness regenerates the reported seed results deterministically (fixed random seed), and any researcher can evaluate a new compression method, or reproduce the 0.5B-3B baselines on free cloud hardware (a clean half-precision run at 7-8B needs a larger-memory accelerator), by supplying a single function to the provided notebook. The data behind the figures is traceable to the cited sources, and the reference list is the single source of truth for all citations.")
labelled("Ethics approval.", "Not applicable. This review does not involve human participants, their data, or animals.")
labelled("Author contributions.", "All authors contributed to the conception and design of the survey and approved the final manuscript. [Assign CRediT roles per author, e.g.: Author 1 - Conceptualization, Investigation, Software (the MBE harness), Visualization, Writing - original draft; Author 2 - Investigation, Writing - review & editing; Author 3 - Investigation, Validation; Author 4 - Supervision, Writing - review & editing.]")
labelled("Use of AI tools.", "Generative AI tools were used to assist with drafting, language editing, and reference organisation; the authors directed the work, take full responsibility for all technical content, analysis, and conclusions, and verified every claim and citation against primary sources. No AI system is listed as an author. The disclosure follows the journal's policy on AI use and should be adjusted by the authors to match their actual process.")

# =====================================================================
# REFERENCES
# =====================================================================
H1("References")
for ref in sorted_reference_strings():
    p = doc.add_paragraph(ref)
    p.paragraph_format.left_indent = Inches(0.3)
    p.paragraph_format.first_line_indent = Inches(-0.3)
    p.paragraph_format.space_after = Pt(4)
    for r in p.runs:
        r.font.size = Pt(10)

out = "KV Cache Compression_paper_revised.docx"
doc.save(out)
print("Saved", out)
print("Total references:", len(REFERENCES))
