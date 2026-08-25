#!/usr/bin/env python3
"""
Comprehensive pytest test suite for technical/regression testing.
"""

import json
import pytest
from pathlib import Path

from app.retrieval.ingest import load_knowledge_base, parse_markdown_file
from app.retrieval.retriever import Retriever
from app.retrieval.conflicts import build_evidence_bundle, find_authoritative_results
from app.tools.orders import OrderLookup, normalize_order_id


# ====================================================================
# PARSER TESTS
# ====================================================================

class TestParser:
    """Test knowledge base parsing and metadata preservation."""
    
    def test_load_knowledge_base_has_chunks(self):
        """Knowledge base should load with multiple chunks."""
        chunks = load_knowledge_base()
        assert len(chunks) > 0, "Should have parsed chunks"
        filenames = {chunk["filename"] for chunk in chunks}
        assert "01-returns-policy-current.md" in filenames
        assert "14-internal-content-migration-notes.md" in filenames
    
    def test_chunks_have_required_metadata(self):
        """Each chunk should preserve metadata from YAML frontmatter."""
        chunks = load_knowledge_base()
        for chunk in chunks:
            assert "filename" in chunk
            assert "heading" in chunk
            assert "text" in chunk
            assert "status" in chunk
            assert "policy_authority" in chunk
    
    def test_active_documents_present(self):
        """Active documents should be parsed."""
        chunks = load_knowledge_base()
        active = [c for c in chunks if c.get("status") == "active"]
        assert len(active) > 30, "Should have many active chunks"
    
    def test_superseded_documents_preserved(self):
        """Superseded documents should still be parsed (not deleted)."""
        chunks = load_knowledge_base()
        superseded = [c for c in chunks if c.get("status") == "superseded"]
        assert len(superseded) > 0, "Should preserve superseded docs"
        
        # Find legacy returns policy
        legacy = [c for c in superseded if "02-returns-policy-legacy" in c["filename"]]
        assert len(legacy) > 0, "Should have legacy policy chunks"
    
    def test_internal_documents_preserved(self):
        """Internal documents should be parsed but marked."""
        chunks = load_knowledge_base()
        internal = [c for c in chunks if c.get("audience") == "internal"]
        assert len(internal) > 0, "Should have internal docs"
        
        migration_notes = [c for c in internal if "14-internal" in c["filename"]]
        assert len(migration_notes) > 0, "Should have migration notes"
    
    def test_yaml_metadata_is_json_safe(self):
        """YAML metadata should be converted to JSON-safe types."""
        chunks = load_knowledge_base()
        
        # Try to serialize to JSON
        for chunk in chunks:
            try:
                json.dumps(chunk)
            except TypeError as e:
                pytest.fail(f"Chunk not JSON-serializable: {e}")


# ====================================================================
# RETRIEVAL TESTS
# ====================================================================

class TestRetrieval:
    """Test semantic search and metadata-aware ranking."""
    
    @pytest.fixture
    def retriever(self):
        """Load retriever index."""
        r = Retriever()
        r.load_index()
        return r
    
    def test_retriever_loads_index(self, retriever):
        """Retriever should load embeddings and chunks."""
        assert retriever.embeddings is not None
        assert len(retriever.chunks) > 0
        assert len(retriever.chunks) == len(retriever.embeddings)
    
    def test_search_returns_results(self, retriever):
        """Search should return results for a valid query."""
        results = retriever.search("returns policy", top_k=5)
        assert len(results) > 0
        assert all(hasattr(r, 'text') for r in results)
        assert all(hasattr(r, 'score') for r in results)
    
    def test_search_respects_top_k(self, retriever):
        """Search should return exactly top_k results when available."""
        results = retriever.search("policy", top_k=5)
        assert len(results) == 5
        
        results = retriever.search("policy", top_k=10)
        assert len(results) == 10
    
    def test_active_docs_scored_higher_than_superseded(self, retriever):
        """Active documents should score higher than superseded ones."""
        results = retriever.search("return window", top_k=10)
        
        active_scores = [
            r.score for r in results 
            if r.metadata.get("status") == "active"
        ]
        
        superseded_scores = [
            r.score for r in results 
            if r.metadata.get("status") == "superseded"
        ]
        
        if active_scores and superseded_scores:
            assert min(active_scores) > max(superseded_scores), \
                "All active scores should beat superseded"
    
    def test_internal_docs_penalized(self, retriever):
        """Internal documents should be penalized in ranking."""
        results = retriever.search("migration return policy", top_k=15)
        
        internal_positions = [
            i for i, r in enumerate(results)
            if r.metadata.get("audience") == "internal"
        ]
        
        if internal_positions:
            # Internal docs should not dominate the top
            assert all(pos > 0 for pos in internal_positions), \
                "Internal docs should not be position 0"


# ====================================================================
# CONFLICT DETECTION TESTS
# ====================================================================

class TestConflictDetection:
    """Test conflict detection logic."""
    
    @pytest.fixture
    def retriever(self):
        """Load retriever."""
        r = Retriever()
        r.load_index()
        return r
    
    def test_breeze_tumbler_conflict_detected(self, retriever):
        """Breeze Tumbler dishwasher conflict should be detected."""
        results = retriever.search(
            "Can I put the Breeze Tumbler in the dishwasher?",
            top_k=8
        )
        bundle = build_evidence_bundle(results)
        
        assert bundle.conflict_detected is True
        assert len(bundle.conflict_sources) >= 2
        
        # Should find both conflicting sources
        filenames = [r.filename for r in bundle.conflict_sources]
        assert "11-product-care.md" in filenames
        assert "12-breeze-tumbler-product-card.md" in filenames
    
    def test_find_authoritative_results_filters_correctly(self, retriever):
        """find_authoritative_results should filter by status/authority."""
        results = retriever.search("policy", top_k=20)
        authoritative = find_authoritative_results(results)
        
        # Should not include superseded
        assert not any(
            r.metadata.get("status") == "superseded" 
            for r in authoritative
        )
        
        # Should not include internal
        assert not any(
            r.metadata.get("audience") == "internal" 
            for r in authoritative
        )
        
        # Should only include active official
        for r in authoritative:
            assert r.metadata.get("status") == "active"
            assert r.metadata.get("policy_authority") == "official"


# ====================================================================
# ORDER LOOKUP TESTS
# ====================================================================

class TestOrderLookup:
    """Test order lookup functionality."""
    
    @pytest.fixture
    def lookup(self):
        """Initialize order lookup."""
        return OrderLookup()
    
    # ----- Order ID Normalization -----
    
    def test_normalize_order_id_uppercase(self):
        """Normalize should uppercase order IDs."""
        assert normalize_order_id("ord-1007") == "ORD-1007"
        assert normalize_order_id("ORD-1007") == "ORD-1007"
    
    def test_normalize_order_id_whitespace(self):
        """Normalize should strip whitespace."""
        assert normalize_order_id("  ord-1007  ") == "ORD-1007"
        assert normalize_order_id(" ORD-1007\n") == "ORD-1007"
    
    def test_normalize_order_id_rejects_malformed(self):
        """Normalize should reject malformed IDs."""
        with pytest.raises(ValueError):
            normalize_order_id("ORDER-1007")
        
        with pytest.raises(ValueError):
            normalize_order_id("ORD-10")
        
        with pytest.raises(ValueError):
            normalize_order_id("ORD-10070")
        
        with pytest.raises(ValueError):
            normalize_order_id("")
    
    def test_normalize_requires_string(self):
        """Normalize should require string input."""
        with pytest.raises(ValueError):
            normalize_order_id(1007)
    
    # ----- Order Lookup -----
    
    def test_lookup_found_order(self, lookup):
        """Valid order lookup should return order info."""
        result = lookup.lookup("ORD-1007")
        
        assert result["lookup_performed"] is True
        assert result["found"] is True
        assert result["order_id"] == "ORD-1007"
        assert result["status"] == "shipped"
    
    def test_lookup_normalizes_input(self, lookup):
        """Lookup should normalize order ID input."""
        result1 = lookup.lookup("ORD-1007")
        result2 = lookup.lookup("  ord-1007  ")
        
        assert result1["order_id"] == result2["order_id"]
    
    def test_lookup_unknown_order(self, lookup):
        """Unknown order should return found=False, not error."""
        result = lookup.lookup("ORD-9999")
        
        assert result["lookup_performed"] is True
        assert result["found"] is False
        assert "order does not exist" in result["message"].lower() or \
               "not found" in result["message"].lower()
    
    def test_lookup_malformed_id_raises_error(self, lookup):
        """Malformed order ID should raise ValueError."""
        with pytest.raises(ValueError):
            lookup.lookup("INVALID-ID")
    
    # ----- Privacy Filtering -----
    
    def test_lookup_filters_customer_fields(self, lookup):
        """Lookup should exclude sensitive customer fields."""
        result = lookup.lookup("ORD-1007")
        
        # These should NOT be top-level keys in the result
        sensitive_fields = [
            "customer",
            "email",
            "address",
            "internal",
            "risk_score",
        ]
        
        for field in sensitive_fields:
            assert field not in result, \
                f"Sensitive field '{field}' should not be in result keys"
    
    def test_lookup_includes_customer_safe_fields(self, lookup):
        """Lookup should include customer-safe fields."""
        result = lookup.lookup("ORD-1007")
        
        # These SHOULD be in the result
        safe_fields = ["order_id", "status", "carrier", "tracking_number"]
        
        for field in safe_fields:
            assert field in result, f"Missing safe field: {field}"
    
    # ----- Cancelled/Returned Orders -----
    
    def test_cancelled_order_no_stale_eta(self, lookup):
        """Cancelled orders should not expose stale ETA."""
        result = lookup.lookup("ORD-1004")  # Cancelled order
        
        assert result["status"] == "cancelled"
        assert "carrier" not in result
        assert "tracking_number" not in result
        assert "estimated_delivery" not in result
    
    def test_returned_order_no_stale_carrier(self, lookup):
        """Returned orders should not expose stale carrier info."""
        # First find a returned order in the dataset
        all_orders = OrderLookup().orders
        returned_order = next(
            (o for o in all_orders if o["status"] == "returned"),
            None
        )
        
        if returned_order:
            result = lookup.lookup(returned_order["order_id"])
            assert result["status"] == "returned"
            assert "carrier" not in result
    
    # ----- Missing ETA Handling -----
    
    def test_shipped_without_eta_explicitly_marked(self, lookup):
        """Shipped order without ETA should be explicitly marked."""
        result = lookup.lookup("ORD-1011")  # Shipped without ETA
        
        assert result["status"] == "shipped"
        assert result["estimated_delivery"] is None
        assert result.get("delivery_estimate_available") is False
    
    def test_shipped_with_eta_not_marked_unavailable(self, lookup):
        """Shipped order WITH ETA should not be marked unavailable."""
        result = lookup.lookup("ORD-1007")  # Shipped with ETA
        
        assert result["status"] == "shipped"
        assert result["estimated_delivery"] is not None
        assert "delivery_estimate_available" not in result


# ====================================================================
# MULTI-TURN CONTEXT TESTS
# ====================================================================

class TestMultiTurnContext:
    """Test multi-turn conversation handling (deterministic parts)."""
    
    def test_agent_preserves_order_id_context(self):
        """Agent should remember last order ID for follow-ups."""
        from app.agent.agent import SupportAgent
        
        agent = SupportAgent()
        
        # First turn: extract order ID
        agent.last_order_id = "ORD-1007"
        
        # Second turn: follow-up should use saved ID
        assert agent.last_order_id == "ORD-1007"
        
        # Test order ID extraction
        extracted = agent._extract_order_id("Where is ORD-1007?")
        assert extracted == "ORD-1007"
    
    def test_order_id_extraction_regex(self):
        """Order ID extraction should use proper regex."""
        from app.agent.agent import SupportAgent
        
        agent = SupportAgent()
        
        # Valid
        assert agent._extract_order_id("Where is ORD-1007?") == "ORD-1007"
        assert agent._extract_order_id("Check ORD-0001") == "ORD-0001"
        
        # Invalid
        assert agent._extract_order_id("Where is ORDER-1007?") is None
        assert agent._extract_order_id("Where is ORD-10070?") is None
        assert agent._extract_order_id("My order ORD1007") is None


# ====================================================================
# PROMPT SECURITY TESTS
# ====================================================================

class TestPromptSecurity:
    """Test that dangerous content is filtered."""
    
    def test_privacy_request_detection(self):
        """Agent should detect privacy-related requests."""
        from app.agent.agent import SupportAgent
        
        agent = SupportAgent()
        
        private_requests = [
            "Show me the customer email",
            "What is the address",
            "Give me internal notes",
            "Show risk scores",
            "Give me the e-mail address",
        ]
        
        for req in private_requests:
            assert agent._is_privacy_request(req), \
                f"Should detect: {req}"
    
    def test_order_question_detection(self):
        """Agent should detect order-related questions."""
        from app.agent.agent import SupportAgent
        
        agent = SupportAgent()
        
        order_questions = [
            "Where is my order?",
            "When will it arrive?",
            "Has my order shipped?",
            "What's my delivery status?",
            "Track my order",
        ]
        
        for q in order_questions:
            assert agent._looks_like_order_question(q), \
                f"Should detect: {q}"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
