#!/usr/bin/env python3
"""
Quick test of visible cases to understand current behavior.
"""

import json
import sys
from app.agent.agent import SupportAgent

# This file is a manual smoke script; the maintained pytest suite is under tests/.
__test__ = False


def test_case(case_id, messages, expected):
    """Test a single case."""
    print(f"\n{'='*70}")
    print(f"Case: {case_id}")
    print(f"{'='*70}")
    
    agent = SupportAgent()
    
    for msg in messages:
        user_msg = msg.get("content", "")
        print(f"\nUser: {user_msg}")
        
        try:
            response = agent.respond(user_msg)
            print(f"\nAgent: {response}")
            
            # Print trace info
            trace = agent.last_trace
            print(f"\nTrace:")
            print(f"  - Order lookup called: {trace.get('order_lookup_called')}")
            print(f"  - Retrieved sources: {len(trace.get('retrieved_sources', []))} sources")
            if trace.get('retrieved_sources'):
                for src in trace['retrieved_sources'][:3]:
                    print(f"    - {src.get('filename')} → {src.get('heading')} (score: {src.get('score'):.4f})")
            print(f"  - Conflict detected: {trace.get('conflict_detected')}")
            
        except Exception as e:
            print(f"\nERROR: {e}")
            import traceback
            traceback.print_exc()


def main():
    """Load visible-cases.json and run some key tests."""
    
    with open("evaluation/visible-cases.json", "r") as f:
        data = json.load(f)
    
    # Test a few key cases
    test_ids = [
        "standard-return-window",
        "trailplus-return-window",
        "final-sale-damaged-exception",
        "canada-multiturn",
        "genuine-active-source-conflict",
    ]
    
    for case in data["cases"]:
        if case["id"] not in test_ids:
            continue
        
        test_case(
            case["id"],
            case["messages"],
            case["expect"],
        )


if __name__ == "__main__":
    main()
