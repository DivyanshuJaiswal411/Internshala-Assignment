# Product Catalogue Updater

[![Python](https://img.shields.io/badge/Python-3.10%2B-blue)](https://python.org)
[![Tests](https://img.shields.io/badge/Tests-35%20passing-brightgreen)](#testing)
[![Architecture](https://img.shields.io/badge/Architecture-Clean%20%2B%20Hexagonal-orange)](#architecture)
[![License](https://img.shields.io/badge/License-MIT-green)](#license)

Automated solution to update a product catalogue Excel using farmer extract data with **intelligent fuzzy matching**, **unit conversion**, **ambiguity detection**, and **full audit trail**.

---

## 🎯 Problem Statement

Update `Product Details XL.xls` (814 rows, 516 unique products) using `Farmer Extract XL.xls` (9 rows) with:
- **Sale Price** → Overwrite existing price
- **MRP** → Overwrite existing MRP
- **Stock Quantity** → Add delivered quantity to existing stock

**Challenge**: Product names differ in spelling, wording, sequence, and units across files.

---

## 🚀 Quick Start

```bash
# Clone and setup
git clone https://github.com/DivyanshuJaiswal411/Internshala-Assignment.git
cd Internshala-Assignment
pip install -r requirements.txt

# Run (uses default file paths)
python -m src.main

# Custom threshold and formats
python -m src.main --threshold 0.7 --formats xlsx,json,html

# Dry run (no files saved)
python -m src.main --dry-run
```

---

## 📊 Results Summary

| Metric | Count |
|--------|-------|
| Farmer Products Processed | 9 |
| ✅ Successfully Matched | 3 |
| ⚠️ Ambiguous (Review) | 1 |
| ❌ Unmatched | 4 |
| 📝 Updates Applied | 3 |

### Updated Products

| Product | Old Price → New | Old MRP → New | Stock Change |
|---------|-----------------|---------------|--------------|
| Palak / Spinach - Natural | ₹100 → **₹29** | ₹120 → **₹30** | 1260 → **1305** (+45) |
| Yellow Capsicum - Natural (250g) | ₹69 → **₹55** | ₹70 → **₹55** | 12000 → **14000** (+2000g) |
| Raw Banana (For Curry) - Natural | ₹25 → **₹21** | ₹25 → **₹25** | 25 → **29** (+4) |

### Special Cases Handled

| Product | Status | Reason |
|---------|--------|--------|
| **Rose Apple** | ⚠️ Ambiguous | Two pack sizes (500g & 1kg) with equal scores |
| **Papaya** | ❌ Skipped | Unit mismatch: catalogue=Piece, farmer=kg |
| **Cauliflower, Lettuce, Mint, Beetroot** | ❌ Unmatched | Not in catalogue |

---

## 🏗️ Architecture

Clean Architecture + Hexagonal (Ports & Adapters) for maintainability and testability:

```
src/
├── main.py                    # Composition root (CLI)
├── domain/                    # Core business logic (no external deps)
│   ├── entities.py           # Value Objects, Entities, MatchResult
│   ├── interfaces.py         # Ports (Repository, Engine, Reports)
│   └── exceptions.py         # Domain exceptions
├── use_cases/                # Application business rules
│   ├── match_products.py
│   ├── update_products.py
│   └── generate_reports.py
├── adapters/                 # Implementations
│   ├── excel_catalogue_repository.py
│   ├── excel_farmer_reader.py
│   ├── matching_engine.py    # RapidFuzz + Jaccard + Sequence + Category
│   └── report_generators.py  # JSON, Excel, HTML
└── infrastructure/           # Config, Logging
    ├── config.py
    └── logging.py
```

### Key Design Decisions

| Layer | Responsibility | Example |
|-------|----------------|---------|
| **Domain** | Pure business logic, entities, rules | `CatalogueProduct.update_from_farmer()` |
| **Use Cases** | Orchestrate domain objects | `MatchProductsUseCase.execute()` |
| **Adapters** | External I/O implementations | `ExcelCatalogueRepository`, `MatchingEngineImpl` |
| **Infrastructure** | Config, logging, DI | `ConfigLoader`, `setup_logging()` |

---

## 🔍 Matching Algorithm

Ensemble of 5 algorithms with weighted scoring:

| Algorithm | Weight | Purpose |
|-----------|--------|---------|
| **RapidFuzz WRatio** | 35% | State-of-the-art fuzzy matching (handles typos) |
| **Token Jaccard** | 20% | Word overlap similarity |
| **Character Bigram Jaccard** | 15% | Handles partial words/typos |
| **SequenceMatcher** | 15% | Subsequence alignment |
| **Substring Match** | 15% | Boost if one name contains the other |
| **Category Bonus** | +10% | Category alignment bonus |

### Decision Logic

```python
if combined_score < threshold (0.65):
    status = UNMATCHED
elif best - second_best < ambiguity_margin (0.15):
    status = AMBIGUOUS  # Requires manual review
else:
    status = MATCHED
```

---

## 📁 Output Files

| File | Description |
|------|-------------|
| `output/Product Details XL Updated.xlsx` | **Main deliverable** - Updated catalogue |
| `output/Product Details XL Updated_report.xlsx` | 5-sheet Excel report (Summary, Matched, Ambiguous, Unmatched, Audit Trail) |
| `output/Product Details XL Updated_report.json` | Machine-readable JSON with full matching details |
| `output/Product Details XL Updated_report.html` | Interactive HTML report with visual score bars |

---

## 🧪 Testing

```bash
# Run all tests
python -m pytest tests/ -v

# With coverage
python -m pytest tests/ --cov=src --cov-report=html
```

**35 passing tests** covering:
- ✅ Domain entities (value objects, unit conversion, audit trail)
- ✅ Matching engine (exact, fuzzy, category bonus, ambiguity, substring)
- ✅ Use cases (match, update, report generation)

---

## ⚙️ Configuration

Via CLI, environment variables, or JSON config file:

```bash
# CLI options
python -m src.main \
  --threshold 0.7 \           # Matching threshold (0.0-1.0)
  --formats xlsx,json,html \  # Output formats
  --dry-run \                 # Test without saving
  -v                          # Verbose logging
```

**Environment Variables:**
```bash
MATCHING_THRESHOLD=0.65
AMBIGUITY_MARGIN=0.15
OUTPUT_FORMATS=xlsx,json,html
LOG_LEVEL=INFO
```

**JSON Config (`config.json`):**
```json
{
  "matching_threshold": 0.65,
  "ambiguity_margin": 0.15,
  "output_formats": ["xlsx", "json", "html"],
  "backup_original": true,
  "validate_units": true,
  "log_level": "INFO"
}
```

---

## 📦 Dependencies

| Package | Purpose |
|---------|---------|
| `pandas` | Excel I/O, data manipulation |
| `openpyxl` | Excel .xlsx read/write |
| `xlrd` | Legacy .xls read |
| `rapidfuzz` | High-performance fuzzy matching |
| `pytest` | Testing framework |

Install: `pip install -r requirements.txt`

---

## 🔄 Reusability

Designed for repeated use with new farmer extracts:

1. Replace `Farmer Extract XL.xls` with new data
2. Run `python -m src.main`
3. Review `output/*_report.*` for ambiguous/unmatched items
4. Use updated catalogue as new master

---

## 📄 License

MIT License - Feel free to use for your internship submission and beyond.

---

## 👨‍💻 Author

**Divyanshu Jaiswal**  
[GitHub](https://github.com/DivyanshuJaiswal411) | [LinkedIn](https://linkedin.com)

Built with Clean Architecture principles for the Internshala Assignment.