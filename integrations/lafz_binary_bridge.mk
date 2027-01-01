# Current proof authority and sole NTP boundary; no runtime source replacement.
.PHONY: lafz-binary-proof lafz-binary-test
lafz-binary-proof:
	cd formal && $(LAKE) build Nabt
	cd formal && $(LAKE) env $(PYTHON) ../tools/check_a116_packing_refinement.py --check-mutation --output "$(abspath $(EVIDENCE_DIR))/lafz-packing-binding.json"
	PYTHONPATH=src:. $(PYTHON) -m tools.check_lafz_raw_cells --lake $(LAKE) --output $(EVIDENCE_DIR)/lafz-raw-conformance
	$(PYTHON) tools/check_axioms.py --lake $(LAKE) --output $(EVIDENCE_DIR)/lafz-axioms.json

lafz-binary-test: lafz-binary-proof
	PYTHONPATH=src:. $(PYTHON) -m unittest tests.test_lafz_build_gate tests.test_a116_packing_refinement tests.test_lafz_raw_cells tests.test_lafz_semantic_projection tests.test_orchestration_semantic_projection tests.test_ntp_lafz_cells -v

check: lafz-binary-test
io-gateway-native: lafz-binary-test
