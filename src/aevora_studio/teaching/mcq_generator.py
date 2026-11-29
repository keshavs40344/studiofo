"""Deterministic, evidence-backed Prelims Practice MCQ generator.

Generates UPSC Prelims-style practice questions strictly from VERIFIED claims
in the project's evidence ledger. Every generated item is explicitly labelled
`PRACTICE_QUESTION_NOT_UPSC_PYQ` and cites its underlying verified claim IDs.
"""

from __future__ import annotations

from typing import Any


class PracticeMCQGenerator:
    """Builds source-cited Prelims practice MCQs from verified claims only."""

    LABEL = "PRACTICE_QUESTION_NOT_UPSC_PYQ"

    def generate(
        self,
        chapter_title: str,
        verified_claims: list[dict[str, Any]],
        max_questions: int = 10,
    ) -> list[dict[str, Any]]:
        """Create structured statement-based practice MCQs from verified claims."""
        if not verified_claims:
            return []

        mcqs: list[dict[str, Any]] = []
        # Group claims in pairs (or singletons) to form authentic Prelims-style multi-statement MCQs
        idx = 0
        q_num = 1
        while idx < len(verified_claims) and len(mcqs) < max_questions:
            c1 = verified_claims[idx]
            c2 = verified_claims[idx + 1] if idx + 1 < len(verified_claims) else None

            if c2 is not None:
                stmt1 = str(c1["statement"]).strip().rstrip(".")
                stmt2 = str(c2["statement"]).strip().rstrip(".")
                question_text = (
                    f"With reference to {chapter_title}, consider the following statements:\n"
                    f"1. {stmt1}.\n"
                    f"2. {stmt2}.\n"
                    "Which of the statements given above is/are correct?"
                )
                claim_ids = [str(c1["id"]), str(c2["id"])]
                refs = [
                    f"{c1.get('chapter_section', 'Section')} ({c1.get('page_or_section') or 'Verified Source'})",
                    f"{c2.get('chapter_section', 'Section')} ({c2.get('page_or_section') or 'Verified Source'})",
                ]
                explanation = (
                    f"Both statements are verified in the evidence ledger: "
                    f"[{claim_ids[0]}] {refs[0]}; [{claim_ids[1]}] {refs[1]}."
                )
                idx += 2
            else:
                stmt1 = str(c1["statement"]).strip().rstrip(".")
                question_text = (
                    f"With reference to {chapter_title}, consider the following statement:\n"
                    f"\"{stmt1}.\"\n"
                    "Is the above statement supported by verified primary/academic sources in this chapter?"
                )
                claim_ids = [str(c1["id"])]
                ref = f"{c1.get('chapter_section', 'Section')} ({c1.get('page_or_section') or 'Verified Source'})"
                explanation = f"Verified in evidence ledger [{claim_ids[0]}] via {ref}."
                idx += 1

            mcqs.append({
                "id": f"PRAC_MCQ_{q_num:02d}",
                "label": self.LABEL,
                "chapter_title": chapter_title,
                "question": question_text,
                "options": {
                    "A": "1 only" if c2 else "Supported by verified source",
                    "B": "2 only" if c2 else "Contradicted by verified source",
                    "C": "Both 1 and 2" if c2 else "Partially verified",
                    "D": "Neither 1 nor 2" if c2 else "Unsupported",
                },
                "correct_option": "C" if c2 else "A",
                "explanation": explanation,
                "source_claim_ids": claim_ids,
                "review_status": "REQUIRES_ANSWER_KEY_REVIEW",
            })
            q_num += 1

        return mcqs
