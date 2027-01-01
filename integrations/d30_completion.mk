# Exact known-target arithmetic through the existing NTP boundary.
.PHONY: d30-completion-check
.NOTPARALLEL: d30-completion-check
d30-completion-check: proof-catalog
	cd formal && $(LAKE) build d30Completion
	test -x $(CURDIR)/formal/.lake/build/bin/d30Completion
	PYTHONPATH=src:. NABT_REQUIRE_D30_NATIVE=1 $(PYTHON) -B -m unittest tests.test_ntp_d30_completion -v
	PYTHONPATH=src:. $(PYTHON) -B -m tools.ntp run --request examples/io_gateway/d30_completion.json --output $(EVIDENCE_DIR)/d30-completion.json
	PYTHONPATH=src:. $(PYTHON) -B -m tools.ntp verify --request examples/io_gateway/d30_completion.json --receipt $(EVIDENCE_DIR)/d30-completion.json --output $(EVIDENCE_DIR)/d30-completion-verification.json

check io-gateway-native: d30-completion-check
