# ThesisLens

**ThesisLens** helps Metropolia students, researchers, and RDI staff explore existing Metropolia theses, discover topic clusters, and spot underexplored research directions—backed by real metadata from [Theseus.fi](https://www.theseus.fi) and local-first AI.


---

## Quick Setup

### 1. Create a virtual environment & install dependencies
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 2. Configure environment variables
```bash
cp .env.example .env
```

### 3. Harvest Metropolia thesis metadata
```bash
python scripts/harvest.py --from-date 2024-01-01 --until-date 2026-11-23 --target-per-lang 1059 --max-records 8000
```

### 4. Generate embeddings & 2D clusters
```bash
python scripts/build_embeddings.py --clusters 8
```

### 5. Run the Flask application
```bash
HF_HUB_OFFLINE=1 python run.py
```
Open `http://127.0.0.1:5000` in your browser.

---

## Running Tests
```bash
pytest -v
```

---

## Documentation
Detailed technical notes are available in [`docs/`](docs/):
- [`docs/PRODUCT_VISION.md`](docs/PRODUCT_VISION.md)
- [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md)
- [`docs/THESEUS_API.md`](docs/THESEUS_API.md)
- [`docs/DATABASE_SCHEMA.md`](docs/DATABASE_SCHEMA.md)
- [`docs/NORMALIZATION.md`](docs/NORMALIZATION.md)
- [`docs/TESTING.md`](docs/TESTING.md)
