import json, sys, csv, datetime, os, time
from dotenv import load_dotenv
load_dotenv()

THROTTLE = float(os.environ.get("EVAL_THROTTLE", "0.5"))  # pace Groq free tier
from api.main import retriever, ask, AskRequest
from api.clients import get_chat_client, CHAT  # judge uses the chat model

JUDGE = """Grade ANSWER against EXPECTED POINTS. Return JSON {"score": 0|1|2, "reason": str}.
2 = every point stated correctly, nothing contradicted. 1 = partly correct or points missing.
0 = wrong, contradicts a point, or refused."""


def judge(answer, points):
    try:
        r = get_chat_client().chat.completions.create(
            model=CHAT, temperature=0,
            response_format={"type": "json_object"},
            messages=[{"role": "system", "content": JUDGE},
                      {"role": "user", "content": f"EXPECTED POINTS: {points}\n\nANSWER: {answer}"}])
        return json.loads(r.choices[0].message.content)
    except Exception as e:  # a bad JSON generation must not kill the whole run
        return {"score": 0, "reason": f"judge_error: {type(e).__name__}"}


def load(path):
    return [json.loads(l) for l in open(path) if l.strip()]


label = sys.argv[1] if len(sys.argv) > 1 else "run"
in_scope = load("eval/questions.jsonl")
oos = load("eval/out_of_scope.jsonl")
total = len(in_scope) + len(oos)

# Write the CSV incrementally: every question is flushed to disk as it finishes,
# so a crash/kill never loses completed work and progress is visible live.
csv_f = open(f"eval/detail_{label}.csv", "w", newline="")
w = csv.writer(csv_f)
w.writerow(["id", "hit@5", "refused", "score", "top_sim", "ms", "judge_reason"])

def emit(row):
    w.writerow(row); csv_f.flush()

def log(i, kind, extra=""):
    print(f"[{i}/{total}] {kind} {extra}", file=sys.stderr, flush=True)

rows, hits, score_sum, false_refusals = [], 0, 0, 0
for i, q in enumerate(in_scope, 1):
    chunks = retriever.search(q["q"], k=5)
    hit = any(c.doc_id == q["doc_id"] and c.page in q["pages"] for c in chunks)
    try:
        res = ask(AskRequest(question=q["q"]))
        g = judge(res.answer, q["points"]) if not res.refused else {"score": 0, "reason": "refused"}
        refused, sim, ms = res.refused, res.top_similarity, res.latency_ms
    except Exception as e:  # record the failure, keep the run going
        g = {"score": 0, "reason": f"ask_error: {type(e).__name__}"}
        refused, sim, ms = False, 0.0, 0
    hits += hit; score_sum += g["score"]; false_refusals += refused
    row = [q["id"], hit, refused, g["score"], round(sim, 3), ms, g["reason"]]
    rows.append(row); emit(row)
    log(i, q["id"], f"hit={hit} score={g['score']} sim={sim:.3f} {ms}ms")
    time.sleep(THROTTLE)

oos_ok = 0
for j, q in enumerate(oos, len(in_scope) + 1):
    try:
        res = ask(AskRequest(question=q["q"]))
        refused, sim, ms = res.refused, res.top_similarity, res.latency_ms
    except Exception as e:
        refused, sim, ms = False, 0.0, 0
    oos_ok += refused
    row = [q["id"], "", refused, "", round(sim, 3), ms, ""]
    rows.append(row); emit(row)
    log(j, q["id"], f"refused={refused} sim={sim:.3f}")
    time.sleep(THROTTLE)

csv_f.close()

n = len(in_scope)
summary = (f"| {datetime.date.today()} | {label} | {hits/n:.0%} | {score_sum/(2*n):.0%} "
           f"| {oos_ok}/{len(oos)} | {false_refusals}/{n} |")
print(summary)
with open("eval/results.md", "a") as f:
    f.write(summary + "\n")
