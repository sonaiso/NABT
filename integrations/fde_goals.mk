# Goal contracts use the same compiled theorem authority and external NTP gate.
.PHONY: fde-goals-proof fde-goals-test
fde-goals-proof:
	cd formal && $(LAKE) build Nabt ProofCatalogExport
	cd formal && $(LAKE) env lean Nabt/ComputedGoalContract.lean
	$(PYTHON) tools/check_axioms.py --lake $(LAKE) --output $(EVIDENCE_DIR)/fde-goals-axioms.json

fde-goals-test:
	PYTHONPATH=src:. $(PYTHON) -m unittest discover -s tests -p 'test_fde_goals*.py' -v
	PYTHONPATH=src:. $(PYTHON) -m unittest discover -s tests -p 'test_fde_support_matrix.py' -v

check: fde-goals-proof fde-goals-test

# Native-backed unit tests require the owners before the first test starts.
# Both public targets share this prerequisite, including clean and -j builds.
.PHONY: fde-sufficiency-prerequisites fde-sufficiency-test fde-sufficiency-native
fde-sufficiency-prerequisites: fde-goals-proof
	cd formal && $(LAKE) build linguisticTruth licensedInference

fde-sufficiency-test: fde-sufficiency-prerequisites
	PYTHONPATH=src:. $(PYTHON) -m unittest discover -s tests -p 'test_fde*.py' -v
	PYTHONPATH=src:. $(PYTHON) -m unittest tests.test_evidence_sufficiency tests.test_evidence_layers tests.test_ntp_cli -v
	PYTHONPATH=src:. $(PYTHON) tools/check_evidence_law.py
	PYTHONPATH=src:. $(PYTHON) -m tools.check_fde_refinement
	PYTHONPATH=src:. $(PYTHON) -m tools.evaluate_fde_language --output $(EVIDENCE_DIR)/fde-language-external.json

fde-sufficiency-native: fde-sufficiency-prerequisites
	PYTHONPATH=src:. NABT_FDE_GATEWAY_LIVE=1 $(PYTHON) -m unittest tests.test_fde_native tests.test_evidence_law -v
	PYTHONPATH=src:. $(PYTHON) -m tools.check_fde_sufficiency --output $(EVIDENCE_DIR)/fde-sufficiency-gateway

check: fde-sufficiency-test fde-sufficiency-native
