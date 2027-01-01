# Public check entry; historical Makefile remains unchanged for frozen replays.
.DEFAULT_GOAL := check
.NOTPARALLEL: check
include integrations/current_runtime_freeze.mk
include Makefile
include integrations/grammar_catalog.mk
include integrations/io_gateway.mk
include integrations/opencyc_slice.mk
include integrations/mashru_transfer.mk

include integrations/fde_goals.mk
include integrations/lafz_binary_bridge.mk
include integrations/d30_completion.mk
