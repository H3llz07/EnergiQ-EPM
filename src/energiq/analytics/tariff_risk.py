"""Supervised delinquency probability (OOF-calibrated, lag-safe) and tariff risk axis."""

import json
from dataclasses import dataclass, field
from typing import Any

import numpy as np
import polars as pl
from sklearn.calibration import CalibratedClassifierCV
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score
from sklearn.model_selection import StratifiedKFold
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

DEFAULT_TARIFF_COP_PER_KWH = 770.0
MORA_DAYS_THRESHOLD = 5

FEATURE_LABELS_ES: dict[str, str] = {
    "_prior_overdue_norm": "Historial de atraso en periodo previo",
    "peak_share": "Consumo concentrado en ventana punta (18:00–21:00)",
    "volatility_cv": "Alta variabilidad diaria entre jornadas",
    "anomaly_rate": "Picos anómalos frecuentes frente a su patrón",
    "night_base_ratio": "Carga base nocturna sostenida",
    "load_factor": "Baja uniformidad del perfil horario",
    "_bill_ratio": "Peso elevado de la factura frente al grupo",
    "_subsidy_share": "Alta sensibilidad a cambios de subsidio/tarifa",
    "_bill_trend": "Crecimiento reciente en el valor facturado",
    "_notifications_norm": "Frecuencia de notificaciones de consumo/alerta",
}


@dataclass(frozen=True)
class TariffRiskResult:
    scores: pl.DataFrame
    model_metrics: dict[str, Any]
    model_artifact: dict[str, Any] = field(default_factory=dict)


def predict_calibrated_probability(
    model_artifact: dict[str, Any],
    feature_matrix: np.ndarray,
) -> np.ndarray:
    """Evaluate serialized CalibratedSigmoid ensemble using pure NumPy (zero pickle)."""
    fold_calibrators = model_artifact.get("fold_calibrators") or []
    if not fold_calibrators:
        return np.full(feature_matrix.shape[0], 0.15, dtype=np.float64)

    fold_probs: list[np.ndarray] = []
    for fold in fold_calibrators:
        mean = np.asarray(fold["scaler_mean"], dtype=np.float64)
        scale = np.asarray(fold["scaler_scale"], dtype=np.float64)
        coef = np.asarray(fold["coef"], dtype=np.float64)
        intercept = float(fold["intercept"])
        cal_a = float(fold["calibrator_a"])
        cal_b = float(fold["calibrator_b"])

        safe_scale = np.where(np.abs(scale) > 1e-12, scale, 1.0)
        z = (feature_matrix - mean) / safe_scale
        logits = z @ coef + intercept
        exponent = np.clip(cal_a * logits + cal_b, -50.0, 50.0)
        fold_probs.append(1.0 / (1.0 + np.exp(exponent)))

    mean_prob = np.mean(np.vstack(fold_probs), axis=0)
    return np.clip(mean_prob, 0.01, 0.99)


def _export_calibrated_artifact(
    calibrator: CalibratedClassifierCV,
    feature_names: list[str],
    bill_scale: float,
    model_mode: str,
) -> dict[str, Any]:
    fold_calibrators: list[dict[str, Any]] = []
    for cc in calibrator.calibrated_classifiers_:
        est = cc.estimator
        scaler = est.named_steps["scaler"]
        clf = est.named_steps["clf"]
        sig = cc.calibrators[0]
        fold_calibrators.append(
            {
                "scaler_mean": [float(v) for v in scaler.mean_],
                "scaler_scale": [float(v) for v in scaler.scale_],
                "coef": [float(v) for v in clf.coef_[0]],
                "intercept": float(clf.intercept_[0]),
                "calibrator_a": float(sig.a_),
                "calibrator_b": float(sig.b_),
            }
        )
    return {
        "supervised_model_used": True,
        "model_name": "LogisticRegression + CalibratedSigmoid",
        "model_mode": model_mode,
        "feature_names": feature_names,
        "bill_scale": float(bill_scale),
        "fold_calibrators": fold_calibrators,
    }


def _aggregate_billing_leak_safe(
    billing_df: pl.DataFrame,
    base_ids: pl.DataFrame,
    tariff_cop_per_kwh: float,
) -> tuple[pl.DataFrame, str]:
    """Build target from last matured period and predictors strictly from t-1 when >=2 periods."""
    sorted_all = billing_df.with_columns(
        pl.col("bill_amount_cop").fill_null(0.0).cast(pl.Float64),
        pl.col("subsidy_cop").fill_null(0.0).cast(pl.Float64),
        pl.col("days_overdue").fill_null(0).cast(pl.Int64),
        pl.col("payment_status").fill_null("al_dia").cast(pl.String),
        (
            pl.col("reactive_surcharge_cop").fill_null(0.0).cast(pl.Float64)
            if "reactive_surcharge_cop" in billing_df.columns
            else pl.lit(0.0, dtype=pl.Float64)
        ).alias("_reactive_surcharge_cop"),
        (
            pl.col("mora_interest_cop").fill_null(0.0).cast(pl.Float64)
            if "mora_interest_cop" in billing_df.columns
            else pl.lit(0.0, dtype=pl.Float64)
        ).alias("_mora_interest_cop"),
    ).sort(["household_id", "billing_period"])

    # Historical aggregates across non-cancelled cycles (current exposure & portfolio signals)
    all_hist = sorted_all.group_by("household_id").agg(
        pl.col("bill_amount_cop").last().alias("_latest_any_bill_cop"),
        pl.col("_reactive_surcharge_cop").sum().round(2).alias("reactive_surcharge_total_cop"),
        (pl.col("_mora_interest_cop") > 0.0).sum().cast(pl.Int64).alias("mora_interest_months"),
    )

    # Restrict supervised target and lag calculation to matured cycles (date_expiration <= ref_date)
    if "is_matured" in sorted_all.columns:
        matured_only = sorted_all.filter(pl.col("is_matured").fill_null(True))
        sorted_bill = matured_only if not matured_only.is_empty() else sorted_all
    else:
        sorted_bill = sorted_all

    counts = sorted_bill.group_by("household_id").len()
    multi_count = int(counts.filter(pl.col("len") >= 2).height)
    use_lag = counts.height > 0 and (multi_count / counts.height) >= 0.5
    model_mode = "prospective_lag" if use_lag else "cross_sectional_fallback"

    # Last matured period defines target delinquency; latest bill defines current exposure
    last_rows = (
        sorted_bill.group_by("household_id")
        .agg(
            pl.col("bill_amount_cop").last().alias("_last_matured_bill_cop"),
            pl.col("days_overdue").last().alias("days_overdue"),
            pl.col("payment_status").last().alias("_last_status"),
            pl.col("subsidy_cop").last().alias("_last_subsidy"),
            pl.len().alias("_n_periods"),
        )
        .join(all_hist, on="household_id", how="left")
        .with_columns(
            pl.coalesce([pl.col("_latest_any_bill_cop"), pl.col("_last_matured_bill_cop")]).alias(
                "current_bill_cop"
            )
        )
    )

    if use_lag:
        # Strictly exclude the target period (last matured row per household) from predictors
        numbered = sorted_bill.with_columns(
            pl.int_range(pl.len()).over("household_id").alias("_idx"),
            pl.len().over("household_id").alias("_total_n"),
        )
        prior_only = numbered.filter(pl.col("_idx") < (pl.col("_total_n") - 1))
        prior_agg = prior_only.group_by("household_id").agg(
            pl.col("bill_amount_cop").last().alias("_pred_bill"),
            pl.col("bill_amount_cop").first().alias("_earliest_prior_bill"),
            pl.col("subsidy_cop").last().alias("_pred_subsidy"),
            pl.col("days_overdue").last().alias("_prior_days_overdue"),
        )
        merged = last_rows.join(prior_agg, on="household_id", how="left").with_columns(
            pl.coalesce([pl.col("_pred_bill"), pl.col("current_bill_cop")]).alias("_model_bill"),
            pl.coalesce([pl.col("_pred_subsidy"), pl.col("_last_subsidy")]).alias("_model_subsidy"),
            pl.col("_prior_days_overdue").fill_null(0).alias("_prior_days"),
            pl.when(
                pl.col("_earliest_prior_bill").is_not_null()
                & (pl.col("_earliest_prior_bill") > 0.0)
                & pl.col("_pred_bill").is_not_null()
            )
            .then(
                (
                    (pl.col("_pred_bill") - pl.col("_earliest_prior_bill"))
                    / pl.col("_earliest_prior_bill")
                ).clip(-0.5, 1.0)
            )
            .otherwise(0.0)
            .alias("_bill_trend"),
        )
    else:
        merged = last_rows.with_columns(
            pl.col("current_bill_cop").alias("_model_bill"),
            pl.col("_last_subsidy").alias("_model_subsidy"),
            pl.lit(0).cast(pl.Int64).alias("_prior_days"),
            pl.lit(0.0).alias("_bill_trend"),
        )

    merged = merged.with_columns(
        pl.when((pl.col("_model_bill") + pl.col("_model_subsidy")) > 0.0)
        .then(pl.col("_model_subsidy") / (pl.col("_model_bill") + pl.col("_model_subsidy")))
        .otherwise(0.0)
        .alias("_subsidy_share"),
        pl.when(
            (pl.col("days_overdue") > MORA_DAYS_THRESHOLD)
            | pl.col("_last_status")
            .str.to_lowercase()
            .is_in(["en_mora", "mora", "overdue", "vencido"])
        )
        .then(pl.lit(1))
        .otherwise(pl.lit(0))
        .cast(pl.Int64)
        .alias("_target_mora"),
        (pl.col("_prior_days") / 30.0).clip(0.0, 1.0).alias("_prior_overdue_norm"),
    )

    bill_agg = base_ids.join(
        merged.select(
            "household_id",
            "current_bill_cop",
            "days_overdue",
            "_model_bill",
            "_subsidy_share",
            "_bill_trend",
            "_target_mora",
            "_prior_overdue_norm",
            "reactive_surcharge_total_cop",
            "mora_interest_months",
        ),
        on="household_id",
        how="left",
    ).with_columns(
        pl.when(pl.col("current_bill_cop").is_not_null())
        .then(pl.col("current_bill_cop"))
        .otherwise(pl.col("monthly_kwh") * tariff_cop_per_kwh)
        .alias("current_bill_cop"),
        pl.when(pl.col("_model_bill").is_not_null())
        .then(pl.col("_model_bill"))
        .otherwise(pl.col("monthly_kwh") * tariff_cop_per_kwh)
        .alias("_model_bill"),
        pl.col("days_overdue").fill_null(0).cast(pl.Int64),
        pl.col("_subsidy_share").fill_null(0.0),
        pl.col("_bill_trend").fill_null(0.0),
        pl.col("_target_mora").fill_null(0).cast(pl.Int64),
        pl.col("_prior_overdue_norm").fill_null(0.0),
        pl.col("reactive_surcharge_total_cop").fill_null(0.0),
        pl.col("mora_interest_months").fill_null(0).cast(pl.Int64),
    )
    return bill_agg, model_mode


def evaluate_supervised_tariff_risk(
    billing_df: pl.DataFrame | None,
    features_df: pl.DataFrame,
    tariff_shock_pct: float = 0.15,
    tariff_cop_per_kwh: float = DEFAULT_TARIFF_COP_PER_KWH,
    notifications_df: pl.DataFrame | None = None,
    open_arrears_df: pl.DataFrame | None = None,
) -> TariffRiskResult:
    """Estimate OOF-calibrated delinquency probability + separate tariff exposure index."""
    extra_cols = [
        c
        for c in (
            "peak_share",
            "load_factor",
            "night_base_ratio",
            "volatility_cv",
            "anomaly_rate",
        )
        if c in features_df.columns
    ]
    base_ids = features_df.select(["household_id", "monthly_kwh", "coverage_status", *extra_cols])

    if notifications_df is not None and not notifications_df.is_empty():
        notif_counts = notifications_df.group_by("household_id").agg(pl.len().alias("_notif_count"))
        base_ids = base_ids.join(notif_counts, on="household_id", how="left").with_columns(
            (pl.col("_notif_count").fill_null(0) / 5.0).clip(0.0, 1.0).alias("_notifications_norm")
        )
    else:
        base_ids = base_ids.with_columns(pl.lit(0.0).alias("_notifications_norm"))

    if billing_df is None or billing_df.is_empty():
        model_mode = "cross_sectional_fallback"
        bill_agg = base_ids.with_columns(
            (pl.col("monthly_kwh") * tariff_cop_per_kwh).alias("current_bill_cop"),
            (pl.col("monthly_kwh") * tariff_cop_per_kwh).alias("_model_bill"),
            pl.lit(0).cast(pl.Int64).alias("days_overdue"),
            pl.lit(0.0).alias("_subsidy_share"),
            pl.lit(0.0).alias("_bill_trend"),
            pl.lit(0).cast(pl.Int64).alias("_target_mora"),
            pl.lit(0.0).alias("_prior_overdue_norm"),
            pl.lit(0.0).alias("reactive_surcharge_total_cop"),
            pl.lit(0).cast(pl.Int64).alias("mora_interest_months"),
        )
    else:
        bill_agg, model_mode = _aggregate_billing_leak_safe(
            billing_df, base_ids, tariff_cop_per_kwh
        )

    # Integrate active open arrears (dias_mora.csv + fecha_pago.csv) strictly for exposure reporting
    if open_arrears_df is not None and not open_arrears_df.is_empty():
        bill_agg = bill_agg.join(
            open_arrears_df.select(["household_id", "open_arrears_count", "open_arrears_max_days"]),
            on="household_id",
            how="left",
        ).with_columns(
            pl.col("open_arrears_count").fill_null(0).cast(pl.Int64),
            pl.col("open_arrears_max_days").fill_null(0).cast(pl.Int64),
        )
    else:
        bill_agg = bill_agg.with_columns(
            pl.lit(0).cast(pl.Int64).alias("open_arrears_count"),
            pl.lit(0).cast(pl.Int64).alias("open_arrears_max_days"),
        )

    bill_agg = bill_agg.with_columns(
        pl.max_horizontal(pl.col("days_overdue"), pl.col("open_arrears_max_days"))
        .cast(pl.Int64)
        .alias("days_overdue")
    )

    bill_p90 = float(bill_agg["current_bill_cop"].quantile(0.90) or 300_000.0)
    bill_scale = max(bill_p90, 100_000.0)

    enriched = bill_agg.with_columns(
        (pl.col("_model_bill") / bill_scale).clip(0.0, 2.0).alias("_bill_ratio"),
        (pl.col("current_bill_cop") / bill_scale).clip(0.0, 2.0).alias("_current_bill_ratio"),
        pl.when(pl.col("coverage_status") != "sufficient")
        .then(0.0)
        .otherwise(
            (
                35.0 * (pl.col("current_bill_cop") / bill_scale).clip(0.0, 1.0)
                + 25.0 * pl.col("_subsidy_share").clip(0.0, 1.0)
                + 20.0 * (pl.col("peak_share").fill_null(0.0) * 2.0).clip(0.0, 1.0)
                + 20.0 * (pl.col("days_overdue") / 30.0).clip(0.0, 1.0)
            ).clip(0.0, 100.0)
        )
        .round(2)
        .alias("_tariff_vulnerability"),
        (pl.col("current_bill_cop") * max(0.0, tariff_shock_pct))
        .round(2)
        .alias("projected_bill_increase_cop"),
    )

    candidate_features = [
        c
        for c in (
            *extra_cols,
            "_bill_ratio",
            "_subsidy_share",
            "_bill_trend",
            "_prior_overdue_norm" if model_mode == "prospective_lag" else None,
            "_notifications_norm" if notifications_df is not None else None,
        )
        if c is not None and c in enriched.columns
    ]

    suff_df = enriched.filter(pl.col("coverage_status") == "sufficient")
    model_metrics: dict[str, Any] = {
        "supervised_model_used": False,
        "model_name": "heuristic_fallback",
        "model_mode": model_mode,
        "cv_folds": 0,
        "positive_rate": 0.0,
        "roc_auc": None,
        "pr_auc": None,
        "brier_score": None,
        "top_features": [],
    }
    model_artifact: dict[str, Any] = {
        "supervised_model_used": False,
        "model_mode": model_mode,
        "feature_names": candidate_features,
        "bill_scale": float(bill_scale),
        "fold_calibrators": [],
    }

    prob_df: pl.DataFrame | None = None

    if suff_df.height >= 12 and candidate_features:
        y = suff_df["_target_mora"].to_numpy()
        pos_count = int((y == 1).sum())
        neg_count = int((y == 0).sum())
        min_class = min(pos_count, neg_count)
        if min_class >= 4:
            X = np.nan_to_num(
                suff_df.select(candidate_features).fill_null(0.0).to_numpy().astype(np.float64),
                nan=0.0,
            )
            n_folds = int(min(5, min_class))
            cv = StratifiedKFold(n_splits=n_folds, shuffle=True, random_state=42)

            def _make_base_pipe() -> Pipeline:
                return Pipeline(
                    [
                        ("scaler", StandardScaler()),
                        (
                            "clf",
                            LogisticRegression(
                                C=0.8,
                                class_weight="balanced",
                                max_iter=500,
                                random_state=42,
                            ),
                        ),
                    ]
                )

            # Out-of-fold calibrated predictions (eliminates in-sample optimism)
            oof_cal_probs = np.zeros(suff_df.height, dtype=np.float64)
            for train_idx, val_idx in cv.split(X, y):
                y_tr = y[train_idx]
                tr_min = int(min((y_tr == 1).sum(), (y_tr == 0).sum()))
                if tr_min >= 3:
                    inner_cv = int(min(3, tr_min))
                    fold_cal = CalibratedClassifierCV(
                        estimator=_make_base_pipe(),
                        method="sigmoid",
                        cv=inner_cv,
                    )
                    fold_cal.fit(X[train_idx], y_tr)
                    oof_cal_probs[val_idx] = fold_cal.predict_proba(X[val_idx])[:, 1]
                else:
                    fold_pipe = _make_base_pipe().fit(X[train_idx], y_tr)
                    oof_cal_probs[val_idx] = fold_pipe.predict_proba(X[val_idx])[:, 1]

            oof_cal_probs = np.clip(oof_cal_probs, 0.01, 0.99)

            # Final calibrated ensemble exported cleanly as JSON for counterfactual simulators
            final_cal = CalibratedClassifierCV(
                estimator=_make_base_pipe(),
                method="sigmoid",
                cv=n_folds,
            )
            final_cal.fit(X, y)
            model_artifact = _export_calibrated_artifact(
                final_cal, candidate_features, bill_scale=bill_scale, model_mode=model_mode
            )

            # Single standardized pipe for directional driver explanations
            explain_pipe = _make_base_pipe().fit(X, y)
            scaler: StandardScaler = explain_pipe.named_steps["scaler"]
            clf: LogisticRegression = explain_pipe.named_steps["clf"]
            z_mat = scaler.transform(X)
            coefs = clf.coef_[0]
            contribs_mat = z_mat * coefs[None, :]

            ranked_global = sorted(
                zip(candidate_features, np.abs(coefs), strict=True),
                key=lambda pair: pair[1],
                reverse=True,
            )
            model_metrics = {
                "supervised_model_used": True,
                "model_name": "LogisticRegression + CalibratedSigmoid",
                "model_mode": model_mode,
                "cv_folds": n_folds,
                "positive_rate": round(float(pos_count / suff_df.height), 4),
                "roc_auc": round(float(roc_auc_score(y, oof_cal_probs)), 4),
                "pr_auc": round(float(average_precision_score(y, oof_cal_probs)), 4),
                "brier_score": round(float(brier_score_loss(y, oof_cal_probs)), 4),
                "top_features": [
                    {
                        "feature": f,
                        "label": FEATURE_LABELS_ES.get(f, f),
                        "importance": round(float(w), 4),
                    }
                    for f, w in ranked_global[:4]
                ],
            }

            top_orders = np.argsort(-contribs_mat, axis=1)
            driver_jsons: list[str] = []
            for row_idx in range(suff_df.height):
                order = top_orders[row_idx]
                pos = [
                    FEATURE_LABELS_ES.get(candidate_features[j], candidate_features[j])
                    for j in order
                    if contribs_mat[row_idx, j] > 0.05
                ][:3]
                if not pos and len(order) > 0:
                    pos = [
                        FEATURE_LABELS_ES.get(
                            candidate_features[order[0]], candidate_features[order[0]]
                        )
                    ]
                driver_jsons.append(json.dumps(pos, ensure_ascii=False))

            prob_df = pl.DataFrame(
                {
                    "household_id": suff_df["household_id"],
                    "_oof_prob": np.round(oof_cal_probs, 4),
                    "_ml_drivers_json": driver_jsons,
                }
            )

    if prob_df is not None:
        enriched = enriched.join(prob_df, on="household_id", how="left")
    else:
        enriched = enriched.with_columns(
            pl.lit(None, dtype=pl.Float64).alias("_oof_prob"),
            pl.lit(None, dtype=pl.String).alias("_ml_drivers_json"),
        )

    fallback_drivers = json.dumps(
        ["Comportamiento de pago estable dentro del rango esperado"], ensure_ascii=False
    )
    insuff_drivers = json.dumps(
        ["Cobertura horaria insuficiente (<72h o consumo cero)"], ensure_ascii=False
    )

    scores = (
        enriched.with_columns(
            pl.when(pl.col("coverage_status") != "sufficient")
            .then(0.0)
            .when(pl.col("_oof_prob").is_not_null())
            .then(pl.col("_oof_prob"))
            .otherwise((pl.col("_tariff_vulnerability") / 100.0).clip(0.01, 0.99))
            .round(4)
            .alias("delinquency_probability"),
            pl.when(pl.col("coverage_status") != "sufficient")
            .then(0.0)
            .when(pl.col("_oof_prob").is_not_null())
            .then(
                (pl.col("_oof_prob") * 70.0 + pl.col("_tariff_vulnerability") * 0.30).clip(
                    0.0, 100.0
                )
            )
            .otherwise(pl.col("_tariff_vulnerability"))
            .round(2)
            .alias("tariff_risk_score"),
        )
        .with_columns(
            pl.when(pl.col("tariff_risk_score") >= 55.0)
            .then(pl.lit("alto"))
            .when(pl.col("tariff_risk_score") >= 28.0)
            .then(pl.lit("medio"))
            .otherwise(pl.lit("bajo"))
            .alias("tariff_risk_level"),
            pl.when(pl.col("coverage_status") != "sufficient")
            .then(pl.lit(insuff_drivers))
            .when(pl.col("_ml_drivers_json").is_not_null())
            .then(pl.col("_ml_drivers_json"))
            .when(pl.col("days_overdue") > 0)
            .then(
                pl.lit(json.dumps(["Registro de días en mora en facturación"], ensure_ascii=False))
            )
            .when(pl.col("_subsidy_share") >= 0.20)
            .then(
                pl.lit(
                    json.dumps(
                        ["Alta sensibilidad ante ajustes de subsidio o tarifa"],
                        ensure_ascii=False,
                    )
                )
            )
            .otherwise(pl.lit(fallback_drivers))
            .alias("risk_drivers_json"),
        )
        .select(
            "household_id",
            pl.col("current_bill_cop").round(2),
            "days_overdue",
            "open_arrears_count",
            "open_arrears_max_days",
            pl.col("reactive_surcharge_total_cop").round(2),
            "mora_interest_months",
            "tariff_risk_score",
            "tariff_risk_level",
            "projected_bill_increase_cop",
            "delinquency_probability",
            "risk_drivers_json",
        )
        .sort("household_id")
    )

    return TariffRiskResult(
        scores=scores,
        model_metrics=model_metrics,
        model_artifact=model_artifact,
    )


def compute_tariff_risk(
    billing_df: pl.DataFrame | None,
    features_df: pl.DataFrame,
    tariff_shock_pct: float = 0.15,
    tariff_cop_per_kwh: float = DEFAULT_TARIFF_COP_PER_KWH,
    notifications_df: pl.DataFrame | None = None,
    open_arrears_df: pl.DataFrame | None = None,
) -> pl.DataFrame:
    """Compute separate supervised delinquency probability and tariff exposure per household."""
    return evaluate_supervised_tariff_risk(
        billing_df=billing_df,
        features_df=features_df,
        tariff_shock_pct=tariff_shock_pct,
        tariff_cop_per_kwh=tariff_cop_per_kwh,
        notifications_df=notifications_df,
        open_arrears_df=open_arrears_df,
    ).scores
