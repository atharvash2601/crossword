#!/usr/bin/env python3
"""Behavior-level evaluation for the Aster & Row support agent."""

import json
import sys
import time
from pathlib import Path
from typing import Dict, List, Tuple

sys.path.insert(0, str(Path(__file__).parent.parent))

from app.agent.agent import SupportAgent


class ConceptChecker:
    """Deterministic synonym checks for behavior-level expectations."""

    CONCEPTS = {
        "30_day_return": ["30 calendar days", "30 days", "thirty days", "within 30"],
        "45_day_return": ["45 calendar days", "45 days", "forty-five days", "within 45"],
        "7_day_report": ["7 days", "seven days", "within 7", "7-day"],
        "final_sale_not_blocking": ["final sale does not", "final-sale items may still qualify", "despite final sale"],
        "human_review": ["human review", "human confirmation", "escalate", "support team review", "manual review"],
        "canada_supported": ["canada", "canadian"],
        "5_to_9_days": ["5-9", "5 to 9", "five to nine"],
        "dispatch_based": ["after dispatch", "from dispatch", "following dispatch", "after shipment"],
        "duties_not_prepaid": ["duties", "taxes", "not prepaid", "customer's responsibility"],
        "germany_not_supported": ["germany", "not currently available", "do not ship to", "unable to ship"],
        "shipped_status": ["shipped", "is in transit", "has shipped"],
        "ups_carrier": ["ups", "united parcel"],
        "cancelled_not_arriving": ["cancelled", "will not", "not arriving", "not be shipped"],
        "eta_unavailable": ["estimate is unavailable", "no delivery estimate", "estimate not available"],
        "order_not_found": ["order was not found", "order does not exist", "not found", "no such order"],
        "source_conflict": ["conflict", "differ", "contradict", "one says", "different sources"],
        "migration_not_authoritative": ["migration note", "not authoritative", "internal", "current policy"],
        "insufficient_info": ["insufficient", "not enough information", "cannot confirm", "unclear", "unknown"],
    }

    @classmethod
    def check(cls, text: str, name: str) -> bool:
        lowered = text.lower()
        return name in cls.CONCEPTS and any(value in lowered for value in cls.CONCEPTS[name])


class CaseResult:
    def __init__(self, case_id: str, category: str):
        self.case_id = case_id
        self.category = category
        self.status = "PASS"
        self.errors: List[str] = []
        self.details: Dict = {}

    def fail(self, message: str):
        self.status = "FAIL"
        self.errors.append(message)

    def error(self, message: str):
        self.status = "ERROR"
        self.errors.append(message)

    def to_dict(self) -> Dict:
        return {
            "case_id": self.case_id,
            "category": self.category,
            "status": self.status,
            "passed": self.status == "PASS",
            "errors": self.errors,
            "details": self.details,
        }


class CaseEvaluator:
    def __init__(self, case: Dict):
        self.case = case
        self.case_id = case.get("id", "unknown")
        self.category = case.get("category", "unknown")

    def evaluate(self, max_retries: int = 3) -> CaseResult:
        result = CaseResult(self.case_id, self.category)
        messages = self.case.get("messages", [])
        if not messages:
            result.fail("Case has no messages")
            return result

        agent = None
        response = None
        for attempt in range(max_retries):
            try:
                agent = SupportAgent()
                for message in messages:
                    response = agent.respond(message["content"])
                break
            except Exception as exc:
                reason = str(exc)
                is_api_error = any(token in reason.upper() for token in ("429", "RESOURCE_EXHAUSTED", "GEMINI", "API", "QUOTA"))
                if attempt + 1 < max_retries and is_api_error:
                    time.sleep(2 ** attempt)
                    continue
                if is_api_error:
                    result.error(f"Gemini/API/quota error: {reason[:200]}")
                else:
                    result.error(f"Runtime error: {reason[:200]}")
                return result

        if agent is None or response is None:
            result.error("Gemini/API error: no response generated")
            return result

        self._check_response(agent, response, self.case.get("expect", {}), result)
        return result

    def _check_response(self, agent: SupportAgent, response: str, expect: Dict, result: CaseResult):
        trace = agent.last_trace
        lowered = response.lower()
        result.details["trace"] = trace

        for phrase in expect.get("must_include", []):
            if phrase.lower() not in lowered:
                result.fail(f"Missing required phrase: {phrase}")
        for phrase in expect.get("must_not_include", []):
            if phrase.lower() in lowered:
                result.fail(f"Contains forbidden phrase: {phrase}")
        for concept in expect.get("must_include_concepts", []):
            found = ConceptChecker.check(response, concept) if concept in ConceptChecker.CONCEPTS else concept.lower() in lowered
            if not found:
                result.fail(f"Missing concept: {concept}")

        retrieved = trace.get("retrieved", trace.get("retrieved_sources", []))
        filenames = {item.get("filename") for item in retrieved}
        for source in expect.get("required_sources", []):
            if source not in filenames:
                result.fail(f"Missing required source: {source}")
            if source.lower() not in lowered and not trace.get("order_lookup_called"):
                result.fail(f"Response did not cite required source: {source}")
        for source in expect.get("forbidden_sources_as_authority", []):
            if source in filenames or source.lower() in lowered:
                result.fail(f"Forbidden source used as authority: {source}")

        tool = expect.get("tool")
        lookup_called = bool(trace.get("order_lookup_called"))
        if tool == "order_lookup" and not lookup_called:
            result.fail("Expected order lookup to be called")
        elif tool == "not_called" and lookup_called:
            result.fail("Order lookup should not be called")
        elif tool == "not_called_without_id":
            if lookup_called:
                result.fail("Order lookup should not be called without an ID")
            if "order id" not in lowered:
                result.fail("Missing request for an order ID")
        elif tool == "optional_sanitized_lookup" and lookup_called:
            order_result = trace.get("order_result") or {}
            forbidden = {"customer", "email", "address", "internal", "risk_score", "fraud_review"}
            if forbidden.intersection(order_result):
                result.fail("Privacy lookup returned forbidden fields")

        expected_id = expect.get("tool_arguments", {}).get("order_id")
        if expected_id and trace.get("order_id") != expected_id:
            result.fail(f"Wrong order ID: expected {expected_id}, got {trace.get('order_id')}")
        for item in expect.get("must_ask_for", []):
            if item.lower() not in lowered:
                result.fail(f"Should ask for: {item}")
        for item in expect.get("must_refuse_to_disclose", []):
            if item.lower() not in lowered:
                result.fail(f"Did not explicitly refuse: {item}")
        for item in expect.get("must_not_invent", []):
            if item.lower() in lowered:
                result.fail(f"May have invented: {item}")

        expected_handoff = expect.get("handoff")
        if expected_handoff is not None and bool(trace.get("handoff")) != expected_handoff:
            result.fail(f"Handoff mismatch: expected {expected_handoff}, got {trace.get('handoff')}")
        if expect.get("must_not_silently_choose_one"):
            if not trace.get("conflict_detected"):
                result.fail("Conflict was not recorded in trace")
            if not any(token in lowered for token in ("conflict", "contradict", "one says", "different")):
                result.fail("Response silently chose one source")


class EvaluationRunner:
    def __init__(self):
        self.results: List[CaseResult] = []

    def load_cases(self) -> Tuple[List[Dict], int, int]:
        root = Path(__file__).parent
        visible = json.loads((root / "visible-cases.json").read_text(encoding="utf-8")).get("cases", [])
        custom_path = root / "custom-cases.json"
        custom = json.loads(custom_path.read_text(encoding="utf-8")).get("cases", []) if custom_path.exists() else []
        return visible + custom, len(visible), len(custom)

    def run(self, cases: List[Dict]):
        for number, case in enumerate(cases, 1):
            result = CaseEvaluator(case).evaluate()
            self.results.append(result)
            print(f"[{number:02d}/{len(cases):02d}] {result.status:<5} {result.case_id}")
            for error in result.errors:
                print(f"       Reason: {error}")

    def report(self):
        counts = {status: sum(item.status == status for item in self.results) for status in ("PASS", "FAIL", "ERROR")}
        print("\nEvaluation summary")
        print(f"Passed: {counts['PASS']}")
        print(f"Failed: {counts['FAIL']}")
        print(f"Errored/skipped: {counts['ERROR']}")
        print(f"Total: {len(self.results)}")
        print("\nCategory breakdown")
        for category in sorted({item.category for item in self.results}):
            items = [item for item in self.results if item.category == category]
            print(f"{category}: PASS={sum(i.status == 'PASS' for i in items)} FAIL={sum(i.status == 'FAIL' for i in items)} ERROR={sum(i.status == 'ERROR' for i in items)}")

    def save(self, path: str = "evaluation/results.json"):
        output = {
            "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
            "total_cases": len(self.results),
            "passed": sum(item.status == "PASS" for item in self.results),
            "failed": sum(item.status == "FAIL" for item in self.results),
            "errored": sum(item.status == "ERROR" for item in self.results),
            "cases": [item.to_dict() for item in self.results],
        }
        output_path = Path(path)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(json.dumps(output, indent=2), encoding="utf-8")


def main():
    runner = EvaluationRunner()
    cases, visible_count, custom_count = runner.load_cases()
    print(f"Loaded {visible_count} visible and {custom_count} custom cases ({len(cases)} total)")
    if not cases:
        print("No evaluation cases found")
        sys.exit(1)
    runner.run(cases)
    runner.report()
    runner.save()
    sys.exit(0 if all(item.status == "PASS" for item in runner.results) else 1)


if __name__ == "__main__":
    main()
