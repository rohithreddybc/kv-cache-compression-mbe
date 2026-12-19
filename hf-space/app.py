"""
MBE Leaderboard — a Hugging Face Space (Gradio) that renders submitted
KV Compression Cards from the MBE dataset as a sortable leaderboard.

Deploy: create a Space (SDK: gradio), push this folder. It pulls cards live from
the dataset repo so the board updates as cards are submitted.
"""
import json
import gradio as gr
from huggingface_hub import HfApi, hf_hub_download

DATASET = "Rohithreddybc/kv-cache-compression-mbe"
RELEASE = "https://github.com/rohithreddybc/kv-cache-compression-mbe/releases/tag/v1.1.1-air-r1"
HEADERS = ["Model", "Method", "Family", "Target budget", "Achieved budget", "Accuracy [95% CI]", "n", "Harness"]


def _pct(x):
    return f"{100 * x:.1f}%" if isinstance(x, (int, float)) else ""


def _acc(r):
    a = r.get("accuracy", r.get("passkey_acc", ""))
    if not isinstance(a, (int, float)):
        return str(a)
    lo, hi = r.get("ci_low"), r.get("ci_high")
    if isinstance(lo, (int, float)) and isinstance(hi, (int, float)):
        return f"{a:.3f} [{lo:.3f}, {hi:.3f}]"
    return f"{a:.3f}"


def card_rows(card):
    """Rows for one card. Current cards (mbe-0.4.0) carry target/nominal/achieved; older formats are read
    leniently (results as dict or list, kv_budget / passkey_acc keys) and show no achieved budget."""
    model = card.get("model", "?")
    harness = card.get("harness_version", "")
    results = card.get("results", [])
    items = results.values() if isinstance(results, dict) else results
    rows = []
    for r in items:
        if not isinstance(r, dict):
            continue
        target = r.get("target", r.get("kv_budget"))
        rows.append([
            model, r.get("method", ""),
            r.get("family", card.get("families", card.get("method_family", ""))),
            _pct(target) if isinstance(target, (int, float)) else str(target or ""),
            _pct(r.get("achieved")) if "achieved" in r else "n/a (nominal only)",
            _acc(r), r.get("n", r.get("n_samples", "")), harness])
    return rows


def load_rows():
    api = HfApi()
    rows = []
    try:
        # only cards directly under cards/ (superseded/ is excluded)
        files = [f for f in api.list_repo_files(DATASET, repo_type="dataset")
                 if f.startswith("cards/") and f.count("/") == 1 and f.endswith(".json")]
    except Exception as e:
        return [["(could not reach dataset)", str(e), "", "", "", "", "", ""]]
    for f in sorted(files):
        try:
            p = hf_hub_download(DATASET, f, repo_type="dataset")
            rows += card_rows(json.load(open(p, encoding="utf-8")))
        except Exception:
            continue
    rows.sort(key=lambda r: (r[0], r[2], r[1], r[3]))
    return rows or [["(no cards yet)", "", "", "", "", "", "", ""]]


with gr.Blocks(title="KV Cache Compression Leaderboard (MBE)") as demo:
    gr.Markdown(
        "# KV Cache Compression Leaderboard: Matched-Budget Evaluation (MBE)\n"
        "Compare methods on accuracy against **achieved** bytes within one model. Achieved budget is the "
        "measured size of the stored tensors (including quantization metadata, FP16 residual tokens and "
        "eviction indices) over the FP16 cache; target is what the run was asked to meet. Current cards: "
        f"mbe-0.4.0, [release v1.1.1-air-r1]({RELEASE}). "
        "Cards are pulled live from "
        "[`Rohithreddybc/kv-cache-compression-mbe`](https://huggingface.co/datasets/Rohithreddybc/kv-cache-compression-mbe). "
        "Submit your own via the [GitHub repo](https://github.com/rohithreddybc/kv-cache-compression-mbe).")
    table = gr.Dataframe(headers=HEADERS, datatype=["str"] * len(HEADERS), interactive=False, wrap=True)
    btn = gr.Button("Refresh")
    demo.load(load_rows, outputs=table)
    btn.click(load_rows, outputs=table)

if __name__ == "__main__":
    demo.launch(server_name="0.0.0.0", server_port=7860)
