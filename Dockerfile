# =============================================================================
# Mentorship Marketplace — Data Pipeline
# =============================================================================
# Build:  docker build -t mentorship-etl .
# Run:    docker run --rm -v $(pwd)/data:/app/data mentorship-etl
# =============================================================================

FROM python:3.11-slim

# --- System hygiene ---
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

# --- Install Python dependencies first (layer cache friendly) ---
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# --- Copy source code and SQL models ---
# src/ contains main.py, config.py, and all sub-packages
# models/ contains the dbt-style SQL files executed by ModelBuilder
COPY src/     ./src/
COPY models/  ./models/

# --- Copy raw data into the image.
#     The data/raw/ directory is baked in so the image is fully self-contained.
#     The data/ directory is also declared as a VOLUME so that when a host
#     mount is provided (via -v), the generated warehouse.duckdb is written
#     back to the host instead of being lost when the container exits.
COPY data/raw/ ./data/raw/

VOLUME ["/app/data"]

# --- Default: run the full pipeline ---
CMD ["python", "src/main.py"]
