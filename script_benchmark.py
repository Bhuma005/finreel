"""Run 5 ideas through Groq and Gemini with all Phase 3 validators and print side-by-side results."""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

from src.script.generator import generate_storyboard
from src.script.llm import get_llm_adapter
from src.script.validators import validate_storyboard_all

IDEAS = [
    "SIP vs FD",
    "inflation",
    "UPI",
    "mutual fund",
    "emergency fund",
]


def main() -> None:
    out_path = Path("outputs/phase3_benchmark.json")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    results: dict[str, list[dict]] = (
        json.loads(out_path.read_text(encoding="utf-8")) if out_path.is_file() else {"groq": [], "gemini": []}
    )

    resume = "--resume" in sys.argv
    providers = [a for a in sys.argv[1:] if a in ("groq", "gemini")] or ["groq", "gemini"]

    for provider in providers:
        adapter = get_llm_adapter(provider)
        existing = {item["idea"]: item for item in results.get(provider, [])} if resume else {}
        if not resume:
            results[provider] = []
        used_examples: set[tuple] = set()
        if resume:
            for item in results.get(provider, []):
                for calc in item["storyboard"].get("calculations", []):
                    used_examples.add((calc["calc_type"], tuple(sorted(calc["inputs"].items()))))
        print(f"\n=== Running 5 ideas on {provider.upper()} ({adapter.model}) ===")
        for idx, idea in enumerate(IDEAS, start=1):
            if resume and idea in existing:
                print(f"  [{idx}/5] {idea:15s} | CACHED (already validated)")
                continue
            sb, stats = generate_storyboard(
                idea=idea,
                adapter=adapter,
                seed=idx,
                avoid_examples=used_examples,
            )
            validate_storyboard_all(sb)
            print(
                f"  [{idx}/5] {idea:15s} | {stats.total_seconds:5.2f}s | model={stats.model} | "
                f"tok={stats.total_tokens:4d} | EN={stats.english_words:3d}w | "
                f"TE={stats.telugu_words:3d}w | attempts={stats.attempts} | VALID=PASS"
            )
            results[provider].append(
                {
                    "idea": idea,
                    "stats": stats.__dict__,
                    "storyboard": sb.model_dump(),
                }
            )
            out_path.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
            if idx < len(IDEAS):
                time.sleep(15)

    print(f"\nSaved full benchmark to {out_path}")


def print_summary(out_path: Path) -> None:
    data = json.loads(out_path.read_text(encoding="utf-8"))
    for i in range(len(IDEAS)):
        g, m = data["groq"][i], data["gemini"][i]
        gs, ms = g["stats"], m["stats"]
        print(f"\n=== IDEA {i + 1}: {g['idea']} ===")
        print(
            f"GROQ ({gs['model']}) | {gs['total_seconds']}s | tok={gs['total_tokens']} "
            f"| EN={gs['english_words']}w | TE={gs['telugu_words']}w"
        )
        print("  EN:", " ".join(s["english_text"] for s in g["storyboard"]["scenes"]))
        print("  TE:", " ".join(s["telugu_text"] for s in g["storyboard"]["scenes"]))
        print("  VOICE:", " ".join(s.get("voice_text", "-") for s in g["storyboard"]["scenes"]))
        print(
            f"GEMINI ({ms['model']}) | {ms['total_seconds']}s | tok={ms['total_tokens']} "
            f"| EN={ms['english_words']}w | TE={ms['telugu_words']}w"
        )
        print("  EN:", " ".join(s["english_text"] for s in m["storyboard"]["scenes"]))
        print("  TE:", " ".join(s["telugu_text"] for s in m["storyboard"]["scenes"]))
        print("  VOICE:", " ".join(s.get("voice_text", "-") for s in m["storyboard"]["scenes"]))


if __name__ == "__main__":
    if "--summary" in sys.argv:
        print_summary(Path("outputs/phase3_benchmark.json"))
    else:
        main()
