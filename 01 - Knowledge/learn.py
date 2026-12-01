#!/usr/bin/env python3
"""
Vinci Learning Engine
─────────────────────
A Socratic AI learning program that runs inside Hermes.
Saves concept graphs and session logs to Obsidian (Vinci-2027).

Usage:
    python learn.py                  # start or resume a session
    python learn.py --topic "X"      # jump straight to a topic
    python learn.py --resume         # list past sessions to resume
"""

import os
import sys
import json
import argparse
from datetime import datetime
from pathlib import Path
from obsidian import ObsidianWriter

# ── Paths ────────────────────────────────────────────────────────────────────
VAULT = Path("/mnt/sdcard/Download/AI/Vinci-2027/01 - Knowledge")
SESSIONS_DIR = VAULT / "Learning Sessions"
CONCEPTS_DIR = VAULT / "Concepts"
STATE_FILE = VAULT / ".session_state.json"

# ── Session state ─────────────────────────────────────────────────────────────
class SessionState:
    def __init__(self, topic: str):
        self.topic = topic
        self.phase = "probe"          # probe → plan → teach → done
        self.probe_index = 0          # which probe question we're on (0-9)
        self.answers = []             # list of {question, answer, verdict}
        self.concept_graph = {}       # {concept: [linked_concepts]}
        self.known = []               # concepts user already understands
        self.gaps = []                # concepts user needs to learn
        self.teaching_node = None     # current concept being taught
        self.taught = []              # concepts fully covered
        self.quiz_pending = False     # waiting for quiz answer
        self.quiz_question = None
        self.quiz_correct = None
        self.created_at = datetime.now().isoformat()
        self.updated_at = datetime.now().isoformat()

    def to_dict(self):
        return self.__dict__.copy()

    @classmethod
    def from_dict(cls, d: dict):
        s = cls.__new__(cls)
        s.__dict__.update(d)
        return s

    def save(self):
        self.updated_at = datetime.now().isoformat()
        STATE_FILE.write_text(json.dumps(self.to_dict(), indent=2))

    @classmethod
    def load(cls):
        if STATE_FILE.exists():
            return cls.from_dict(json.loads(STATE_FILE.read_text()))
        return None


# ── Probe phase ───────────────────────────────────────────────────────────────
PROBE_INSTRUCTIONS = """
You are in the PROBE phase of a Socratic learning session.
Topic: {topic}
Probe #{index}/10

Your job: Ask ONE focused MCQ (A/B/C/D) that reveals exactly where the user
stands on a prerequisite or sub-concept of "{topic}".

Rules:
- Start broad, narrow down based on answers so far.
- Each question should test a DIFFERENT dimension (definition, intuition,
  application, edge case, connection to other concepts).
- After the answer, output JSON on a line by itself:
  {{"verdict": "knows"|"gap"|"partial", "concept": "<concept tested>", "explanation": "<1 sentence>"}}
- Do NOT move on — just output the JSON verdict and stop.

Answers so far:
{answers}
"""

PLAN_INSTRUCTIONS = """
You are in the PLAN phase of a Socratic learning session.
Topic: {topic}
Known concepts: {known}
Gaps identified: {gaps}

Build a teaching plan as a dependency DAG:
1. List every concept needed to reach full understanding of "{topic}".
2. For each concept, list which concepts it depends on (prerequisites).
3. Output the full DAG as JSON:
   {{"nodes": [{{"id": "concept_name", "deps": ["dep1","dep2"], "known": true/false}}]}}
4. Then write a 2-sentence teaching strategy for this specific learner.

Output the JSON first, then the strategy. Nothing else.
"""

TEACH_INSTRUCTIONS = """
You are in the TEACH phase of a Socratic learning session.
Topic: {topic}
Current concept: {concept}
What user already knows: {known}
Teaching path so far: {taught}

Teach ONLY "{concept}" right now. One reasoning step at a time.
- Build on what they know: {known}
- Be concrete — use an example or analogy first, then the formal definition.
- After explaining, ask ONE quiz MCQ (A/B/C/D) to check understanding.
- End with: QUIZ: <your question> then A) ... B) ... C) ... D) ...
- Wait for the answer before moving on.
"""

QUIZ_VERDICT_INSTRUCTIONS = """
The user answered a quiz question.
Question: {question}
Correct answer: {correct}
User's answer: {answer}

Respond in ONE of these ways:
1. If correct: confirm briefly, then output: VERDICT: pass
2. If wrong: explain what was wrong, re-explain the core idea differently,
   then output: VERDICT: retry
3. If partially right: acknowledge what was right, clarify the gap,
   then output: VERDICT: partial — and decide pass or retry.

Always end with VERDICT: pass or VERDICT: retry on its own line.
"""


# ── Main engine ───────────────────────────────────────────────────────────────
def print_header(phase: str, topic: str):
    bar = "─" * 50
    print(f"\n{bar}")
    print(f"  📚 Vinci Learning Engine  |  {phase.upper()}  |  {topic}")
    print(f"{bar}\n")


def get_user_input(prompt: str = "") -> str:
    try:
        return input(prompt).strip()
    except (EOFError, KeyboardInterrupt):
        print("\n\nSession paused. Run `python learn.py --resume` to continue.")
        sys.exit(0)


def parse_json_from_response(text: str) -> dict | None:
    """Extract first JSON object from LLM response text."""
    import re
    match = re.search(r'\{[^{}]*\}', text, re.DOTALL)
    if match:
        try:
            return json.loads(match.group())
        except json.JSONDecodeError:
            pass
    return None


def run_probe_phase(state: SessionState, writer: ObsidianWriter):
    print_header("probe", state.topic)
    print(f"I need to understand where you're starting from.")
    print(f"I'll ask up to 10 questions. Answer honestly — wrong answers help me teach better.\n")

    while state.probe_index < 10 and state.phase == "probe":
        # Build the prompt for this probe question
        answers_summary = "\n".join(
            f"  Q{i+1}: {a['question'][:60]}... → {a['verdict']} ({a['concept']})"
            for i, a in enumerate(state.answers)
        ) or "  (none yet)"

        prompt = PROBE_INSTRUCTIONS.format(
            topic=state.topic,
            index=state.probe_index + 1,
            answers=answers_summary
        )

        print(f"[Question {state.probe_index + 1}/10]\n")
        print("Thinking...\n")

        # ── THIS IS WHERE HERMES REASONS ──
        # In actual Hermes execution, this print signals me to generate the question.
        # The program prints the prompt context, and I (Hermes) respond in the chat.
        # For now, we use stdin/stdout loop — Hermes reads and writes via Telegram.
        print(f"__HERMES_PROMPT__:{json.dumps({'phase': 'probe', 'prompt': prompt})}")

        question = get_user_input("❓ ")  # Hermes outputs the question, user reads it

        print(f"\nYour answer (A/B/C/D or type freely): ")
        answer = get_user_input("→ ")

        print(f"\n__HERMES_PROMPT__:{json.dumps({'phase': 'probe_verdict', 'question': question, 'answer': answer, 'topic': state.topic})}")
        verdict_response = get_user_input("💬 ")  # Hermes gives verdict

        # Parse verdict JSON from response
        verdict_data = parse_json_from_response(verdict_response) or {
            "verdict": "partial",
            "concept": f"concept_{state.probe_index}",
            "explanation": verdict_response[:100]
        }

        state.answers.append({
            "question": question,
            "answer": answer,
            "verdict": verdict_data.get("verdict", "partial"),
            "concept": verdict_data.get("concept", "unknown"),
            "explanation": verdict_data.get("explanation", "")
        })

        if verdict_data.get("verdict") == "knows":
            state.known.append(verdict_data.get("concept"))
        else:
            state.gaps.append(verdict_data.get("concept"))

        state.probe_index += 1
        state.save()

        # After 5 questions, check if we have enough signal to proceed
        if state.probe_index >= 5:
            known_count = sum(1 for a in state.answers if a["verdict"] == "knows")
            gap_count = state.probe_index - known_count
            if gap_count >= 3 or known_count >= 4:
                print(f"\n✓ Got a clear picture of your understanding. Moving to planning.\n")
                break

    state.phase = "plan"
    state.save()
    writer.update_progress(state)


def run_plan_phase(state: SessionState, writer: ObsidianWriter):
    print_header("plan", state.topic)
    print("Building your personalized learning path...\n")

    prompt = PLAN_INSTRUCTIONS.format(
        topic=state.topic,
        known=", ".join(state.known) or "none identified",
        gaps=", ".join(state.gaps) or "starting from scratch"
    )

    print(f"__HERMES_PROMPT__:{json.dumps({'phase': 'plan', 'prompt': prompt})}")
    plan_response = get_user_input("📋 ")  # Hermes outputs the DAG + strategy

    # Parse the concept DAG
    dag_data = parse_json_from_response(plan_response)
    if dag_data and "nodes" in dag_data:
        for node in dag_data["nodes"]:
            concept_id = node.get("id", "unknown")
            deps = node.get("deps", [])
            is_known = node.get("known", False)
            state.concept_graph[concept_id] = deps
            if is_known and concept_id not in state.known:
                state.known.append(concept_id)

    # Save the graph to Obsidian
    writer.write_concept_graph(state)
    print(f"\n✓ Concept graph saved to Obsidian.\n")
    print(f"Open Vinci-2027 → 01 - Knowledge → Learning Sessions → {state.topic} → concept-graph.md\n")

    # Find teaching order (topological sort — teach deps before dependents)
    state.teaching_node = _next_concept_to_teach(state)
    state.phase = "teach"
    state.save()


def _next_concept_to_teach(state: SessionState) -> str | None:
    """Pick the next concept to teach: first gap whose deps are all taught/known."""
    covered = set(state.taught) | set(state.known)
    for concept, deps in state.concept_graph.items():
        if concept in covered:
            continue
        if concept in state.gaps or concept not in state.known:
            if all(d in covered for d in deps):
                return concept
    # Fallback: first gap not yet taught
    for g in state.gaps:
        if g not in covered:
            return g
    return None


def run_teach_phase(state: SessionState, writer: ObsidianWriter):
    print_header("teach", state.topic)

    while state.teaching_node:
        concept = state.teaching_node
        print(f"\n📖 Now teaching: **{concept}**\n")

        prompt = TEACH_INSTRUCTIONS.format(
            topic=state.topic,
            concept=concept,
            known=", ".join(state.known) or "none yet",
            taught=", ".join(state.taught) or "none yet"
        )

        print(f"__HERMES_PROMPT__:{json.dumps({'phase': 'teach', 'prompt': prompt, 'concept': concept})}")
        teaching_response = get_user_input("📚 ")  # Hermes teaches + asks quiz

        # Extract quiz from response
        quiz_q = None
        if "QUIZ:" in teaching_response:
            quiz_part = teaching_response.split("QUIZ:")[-1].strip()
            quiz_q = quiz_part[:300]

        if quiz_q:
            print(f"\n{quiz_q}\n")
            print("Your answer (A/B/C/D): ")
            user_answer = get_user_input("→ ")

            verdict_prompt = QUIZ_VERDICT_INSTRUCTIONS.format(
                question=quiz_q,
                correct="(Hermes knows the correct answer)",
                answer=user_answer
            )

            print(f"__HERMES_PROMPT__:{json.dumps({'phase': 'quiz_verdict', 'prompt': verdict_prompt})}")
            verdict_response = get_user_input("💬 ")

            if "VERDICT: pass" in verdict_response:
                print(f"\n✓ {concept} — understood!\n")
                state.taught.append(concept)
                state.known.append(concept)
                writer.write_concept_note(concept, teaching_response, state)
            else:
                print(f"\nLet's try again on {concept}.\n")
                # Stay on same concept, retry
                state.save()
                continue
        else:
            # No quiz — mark as taught and move on
            state.taught.append(concept)
            state.known.append(concept)
            writer.write_concept_note(concept, teaching_response, state)

        state.teaching_node = _next_concept_to_teach(state)
        state.save()
        writer.update_progress(state)

    # All concepts taught
    state.phase = "done"
    state.save()
    print_header("complete", state.topic)
    print(f"🎉 You've completed the learning session on **{state.topic}**!")
    print(f"\nYour notes are in:\n  {SESSIONS_DIR}/{state.topic}/\n")
    print(f"Open Obsidian and check the Graph View to see your knowledge map.\n")
    writer.write_session_summary(state)
    STATE_FILE.unlink(missing_ok=True)


# ── Entry point ───────────────────────────────────────────────────────────────
def main():
    parser = argparse.ArgumentParser(description="Vinci Learning Engine")
    parser.add_argument("--topic", type=str, help="Topic to learn")
    parser.add_argument("--resume", action="store_true", help="Resume last session")
    args = parser.parse_args()

    SESSIONS_DIR.mkdir(parents=True, exist_ok=True)
    CONCEPTS_DIR.mkdir(parents=True, exist_ok=True)

    # Resume or start new session
    if args.resume:
        state = SessionState.load()
        if not state:
            print("No session to resume. Start a new one with --topic.")
            sys.exit(1)
        print(f"Resuming session: {state.topic} (phase: {state.phase})")
    elif STATE_FILE.exists():
        state = SessionState.load()
        print(f"\nFound existing session: {state.topic} (phase: {state.phase})")
        choice = get_user_input("Resume it? (y/n): ")
        if choice.lower() != "y":
            STATE_FILE.unlink()
            topic = args.topic or get_user_input("What do you want to learn? → ")
            state = SessionState(topic)
            state.save()
    else:
        topic = args.topic or get_user_input("What do you want to learn? → ")
        state = SessionState(topic)
        state.save()

    writer = ObsidianWriter(VAULT, state.topic)

    # Run through phases
    if state.phase == "probe":
        run_probe_phase(state, writer)
    if state.phase == "plan":
        run_plan_phase(state, writer)
    if state.phase == "teach":
        run_teach_phase(state, writer)
    if state.phase == "done":
        print(f"Session on '{state.topic}' is already complete.")
        print(f"Start a new one with: python learn.py --topic 'your topic'")


if __name__ == "__main__":
    main()
