# =============================================================================
# Mentorship Marketplace — Makefile
# =============================================================================
# Targets:
#   make build     Build the Docker image
#   make run       Run the full pipeline (ingest → model → validate → analyse)
#   make validate  Run data quality checks only (requires a built warehouse)
#   make clean     Remove the generated warehouse file
#   make rebuild   clean + build (force fresh image)
#   make all       build + run  (default end-to-end flow)
#
# Usage:
#   make              # same as: make all
#   make build
#   make run
#   make validate
# =============================================================================

IMAGE_NAME  := mentorship-etl
DATA_DIR    := $(shell pwd)/data

# Coloured output helpers
BOLD  := \033[1m
RESET := \033[0m
GREEN := \033[32m
CYAN  := \033[36m

.DEFAULT_GOAL := all

# -----------------------------------------------------------------------------
.PHONY: all
all: build run

# -----------------------------------------------------------------------------
.PHONY: build
build:
	@echo "$(BOLD)$(CYAN)▶ Building Docker image: $(IMAGE_NAME)$(RESET)"
	docker build -t $(IMAGE_NAME) .
	@echo "$(GREEN)✓ Image built successfully$(RESET)"

# -----------------------------------------------------------------------------
# Mount data/ as a volume so warehouse.duckdb is written to the host.
# The raw files inside the image are used; the output lands on your machine.
.PHONY: run
run:
	@echo "$(BOLD)$(CYAN)▶ Running pipeline$(RESET)"
	docker run --rm \
		-v "$(DATA_DIR):/app/data" \
		$(IMAGE_NAME)

# -----------------------------------------------------------------------------
# Run just the quality checks against an existing warehouse.
# Passes --validate-only so main.py skips re-ingestion.
.PHONY: validate
validate:
	@echo "$(BOLD)$(CYAN)▶ Running data quality checks$(RESET)"
	docker run --rm \
		-v "$(DATA_DIR):/app/data" \
		$(IMAGE_NAME) \
		python src/main.py --validate-only

# -----------------------------------------------------------------------------
.PHONY: clean
clean:
	@echo "$(BOLD)$(CYAN)▶ Removing generated warehouse$(RESET)"
	rm -f data/warehouse.duckdb data/warehouse.duckdb.wal
	@echo "$(GREEN)✓ Cleaned$(RESET)"

# -----------------------------------------------------------------------------
.PHONY: rebuild
rebuild: clean build
