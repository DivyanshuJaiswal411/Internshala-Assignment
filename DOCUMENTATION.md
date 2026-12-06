# Automated Product Excel Updater

## Overview
This solution automates the process of updating a Product Catalogue Excel file (`Product Details XL.xls`) using data from a Farmer Extract Excel file (`Farmer Extract XL.xls`). The system intelligently matches products even when names differ in spelling, wording, or sequence.

## Files
| File | Description |
|------|-------------|
| `Product Details XL.xls` | Original product catalogue (814 rows, 516 unique products) |
| `Farmer Extract XL.xls` | Farmer delivery data with updated pricing (9 rows) |
| `Product Details XL Updated.xlsx` | **Output** - Updated product catalogue |
| `update_products.py` | Main automation script |
| `matching_report.json` | Detailed matching report (machine-readable) |
| `matching_report.txt` | Human-readable matching report |
| `DOCUMENTATION.md` | This file |

## Requirements
- Python 3.8+
- pandas
- openpyxl
- xlrd

Install dependencies:
```bash
pip install pandas openpyxl xlrd
```

## Execution
```bash
python update_products.py
```

## Matching Algorithm

### 1. Name Normalization
- Convert to lowercase
- Remove special characters (keep alphanumeric + spaces)
- Collapse multiple spaces
- Remove stop words: `natural, organic, fresh, desi, native, traditional, certified, zero, residue, discounted, refund, glass, jar, return, rs, kg, gm, ml, ltr, liter, piece, pc, pack, bundle`

### 2. Multi-Strategy Scoring
| Strategy | Weight | Description |
|----------|--------|-------------|
| Jaccard Similarity | 50% | Token overlap between normalized names |
| Sequence Similarity | 30% | Character-level sequence matching (difflib) |
| Substring Match | 20% | Bonus if one name contains the other |
| Category Match | +10% | Bonus if product categories align |

### 3. Decision Logic
- **Matched**: Combined score ≥ 0.60 AND clear winner (gap > 0.15 to 2nd best)
- **Ambiguous**: Top 2 scores within 0.15 of each other (requires manual review)
- **Unmatched**: Best score < 0.60 (product likely not in catalogue)

## Results Summary (Current Run)

| Category | Count | Details |
|----------|-------|---------|
| **Matched** | 4 | Palak, Yellow Capsicum, Raw Banana, Papaya |
| **Ambiguous** | 1 | Rose Apple (two pack sizes: 0.5kg & 1kg) |
| **Unmatched** | 4 | Cauliflower, Lettuce Green, Mint Leaves, Beetroot Ooty |

### Matched Products Detail
| Farmer Product | Matched Catalogue Item | Price | MRP | Stock + |
|----------------|------------------------|-------|-----|---------|
| Palak | Palak / Spinach - Natural | 29 | 30 | +45 |
| Yellow Capsicum | Yellow Capsicum - Natural (250gm) | 55 | 55 | +2 |
| Raw Banana | Raw Banana (For Curry) - Natural | 21 | 25 | +4 |
| Papaya | Papaya - 950-1050 gm | 55 | 55 | +5 |

### Ambiguous Match (Requires Review)
**Rose Apple** matches two child variants with equal scores:
- Rose Apple/Panneer - Natural - आधा किलो (0.5kg)
- Rose Apple/Panneer - Natural - एक किलो (1kg)

**Action needed**: Choose correct pack size based on farmer delivery unit (kg) or split proportionally.

### Unmatched Products
These products don't exist in the catalogue:
1. **Cauliflower, 1 pc** - No cauliflower products in catalogue
2. **Lettuce Green** - No lettuce products in catalogue  
3. **Mint Leaves** - No mint products (closest: Coriander Leaves)
4. **Beetroot Ooty** - No plain beetroot (closest: Beetroot Kanji drink)

**Action needed**: Add these products to catalogue or verify product names.

## Updates Applied
For each matched product:
- **Sale Price** → Overwrites `price` column
- **MRP** → Overwrites `mrp_price` column
- **Stock Quantity** → Adds `Delivered Qnty` to existing `stock`

All other fields preserved: `product_id`, `parent_product_name`, `child_product_name`, `item_code`, `quantity`, `unit`, `type`, `Category`, `Sub-category`, `Brand`, `Status`

## Reusability
The script is designed for repeated use:
1. Replace `Farmer Extract XL.xls` with new farmer data
2. Run `python update_products.py`
3. Review `matching_report.txt` for any ambiguous/unmatched items
4. Use updated `Product Details XL Updated.xlsx` as new master

## Configuration
Adjust matching threshold in `update_products.py`:
```python
matched, ambiguous, unmatched = match_products(farmer_products, product_df, threshold=0.6)
```
- Lower threshold (e.g., 0.5): More matches, higher false positive risk
- Higher threshold (e.g., 0.7): Fewer matches, higher precision

## Output Format
The updated file is saved as `.xlsx` (modern Excel format) for better compatibility. The original `.xls` format is not supported for writing by openpyxl.

## Troubleshooting
| Issue | Solution |
|-------|----------|
| "No engine for filetype: 'xls'" | Output uses `.xlsx`; ensure openpyxl is installed |
| Encoding errors | Script uses UTF-8; ensure terminal supports UTF-8 |
| Too many ambiguous matches | Increase threshold or add more stop words to normalization |
| Products not matching | Check normalization - add domain-specific stop words |

## Extending the Solution
To add new matching strategies, modify the `match_products()` function:
- Add phonetic matching (Soundex/Metaphone) for similar-sounding names
- Add semantic matching using word embeddings
- Add SKU/barcode matching if available in both files
- Add unit/quantity aware matching for pack size alignment

## License
Internal use only.