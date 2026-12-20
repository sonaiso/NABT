PYTHON ?= python3
.PHONY: check-takmil
check-takmil:
	$(PYTHON) -B integrations/takmil/verify.py
