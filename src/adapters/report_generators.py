"""
Adapters: Report Generators.
Implement ReportGenerator port for multiple output formats.
"""
from __future__ import annotations
from typing import Sequence, Dict, Any
from dataclasses import dataclass, asdict
from datetime import datetime
import json
import logging
from pathlib import Path

import pandas as pd

from src.domain import (
    ReportGenerator,
    MatchResult,
    ProductUpdate,
    MatchStatus,
    MatchCandidate,
    ReportGenerationError,
)

logger = logging.getLogger(__name__)


class JsonReportGenerator:
    """Generate machine-readable JSON report."""

    def generate(
        self,
        match_results: Sequence[MatchResult],
        updates: Sequence[ProductUpdate]
    ) -> bytes:
        report = {
            "metadata": {
                "generated_at": datetime.now().isoformat(),
                "version": "2.0",
                "generator": "ProductUpdater-JSON"
            },
            "summary": self._build_summary(match_results, updates),
            "matches": [self._match_to_dict(m) for m in match_results],
            "updates": [self._update_to_dict(u) for u in updates],
        }
        return json.dumps(report, indent=2, ensure_ascii=False).encode('utf-8')

    def _build_summary(self, results: Sequence[MatchResult], updates: Sequence[ProductUpdate]) -> Dict:
        return {
            "total_farmer_products": len(results),
            "matched": sum(1 for r in results if r.status == MatchStatus.MATCHED),
            "ambiguous": sum(1 for r in results if r.status == MatchStatus.AMBIGUOUS),
            "unmatched": sum(1 for r in results if r.status == MatchStatus.UNMATCHED),
            "errors": sum(1 for r in results if r.status == MatchStatus.ERROR),
            "total_updates_applied": len(updates),
            "fields_updated": {
                "price": sum(1 for u in updates if 'price' in u.changes),
                "mrp": sum(1 for u in updates if 'mrp' in u.changes),
                "stock": sum(1 for u in updates if 'stock' in u.changes),
            }
        }

    def _match_to_dict(self, match: MatchResult) -> Dict:
        fp = match.farmer_product
        base = {
            "farmer_product": {
                "name": fp.product_name.raw,
                "category": fp.category,
                "sale_price": fp.sale_price.amount,
                "mrp": fp.mrp.amount,
                "delivered_qty": fp.delivered_qty.value,
                "unit": fp.delivered_qty.unit,
            },
            "status": match.status.value,
            "match_quality": match.best_match.match_quality if match.best_match else None,
        }

        if match.best_match:
            cat = match.best_match.product
            base["matched_product"] = {
                "item_code": cat.item_code.value,
                "parent_name": cat.parent_product_name.raw,
                "child_name": cat.child_product_name.raw,
                "category": cat.category,
                "sub_category": cat.sub_category,
                "scores": {
                    "jaccard": match.best_match.jaccard_score,
                    "sequence": match.best_match.sequence_score,
                    "substring": match.best_match.substring_match,
                    "category_bonus": match.best_match.category_bonus,
                    "combined": match.best_match.combined_score,
                }
            }

        if match.alternatives:
            base["alternatives"] = [
                {
                    "item_code": c.product.item_code.value,
                    "parent_name": c.product.parent_product_name.raw,
                    "child_name": c.product.child_product_name.raw,
                    "combined_score": c.combined_score,
                }
                for c in match.alternatives
            ]

        if match.error:
            base["error"] = match.error

        return base

    def _serialize_value(self, value) -> Any:
        """Serialize value objects to JSON-compatible types."""
        if hasattr(value, 'amount'):  # Price
            return value.amount
        if hasattr(value, 'value'):  # Quantity
            return {"value": value.value, "unit": value.unit}
        if hasattr(value, 'raw'):  # ProductName
            return value.raw
        if isinstance(value, (int, float, str, bool)) or value is None:
            return value
        return str(value)

    def _update_to_dict(self, update: ProductUpdate) -> Dict:
        return {
            "item_code": update.item_code.value,
            "timestamp": update.timestamp.isoformat(),
            "changes": {
                k: {"from": self._serialize_value(v[0]), "to": self._serialize_value(v[1])}
                for k, v in update.changes.items()
            }
        }


class ExcelReportGenerator:
    """Generate human-readable Excel report with multiple sheets."""

    def generate(
        self,
        match_results: Sequence[MatchResult],
        updates: Sequence[ProductUpdate]
    ) -> bytes:
        from io import BytesIO

        buffer = BytesIO()
        with pd.ExcelWriter(buffer, engine='openpyxl') as writer:
            # Sheet 1: Summary
            summary_df = self._build_summary_df(match_results, updates)
            summary_df.to_excel(writer, sheet_name='Summary', index=False)

            # Sheet 2: Matched Products Detail
            matched_df = self._build_matched_df(match_results)
            matched_df.to_excel(writer, sheet_name='Matched', index=False)

            # Sheet 3: Ambiguous (Needs Review)
            ambiguous_df = self._build_ambiguous_df(match_results)
            ambiguous_df.to_excel(writer, sheet_name='Ambiguous_Review', index=False)

            # Sheet 4: Unmatched
            unmatched_df = self._build_unmatched_df(match_results)
            unmatched_df.to_excel(writer, sheet_name='Unmatched', index=False)

            # Sheet 5: Updates Audit Trail
            updates_df = self._build_updates_df(updates)
            updates_df.to_excel(writer, sheet_name='Audit_Trail', index=False)

        buffer.seek(0)
        return buffer.read()

    def _build_summary_df(self, results: Sequence[MatchResult], updates: Sequence[ProductUpdate]) -> pd.DataFrame:
        return pd.DataFrame([{
            "Metric": "Total Farmer Products",
            "Value": len(results)
        }, {
            "Metric": "Successfully Matched",
            "Value": sum(1 for r in results if r.status == MatchStatus.MATCHED)
        }, {
            "Metric": "Ambiguous (Review Required)",
            "Value": sum(1 for r in results if r.status == MatchStatus.AMBIGUOUS)
        }, {
            "Metric": "Unmatched",
            "Value": sum(1 for r in results if r.status == MatchStatus.UNMATCHED)
        }, {
            "Metric": "Errors",
            "Value": sum(1 for r in results if r.status == MatchStatus.ERROR)
        }, {
            "Metric": "Total Updates Applied",
            "Value": len(updates)
        }, {
            "Metric": "Price Updates",
            "Value": sum(1 for u in updates if 'price' in u.changes)
        }, {
            "Metric": "MRP Updates",
            "Value": sum(1 for u in updates if 'mrp' in u.changes)
        }, {
            "Metric": "Stock Updates",
            "Value": sum(1 for u in updates if 'stock' in u.changes)
        }])

    def _build_matched_df(self, results: Sequence[MatchResult]) -> pd.DataFrame:
        rows = []
        for m in results:
            if m.status != MatchStatus.MATCHED or not m.best_match:
                continue
            fp = m.farmer_product
            cat = m.best_match.product
            rows.append({
                "Farmer Product": fp.product_name.raw,
                "Farmer Category": fp.category,
                "Farmer Sale Price": fp.sale_price.amount,
                "Farmer MRP": fp.mrp.amount,
                "Farmer Delivered Qty": fp.delivered_qty.value,
                "Matched Item Code": cat.item_code.value,
                "Matched Parent Product": cat.parent_product_name.raw,
                "Matched Child Product": cat.child_product_name.raw,
                "Matched Category": cat.category,
                "Match Score (Combined)": round(m.best_match.combined_score, 4),
                "Match Quality": m.best_match.match_quality,
                "Jaccard Score": round(m.best_match.jaccard_score, 4),
                "RapidFuzz Score": round(m.best_match.sequence_score, 4),  # actually sequence
                "Substring Match": m.best_match.substring_match,
                "Category Bonus": m.best_match.category_bonus,
            })
        return pd.DataFrame(rows)

    def _build_ambiguous_df(self, results: Sequence[MatchResult]) -> pd.DataFrame:
        rows = []
        for m in results:
            if m.status != MatchStatus.AMBIGUOUS:
                continue
            fp = m.farmer_product
            for i, alt in enumerate([m.best_match] + list(m.alternatives)):
                if alt is None:
                    continue
                cat = alt.product
                rows.append({
                    "Farmer Product": fp.product_name.raw,
                    "Farmer Category": fp.category,
                    "Farmer Sale Price": fp.sale_price.amount,
                    "Farmer MRP": fp.mrp.amount,
                    "Candidate Rank": i + 1,
                    "Candidate Item Code": cat.item_code.value,
                    "Candidate Parent": cat.parent_product_name.raw,
                    "Candidate Child": cat.child_product_name.raw,
                    "Candidate Category": cat.category,
                    "Combined Score": round(alt.combined_score, 4),
                    "Match Quality": alt.match_quality,
                })
        return pd.DataFrame(rows)

    def _build_unmatched_df(self, results: Sequence[MatchResult]) -> pd.DataFrame:
        rows = []
        for m in results:
            if m.status != MatchStatus.UNMATCHED:
                continue
            fp = m.farmer_product
            rows.append({
                "Farmer Product": fp.product_name.raw,
                "Farmer Category": fp.category,
                "Farmer Sale Price": fp.sale_price.amount,
                "Farmer MRP": fp.mrp.amount,
                "Farmer Delivered Qty": fp.delivered_qty.value,
                "Note": "No catalogue match found above threshold"
            })
        return pd.DataFrame(rows)

    def _build_updates_df(self, updates: Sequence[ProductUpdate]) -> pd.DataFrame:
        rows = []
        for u in updates:
            for field, (old_val, new_val) in u.changes.items():
                rows.append({
                    "Item Code": u.item_code.value,
                    "Timestamp": u.timestamp.isoformat(),
                    "Field Changed": field,
                    "Old Value": str(old_val),
                    "New Value": str(new_val),
                })
        return pd.DataFrame(rows)


class HtmlReportGenerator:
    """Generate interactive HTML report with styling."""

    def generate(
        self,
        match_results: Sequence[MatchResult],
        updates: Sequence[ProductUpdate]
    ) -> bytes:
        html = self._build_html(match_results, updates)
        return html.encode('utf-8')

    def _build_html(self, results: Sequence[MatchResult], updates: Sequence[ProductUpdate]) -> str:
        matched = [r for r in results if r.status == MatchStatus.MATCHED]
        ambiguous = [r for r in results if r.status == MatchStatus.AMBIGUOUS]
        unmatched = [r for r in results if r.status == MatchStatus.UNMATCHED]
        errors = [r for r in results if r.status == MatchStatus.ERROR]

        return f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Product Matching Report</title>
    <style>
        * {{ box-sizing: border-box; }}
        body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; 
               line-height: 1.6; color: #1a1a2e; max-width: 1400px; margin: 0 auto; padding: 20px; }}
        h1 {{ color: #0f3460; border-bottom: 3px solid #e94560; padding-bottom: 10px; }}
        h2 {{ color: #16213e; margin-top: 40px; }}
        h3 {{ color: #1a1a2e; }}
        .summary-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); 
                         gap: 20px; margin: 20px 0; }}
        .summary-card {{ background: linear-gradient(135deg, #667eea 0%, #764ba2 100%); 
                         color: white; padding: 20px; border-radius: 12px; 
                         box-shadow: 0 4px 15px rgba(0,0,0,0.1); }}
        .summary-card.warning {{ background: linear-gradient(135deg, #f093fb 0%, #f5576c 100%); }}
        .summary-card.danger {{ background: linear-gradient(135deg, #ee0979 0%, #ff6a00 100%); }}
        .summary-value {{ font-size: 2.5em; font-weight: 700; }}
        .summary-label {{ font-size: 0.9em; opacity: 0.9; }}
        table {{ width: 100%; border-collapse: collapse; margin: 20px 0; font-size: 0.9em; }}
        th, td {{ padding: 12px; text-align: left; border-bottom: 1px solid #e0e0e0; }}
        th {{ background: #0f3460; color: white; position: sticky; top: 0; }}
        tr:hover {{ background: #f8f9fa; }}
        .status-matched {{ color: #27ae60; font-weight: 600; }}
        .status-ambiguous {{ color: #f39c12; font-weight: 600; }}
        .status-unmatched {{ color: #e74c3c; font-weight: 600; }}
        .status-error {{ color: #8e44ad; font-weight: 600; }}
        .quality-excellent {{ background: #d4edda; color: #155724; padding: 4px 8px; border-radius: 4px; }}
        .quality-good {{ background: #d1ecf1; color: #0c5460; padding: 4px 8px; border-radius: 4px; }}
        .quality-fair {{ background: #fff3cd; color: #856404; padding: 4px 8px; border-radius: 4px; }}
        .quality-poor {{ background: #f8d7da; color: #721c24; padding: 4px 8px; border-radius: 4px; }}
        .score-bar {{ background: #e0e0e0; border-radius: 10px; overflow: hidden; height: 20px; }}
        .score-fill {{ height: 100%; background: linear-gradient(90deg, #e74c3c, #f39c12, #27ae60); 
                       transition: width 0.3s; }}
        .section {{ margin-bottom: 40px; }}
        .meta {{ color: #666; font-size: 0.85em; margin-bottom: 30px; }}
        .badge {{ display: inline-block; padding: 2px 8px; border-radius: 12px; font-size: 0.75em; font-weight: 600; }}
        .badge-matched {{ background: #d4edda; color: #155724; }}
        .badge-ambiguous {{ background: #fff3cd; color: #856404; }}
        .badge-unmatched {{ background: #f8d7da; color: #721c24; }}
    </style>
</head>
<body>
    <h1>📊 Product Matching & Update Report</h1>
    <div class="meta">Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} | Version 2.0</div>

    <div class="summary-grid">
        <div class="summary-card">
            <div class="summary-value">{len(results)}</div>
            <div class="summary-label">Total Farmer Products</div>
        </div>
        <div class="summary-card">
            <div class="summary-value">{len(matched)}</div>
            <div class="summary-label">✅ Matched</div>
        </div>
        <div class="summary-card warning">
            <div class="summary-value">{len(ambiguous)}</div>
            <div class="summary-label">⚠️ Ambiguous (Review)</div>
        </div>
        <div class="summary-card danger">
            <div class="summary-value">{len(unmatched)}</div>
            <div class="summary-label">❌ Unmatched</div>
        </div>
        <div class="summary-card">
            <div class="summary-value">{len(updates)}</div>
            <div class="summary-label">📝 Updates Applied</div>
        </div>
    </div>

    {self._matched_section(matched)}
    {self._ambiguous_section(ambiguous)}
    {self._unmatched_section(unmatched)}
    {self._updates_section(updates)}
</body>
</html>"""

    def _matched_section(self, matched: Sequence[MatchResult]) -> str:
        if not matched:
            return ""
        rows = []
        for m in matched:
            fp = m.farmer_product
            cat = m.best_match.product
            quality_class = f"quality-{m.best_match.match_quality}"
            rows.append(f"""
            <tr>
                <td>{fp.product_name.raw}</td>
                <td>{fp.category}</td>
                <td>₹{fp.sale_price.amount:.0f} / ₹{fp.mrp.amount:.0f}</td>
                <td>{fp.delivered_qty.value} {fp.delivered_qty.unit}</td>
                <td>{cat.item_code.value}</td>
                <td>{cat.parent_product_name.raw} - {cat.child_product_name.raw}</td>
                <td><span class="badge badge-matched">MATCHED</span></td>
                <td><span class="{quality_class}">{m.best_match.match_quality.upper()}</span></td>
                <td>
                    <div class="score-bar"><div class="score-fill" style="width: {m.best_match.combined_score*100}%"></div></div>
                    {m.best_match.combined_score:.1%}
                </td>
            </tr>""")
        return f"""
        <div class="section">
            <h2>✅ Matched Products ({len(matched)})</h2>
            <table>
                <thead><tr>
                    <th>Farmer Product</th><th>Category</th><th>Sale Price / MRP</th>
                    <th>Delivered Qty</th><th>Item Code</th>
                    <th>Matched Catalogue Product</th><th>Status</th>
                    <th>Quality</th><th>Score</th>
                </tr></thead>
                <tbody>{''.join(rows)}</tbody>
            </table>
        </div>"""

    def _ambiguous_section(self, ambiguous: Sequence[MatchResult]) -> str:
        if not ambiguous:
            return ""
        rows = []
        for m in ambiguous:
            fp = m.farmer_product
            for i, alt in enumerate([m.best_match] + list(m.alternatives)):
                if alt is None:
                    continue
                cat = alt.product
                quality_class = f"quality-{alt.match_quality}"
                rows.append(f"""
                <tr>
                    <td>{fp.product_name.raw}</td>
                    <td>{fp.category}</td>
                    <td>#{i+1}</td>
                    <td>{cat.item_code.value}</td>
                    <td>{cat.parent_product_name.raw} - {cat.child_product_name.raw}</td>
                    <td><span class="{quality_class}">{alt.match_quality.upper()}</span></td>
                    <td>
                        <div class="score-bar"><div class="score-fill" style="width: {alt.combined_score*100}%"></div></div>
                        {alt.combined_score:.1%}
                    </td>
                </tr>""")
        return f"""
        <div class="section">
            <h2>⚠️ Ambiguous Matches - Manual Review Required ({len(ambiguous)})</h2>
            <table>
                <thead><tr>
                    <th>Farmer Product</th><th>Category</th><th>Rank</th>
                    <th>Item Code</th><th>Candidate Product</th>
                    <th>Quality</th><th>Score</th>
                </tr></thead>
                <tbody>{''.join(rows)}</tbody>
            </table>
        </div>"""

    def _unmatched_section(self, unmatched: Sequence[MatchResult]) -> str:
        if not unmatched:
            return ""
        rows = []
        for m in unmatched:
            fp = m.farmer_product
            rows.append(f"""
            <tr>
                <td>{fp.product_name.raw}</td>
                <td>{fp.category}</td>
                <td>₹{fp.sale_price.amount:.0f}</td>
                <td>₹{fp.mrp.amount:.0f}</td>
                <td>{fp.delivered_qty.value} {fp.delivered_qty.unit}</td>
                <td>Add to catalogue or verify name</td>
            </tr>""")
        return f"""
        <div class="section">
            <h2>❌ Unmatched Products ({len(unmatched)})</h2>
            <table>
                <thead><tr>
                    <th>Farmer Product</th><th>Category</th><th>Sale Price</th>
                    <th>MRP</th><th>Delivered Qty</th><th>Action Required</th>
                </tr></thead>
                <tbody>{''.join(rows)}</tbody>
            </table>
        </div>"""

    def _updates_section(self, updates: Sequence[ProductUpdate]) -> str:
        if not updates:
            return ""
        rows = []
        for u in updates:
            for field, (old_val, new_val) in u.changes.items():
                rows.append(f"""
                <tr>
                    <td>{u.item_code.value}</td>
                    <td>{u.timestamp.strftime('%H:%M:%S')}</td>
                    <td><strong>{field}</strong></td>
                    <td>{old_val}</td>
                    <td>{new_val}</td>
                </tr>""")
        return f"""
        <div class="section">
            <h2>📝 Audit Trail - Updates Applied ({len(updates)})</h2>
            <table>
                <thead><tr>
                    <th>Item Code</th><th>Time</th><th>Field</th>
                    <th>Old Value</th><th>New Value</th>
                </tr></thead>
                <tbody>{''.join(rows)}</tbody>
            </table>
        </div>"""