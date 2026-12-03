"""Portfolio summary and paginated household listing router (Block A)."""

import threading
from typing import Literal

import polars as pl
from fastapi import APIRouter, Depends, HTTPException, Query

from apps.api.config import settings
from apps.api.deps import get_store
from apps.api.schemas import (
    DatasetMode,
    HouseholdListResponse,
    HouseholdSummaryItem,
    IceHistogramBin,
    PillarImpactRow,
    PortfolioSummaryResponse,
    RiskDistributionItem,
    RiskLevel,
    SegmentSummary,
)
from apps.api.store import ArtifactStore
from energiq.contracts import ARTIFACT_FILES

router = APIRouter(tags=["portfolio"])
_SUMMARY_LOCK = threading.Lock()
_SUMMARY_CACHE: dict[tuple[str, str], tuple[tuple[int, int], PortfolioSummaryResponse]] = {}

SortColumn = Literal[
    "ice_score",
    "tariff_risk_score",
    "monthly_kwh",
    "potential_saving_cop",
    "potential_saving_kwh",
    "household_id",
]
SortDir = Literal["asc", "desc"]
RISK_LEVELS: tuple[RiskLevel, ...] = ("bajo", "medio", "alto")


def _load_portfolio_artifacts(store: ArtifactStore) -> tuple[pl.DataFrame, DatasetMode]:
    dataset_mode = store.assert_dataset_mode_allowed(settings.DATASET_MODE)
    households = store.load_households_ice()
    return households, dataset_mode


def _build_ice_histogram(df: pl.DataFrame) -> list[IceHistogramBin]:
    counts_by_bin: dict[int, int] = {idx: 0 for idx in range(10)}
    if not df.is_empty():
        binned = (
            df.filter(pl.col("ice_score").is_not_null())
            .select(
                (pl.col("ice_score").clip(0.0, 100.0) // 10).cast(pl.Int32).clip(0, 9).alias("_bin")
            )
            .group_by("_bin")
            .len()
        )
        for row in binned.iter_rows(named=True):
            counts_by_bin[int(row["_bin"])] = int(row["len"])

    bins: list[IceHistogramBin] = []
    for idx in range(10):
        min_ice = idx * 10
        max_ice = 100 if idx == 9 else min_ice + 9
        bins.append(
            IceHistogramBin(
                bin_label=f"{min_ice}-{max_ice}",
                min_ice=min_ice,
                max_ice=max_ice,
                count=counts_by_bin[idx],
            )
        )
    return bins


@router.get("/api/portfolio/summary", response_model=PortfolioSummaryResponse)
def get_portfolio_summary(
    store: ArtifactStore = Depends(get_store),
) -> PortfolioSummaryResponse:
    dataset_mode = store.assert_dataset_mode_allowed(settings.DATASET_MODE)
    audit_path = store.data_path / ARTIFACT_FILES["audit_metrics"]
    audit_mtime_ns = audit_path.stat().st_mtime_ns if audit_path.exists() else 0
    cache_key = (str(store.data_path.resolve()), dataset_mode)
    mtime_pair = (store.get_households_mtime_ns(), audit_mtime_ns)
    with _SUMMARY_LOCK:
        cached = _SUMMARY_CACHE.get(cache_key)
        if cached is not None and cached[0] == mtime_pair:
            return cached[1].model_copy(deep=True)

    df = store.load_households_ice()
    audit_metrics = store.load_audit_metrics() if audit_path.exists() else {}
    pillar_impact_matrix = [
        PillarImpactRow(**row)
        for row in audit_metrics.get("pillar_impact_matrix", [])
        if isinstance(row, dict)
    ]
    total = df.height

    if total == 0:
        return PortfolioSummaryResponse(
            dataset_mode=dataset_mode,
            total_households=0,
            avg_ice=0.0,
            avg_monthly_kwh=0.0,
            high_risk_households=0,
            creg_surcharge_risk_households=0,
            total_potential_saving_cop_month=0.0,
            ice_histogram=_build_ice_histogram(df),
            tariff_risk_distribution=[
                RiskDistributionItem(risk_level=lvl, count=0, share_pct=0.0) for lvl in RISK_LEVELS
            ],
            segments=[],
            pillar_impact_matrix=pillar_impact_matrix,
        )

    suff_df = df.filter(pl.col("coverage_status") == "sufficient")
    suff_total = suff_df.height
    agg_source = suff_df if suff_total > 0 else df

    agg_row = agg_source.select(
        pl.col("ice_score").drop_nulls().mean().alias("avg_ice"),
        pl.col("monthly_kwh").mean().alias("avg_monthly_kwh"),
        (pl.col("tariff_risk_level") == "alto").sum().cast(pl.Int64).alias("high_risk"),
        pl.col("potential_saving_cop").sum().alias("total_saving_cop"),
    ).row(0, named=True)

    creg_surcharge_risk_households = 0
    has_creg_band = "creg_band" in suff_df.columns
    has_creg_excess = "creg_excess_kwh_month" in suff_df.columns
    if suff_total > 0 and (has_creg_band or has_creg_excess):
        band_cond = (
            (pl.col("creg_band").cast(pl.String) == "recargo_gt_110").fill_null(False)
            if has_creg_band
            else pl.lit(False)
        )
        excess_cond = (
            (pl.col("creg_excess_kwh_month").fill_null(0.0) > 0.0)
            if has_creg_excess
            else pl.lit(False)
        )
        creg_surcharge_risk_households = int(suff_df.filter(band_cond | excess_cond).height)

    avg_ice = round(float(agg_row["avg_ice"] or 0.0), 2) if suff_total > 0 else 0.0
    avg_monthly_kwh = round(float(agg_row["avg_monthly_kwh"] or 0.0), 2) if suff_total > 0 else 0.0
    high_risk_households = int(agg_row["high_risk"] or 0) if suff_total > 0 else 0
    total_saving_cop = round(float(df["potential_saving_cop"].sum() or 0.0), 2)

    risk_counts_df = (
        suff_df.group_by("tariff_risk_level").len() if suff_total > 0 else pl.DataFrame()
    )
    risk_counts = (
        {str(r["tariff_risk_level"]): int(r["len"]) for r in risk_counts_df.iter_rows(named=True)}
        if not risk_counts_df.is_empty()
        else {}
    )
    risk_denom = max(1, suff_total)
    risk_dist = [
        RiskDistributionItem(
            risk_level=level,
            count=risk_counts.get(level, 0),
            share_pct=round((risk_counts.get(level, 0) / risk_denom) * 100.0, 2)
            if suff_total > 0
            else 0.0,
        )
        for level in RISK_LEVELS
    ]

    seg_aggs: list[pl.Expr] = [
        pl.len().alias("households_count"),
        pl.col("ice_score").drop_nulls().mean().alias("avg_ice"),
        pl.col("monthly_kwh").mean().alias("avg_monthly_kwh"),
        (
            pl.col("potential_saving_kwh").fill_null(0.0).sum()
            if "potential_saving_kwh" in df.columns
            else pl.lit(0.0)
        ).alias("potential_saving_kwh_month"),
        (
            pl.col("potential_saving_cop").fill_null(0.0).sum()
            if "potential_saving_cop" in df.columns
            else pl.lit(0.0)
        ).alias("potential_saving_cop_month"),
    ]
    seg_rows = (
        df.group_by(["segment", "segment_label"])
        .agg(seg_aggs)
        .sort("households_count", descending=True)
    )
    segments = [
        SegmentSummary(
            segment=str(r["segment"]),
            label=str(r["segment_label"]),
            households_count=int(r["households_count"]),
            avg_ice=round(float(r["avg_ice"] or 0.0), 2),
            avg_monthly_kwh=round(float(r["avg_monthly_kwh"] or 0.0), 2),
            share_pct=round((int(r["households_count"]) / total) * 100.0, 2),
            potential_saving_kwh_month=round(float(r["potential_saving_kwh_month"] or 0.0), 2),
            potential_saving_cop_month=round(float(r["potential_saving_cop_month"] or 0.0), 2),
        )
        for r in seg_rows.iter_rows(named=True)
    ]

    response = PortfolioSummaryResponse(
        dataset_mode=dataset_mode,
        total_households=total,
        avg_ice=avg_ice,
        avg_monthly_kwh=avg_monthly_kwh,
        high_risk_households=high_risk_households,
        creg_surcharge_risk_households=creg_surcharge_risk_households,
        total_potential_saving_cop_month=total_saving_cop,
        ice_histogram=_build_ice_histogram(df),
        tariff_risk_distribution=risk_dist,
        segments=segments,
        pillar_impact_matrix=pillar_impact_matrix,
    )
    with _SUMMARY_LOCK:
        _SUMMARY_CACHE[cache_key] = (mtime_pair, response)
    return response.model_copy(deep=True)


@router.get("/api/portfolio/households", response_model=HouseholdListResponse)
def list_households(
    segment: str | None = Query(default=None),
    min_ice: float | None = Query(default=None, ge=0, le=100),
    max_ice: float | None = Query(default=None, ge=0, le=100),
    risk_level: RiskLevel | None = Query(default=None),
    search: str | None = Query(default=None, max_length=120),
    sort_by: SortColumn = Query(default="ice_score"),
    sort_dir: SortDir = Query(default="asc"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    store: ArtifactStore = Depends(get_store),
) -> HouseholdListResponse:
    if min_ice is not None and max_ice is not None and min_ice > max_ice:
        raise HTTPException(
            status_code=422,
            detail="El parámetro min_ice no puede ser mayor que max_ice.",
        )

    df, dataset_mode = _load_portfolio_artifacts(store)

    filtered = df
    if segment:
        filtered = filtered.filter(pl.col("segment") == segment)
    if min_ice is not None:
        filtered = filtered.filter(
            pl.col("ice_score").is_not_null() & (pl.col("ice_score") >= min_ice)
        )
    if max_ice is not None:
        filtered = filtered.filter(
            pl.col("ice_score").is_not_null() & (pl.col("ice_score") <= max_ice)
        )
    if risk_level:
        filtered = filtered.filter(pl.col("tariff_risk_level") == risk_level)
    if search and search.strip():
        needle = search.strip().lower()
        id_match = (
            pl.col("household_id")
            .cast(pl.String)
            .str.to_lowercase()
            .str.contains(needle, literal=True)
        )
        label_match = (
            pl.col("segment_label")
            .cast(pl.String)
            .str.to_lowercase()
            .str.contains(needle, literal=True)
        )
        filtered = filtered.filter(id_match | label_match)

    descending = sort_dir == "desc"
    sorted_df = filtered.sort(
        [sort_by, "household_id"],
        descending=[descending, False],
        nulls_last=True,
    )

    total = sorted_df.height
    offset = (page - 1) * page_size
    page_df = sorted_df.slice(offset, page_size)

    items = [
        HouseholdSummaryItem(
            household_id=str(r.get("household_id") or ""),
            segment=str(r.get("segment") or "sin_cobertura"),
            segment_label=str(r.get("segment_label") or "Sin segmento"),
            ice_score=round(float(r["ice_score"]), 2) if r.get("ice_score") is not None else None,
            tariff_risk_score=round(
                float(r["tariff_risk_score"] if r.get("tariff_risk_score") is not None else 0.0),
                2,
            ),
            tariff_risk_level=r.get("tariff_risk_level") or "bajo",
            monthly_kwh=round(
                float(r["monthly_kwh"] if r.get("monthly_kwh") is not None else 0.0), 2
            ),
            potential_saving_kwh=round(
                float(
                    r["potential_saving_kwh"] if r.get("potential_saving_kwh") is not None else 0.0
                ),
                2,
            ),
            potential_saving_cop=round(
                float(
                    r["potential_saving_cop"] if r.get("potential_saving_cop") is not None else 0.0
                ),
                2,
            ),
            coverage_status=str(r.get("coverage_status") or "insufficient"),
        )
        for r in page_df.iter_rows(named=True)
    ]

    return HouseholdListResponse(
        dataset_mode=dataset_mode,
        total=total,
        page=page,
        page_size=page_size,
        items=items,
    )
