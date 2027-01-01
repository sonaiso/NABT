# Current proof authority and sole NTP boundary; no runtime source replacement.
.PHONY: lafz-binary-proof lafz-binary-test lafz-semantic-native
lafz-binary-proof:
	cd formal && $(LAKE) build Nabt
	cd formal && $(LAKE) env $(PYTHON) ../tools/check_a116_packing_refinement.py --check-mutation --output "$(abspath $(EVIDENCE_DIR))/lafz-packing-binding.json"
	cd formal && PYTHONPATH=../src:.. $(LAKE) env $(PYTHON) ../tools/check_a116_unpack_refinement.py --check-mutation --check-comparison --output "$(abspath $(EVIDENCE_DIR))/lafz-unpacking-binding.json"
	PYTHONPATH=src:. $(PYTHON) -m tools.check_lafz_raw_cells --lake $(LAKE) --output $(EVIDENCE_DIR)/lafz-raw-conformance
	$(PYTHON) tools/check_axioms.py --lake $(LAKE) --output $(EVIDENCE_DIR)/lafz-axioms.json

lafz-binary-test: lafz-binary-proof
	PYTHONPATH=src:. $(PYTHON) -m unittest tests.test_lafz_build_gate tests.test_a116_packing_refinement tests.test_a116_unpack_refinement tests.test_lafz_raw_cells tests.test_lafz_semantic_projection tests.test_orchestration_semantic_projection tests.test_ntp_lafz_cells tests.test_semantic_projection_residuals.SemanticResiduals -v

lafz-semantic-native:
	cd formal && $(LAKE) build linguisticTruth lexicalDenotation
	PYTHONPATH=src:. NABT_RUN_RESIDUALS_NATIVE=1 $(PYTHON) -m unittest tests.test_semantic_projection_residuals.NativeSemanticResiduals -v
	PYTHONPATH=src:. NABT_RUN_SIGNED_SUPPORT_NATIVE=1 NABT_TYPED_SUPPORT_GATEWAY_LIVE=1 $(PYTHON) -m unittest tests.test_signed_support_certificate tests.test_fde_typed_support -v

check: lafz-binary-test lafz-semantic-native
io-gateway-native: lafz-binary-test lafz-semantic-native
