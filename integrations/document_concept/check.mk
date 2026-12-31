PYTHON ?= python3
.PHONY: check-document-concept
check-document-concept:
	$(PYTHON) -B integrations/document_concept/verify.py
