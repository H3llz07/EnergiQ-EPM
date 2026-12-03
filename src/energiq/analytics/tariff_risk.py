"""Supervised delinquency probability (panel GroupKFold, monotonic benchmark) & tariff risk."""

import json
import math
from dataclasses import dataclass, field
from typing import Any

import numpy as np
import polars as pl
from scipy.optimize import minimize
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score
from sklearn.model_selection import GroupKFold, StratifiedKFold
from sklearn.preprocessing import StandardScaler

from energiq.features.ami_features import compute_ami_features_until, normalize_cycle_date_expr

DEFAULT_TARIFF_COP_PER_KWH = 770.0
MIN_EFFECTIVE_TARIFF_COP = 250.0
MAX_EFFECTIVE_TARIFF_COP = 1500.0
MAX_SUBSIDY_DISCOUNT_SHARE = 0.85
MORA_DAYS_THRESHOLD = 5
SEVERE_OPEN_ARREARS_DAYS = 15
OVERDUE_LOG_REF_DAYS = 180.0
HIGH_RISK_THRESHOLD_PROB = 0.55
MEDIUM_RISK_THRESHOLD_SCORE = 35.0
HIGH_RISK_THRESHOLD_SCORE = 55.0

TARGET_DEFINITION_ES = (
    "days_overdue > 5 sobre facturas maduras (Pagada tardía o Pendiente vencida al corte ref_date) "
    "+ piso operativo gradual para mora abierta severa (dias_mora.csv)."
)
CANCELADA_POLICY_ES = (
    "Regla híbrida: excluye Cancelada sin fecha de pago (anuladas/reexpedidas) y duplicadas con "
    "factura hermana en el mismo mes; conserva Cancelada pagadas sin reemplazo."
)

MONOTONIC_INCREASING_FEATURES: frozenset[str] = frozenset(
    {
        "_bill_ratio",
        "_bill_trend",
        "_prior_overdue_norm",
        "_prior_mora_rate",
        "anomaly_rate",
        "peak_share",
        "volatility_cv",
    }
)


def _format_peak_window(peak_hours: list[int] | tuple[int, ...] = (18, 19, 20, 21)) -> str:
    if not peak_hours:
        return "18:00–22:00"
    return f"{min(peak_hours):02d}:00–{max(peak_hours) + 1:02d}:00"


def _feature_labels_es(
    peak_hours: list[int] | tuple[int, ...] = (18, 19, 20, 21),
) -> dict[str, str]:
    win = _format_peak_window(peak_hours)
    return {
        "_prior_overdue_norm": "Historial de atraso en periodo previo",
        "_prior_mora_rate": "Frecuencia histórica de atrasos en ciclos previos",
        "peak_share": f"Consumo concentrado en ventana punta SIN ({win})",
        "volatility_cv": "Alta variabilidad diaria entre jornadas",
        "anomaly_rate": "Picos anómalos frecuentes frente a su patrón",
        "night_base_ratio": "Carga base nocturna sostenida",
        "load_factor": "Uniformidad del perfil horario",
        "_bill_ratio": "Peso elevado de la factura frente al grupo",
        "_subsidy_share": "Sensibilidad a cambios de subsidio/tarifa",
        "_bill_trend": "Crecimiento reciente en el valor facturado",
        "_notifications_norm": "Frecuencia de notificaciones de consumo/alerta",
    }


def _protective_labels_es(
    peak_hours: list[int] | tuple[int, ...] = (18, 19, 20, 21),
) -> dict[str, str]:
    win = _format_peak_window(peak_hours)
    return {
        "_prior_overdue_norm": "Historial de pagos al día sin atrasos recientes",
        "_prior_mora_rate": "Historial consistente de pagos puntuales",
        "peak_share": f"Bajo peso de consumo en ventana punta SIN ({win})",
        "volatility_cv": "Estabilidad diaria consistente entre jornadas",
        "anomaly_rate": "Baja tasa de picos anómalos horarios",
        "night_base_ratio": "Carga base nocturna contenida",
        "load_factor": "Alta uniformidad del perfil horario",
        "_bill_ratio": "Factura moderada frente al promedio del grupo",
        "_subsidy_share": "Baja dependencia relativa de subsidio tarifario",
        "_bill_trend": "Facturación reciente estable o a la baja",
        "_notifications_norm": "Sin acumulación de alertas de mora",
    }


def effective_tariff_expr(
    default_tariff: float = DEFAULT_TARIFF_COP_PER_KWH,
    *,
    has_eff_col: bool = False,
    has_unit_col: bool = True,
    has_sub_col: bool = True,
    has_bill_col: bool = True,
) -> pl.Expr:
    """Resolve net post-subsidy effective tariff (COP/kWh) consistently across modules."""
    sub_discount = (
        pl.col("subsidy_share").fill_null(0.0).clip(0.0, MAX_SUBSIDY_DISCOUNT_SHARE)
        if has_sub_col
        else pl.lit(0.0)
    )
    net_from_unit = (pl.col("active_unit_cop") * (1.0 - sub_discount)).clip(
        MIN_EFFECTIVE_TARIFF_COP, MAX_EFFECTIVE_TARIFF_COP
    )

    expr: pl.Expr = pl.lit(float(default_tariff))
    if has_bill_col:
        expr = (
            pl.when(
                pl.col("current_bill_cop").is_not_null()
                & (pl.col("current_bill_cop") > 0.0)
                & (pl.col("monthly_kwh").fill_null(0.0) > 0.0)
            )
            .then(
                (pl.col("current_bill_cop") / pl.col("monthly_kwh")).clip(
                    MIN_EFFECTIVE_TARIFF_COP, MAX_EFFECTIVE_TARIFF_COP
                )
            )
            .otherwise(expr)
        )
    if has_unit_col:
        expr = (
            pl.when(
                pl.col("active_unit_cop").is_not_null()
                & (pl.col("active_unit_cop") >= MIN_EFFECTIVE_TARIFF_COP)
                & (pl.col("active_unit_cop") <= MAX_EFFECTIVE_TARIFF_COP)
            )
            .then(net_from_unit)
            .otherwise(expr)
        )
    if has_eff_col:
        expr = (
            pl.when(
                pl.col("effective_tariff_cop_per_kwh").is_not_null()
                & (pl.col("effective_tariff_cop_per_kwh") >= MIN_EFFECTIVE_TARIFF_COP)
                & (pl.col("effective_tariff_cop_per_kwh") <= MAX_EFFECTIVE_TARIFF_COP)
            )
            .then(pl.col("effective_tariff_cop_per_kwh"))
            .otherwise(expr)
        )
    return expr.round(3)


def resolve_effective_tariff_vector(df: pl.DataFrame, default_tariff: float) -> np.ndarray:
    """Resolve per-household net post-subsidy COP/kWh matching effective_tariff_expr."""
    cols = set(df.columns)
    expr = effective_tariff_expr(
        default_tariff=default_tariff,
        has_eff_col="effective_tariff_cop_per_kwh" in cols,
        has_unit_col="active_unit_cop" in cols,
        has_sub_col="subsidy_share" in cols,
        has_bill_col="current_bill_cop" in cols and "monthly_kwh" in cols,
    )
    return df.select(expr.alias("_tar"))["_tar"].to_numpy().astype(np.float64)


@dataclass(frozen=True)
class TariffRiskResult:
    scores: pl.DataFrame
    model_metrics: dict[str, Any]
    model_artifact: dict[str, Any] = field(default_factory=dict)


def _balanced_sample_weights(y: np.ndarray) -> np.ndarray:
    n = float(len(y))
    pos = max(1.0, float((y == 1).sum()))
    neg = max(1.0, float((y == 0).sum()))
    w_pos = n / (2.0 * pos)
    w_neg = n / (2.0 * neg)
    return np.where(y == 1, w_pos, w_neg)


def _fit_monotone_platt(raw_scores: np.ndarray, y: np.ndarray) -> tuple[float, float]:
    """Fit Platt sigmoid p = 1 / (1 + exp(a * s + b)) enforcing a < 0 (non-decreasing in s)."""
    s = np.asarray(raw_scores, dtype=np.float64)
    y_f = np.asarray(y, dtype=np.float64)

    def _loss_and_grad(params: np.ndarray) -> tuple[float, np.ndarray]:
        a, b = float(params[0]), float(params[1])
        z = np.clip(a * s + b, -40.0, 40.0)
        # log(1 + exp(z)) - (1 - y) * z == logaddexp(0, z) - (1 - y) * z
        loss = float(np.mean(np.logaddexp(0.0, z) - (1.0 - y_f) * z))
        loss += 1e-4 * (a * a + b * b)
        p_neg = 1.0 / (1.0 + np.exp(-z))  # exp(z) / (1 + exp(z))
        err = p_neg - (1.0 - y_f)
        grad_a = float(np.mean(err * s)) + 2e-4 * a
        grad_b = float(np.mean(err)) + 2e-4 * b
        return loss, np.array([grad_a, grad_b], dtype=np.float64)

    res = minimize(
        _loss_and_grad,
        x0=np.array([-1.0, 0.0], dtype=np.float64),
        jac=True,
        method="L-BFGS-B",
        bounds=[(None, -1e-4), (None, None)],
    )
    return float(res.x[0]), float(res.x[1])


def _fit_monotonic_logistic(
    X: np.ndarray,
    y: np.ndarray,
    mono_flags: list[int],
    reg_c: float = 0.5,
) -> dict[str, Any]:
    """Fit L2 logistic regression with non-negativity bounds on monotonic economic predictors."""
    scaler = StandardScaler()
    Z = scaler.fit_transform(X)
    safe_scale = np.where(np.abs(scaler.scale_) > 1e-12, scaler.scale_, 1.0)
    Z = (X - scaler.mean_) / safe_scale

    n_samples, n_features = Z.shape
    sample_w = _balanced_sample_weights(y)
    y_f = y.astype(np.float64)
    l2_alpha = 1.0 / max(1e-4, reg_c)

    def _loss_and_grad(params: np.ndarray) -> tuple[float, np.ndarray]:
        w = params[:n_features]
        b = float(params[n_features])
        logits = np.clip(Z @ w + b, -40.0, 40.0)
        bce = np.sum(sample_w * (np.logaddexp(0.0, logits) - y_f * logits)) / max(1, n_samples)
        loss = float(bce + 0.5 * l2_alpha * float(np.sum(w * w)) / max(1, n_samples))

        probs = 1.0 / (1.0 + np.exp(-logits))
        diff = sample_w * (probs - y_f) / max(1, n_samples)
        grad_w = (Z.T @ diff) + (l2_alpha / max(1, n_samples)) * w
        grad_b = float(np.sum(diff))
        return loss, np.concatenate([grad_w, np.array([grad_b], dtype=np.float64)])

    bounds: list[tuple[float | None, float | None]] = [
        (0.0, None) if flag == 1 else (None, None) for flag in mono_flags
    ]
    bounds.append((None, None))

    res = minimize(
        _loss_and_grad,
        x0=np.zeros(n_features + 1, dtype=np.float64),
        jac=True,
        method="L-BFGS-B",
        bounds=bounds,
        options={"maxiter": 500},
    )
    coef = res.x[:n_features]
    intercept = float(res.x[n_features])
    raw_logits = Z @ coef + intercept
    cal_a, cal_b = _fit_monotone_platt(raw_logits, y)

    return {
        "scaler_mean": [float(v) for v in scaler.mean_],
        "scaler_scale": [float(v) for v in safe_scale],
        "coef": [float(v) for v in coef],
        "intercept": intercept,
        "calibrator_a": cal_a,
        "calibrator_b": cal_b,
    }


def _serialize_hgb_fold(
    est: HistGradientBoostingClassifier,
    cal_a: float,
    cal_b: float,
) -> dict[str, Any]:
    """Serialize sklearn HistGradientBoostingClassifier trees to pure JSON (zero pickle)."""
    baseline = float(np.asarray(est._baseline_prediction, dtype=np.float64).ravel()[0])
    trees: list[dict[str, Any]] = []
    for stage in est._predictors:
        nodes = stage[0].nodes
        trees.append(
            {
                "is_leaf": [bool(v) for v in nodes["is_leaf"]],
                "feature_idx": [int(v) for v in nodes["feature_idx"]],
                "num_threshold": [float(v) for v in nodes["num_threshold"]],
                "left": [int(v) for v in nodes["left"]],
                "right": [int(v) for v in nodes["right"]],
                "value": [float(v) for v in nodes["value"]],
                "missing_go_to_left": [bool(v) for v in nodes["missing_go_to_left"]],
            }
        )
    return {
        "baseline_prediction": baseline,
        "trees": trees,
        "calibrator_a": float(cal_a),
        "calibrator_b": float(cal_b),
    }


def _predict_hgb_fold_raw(hgb_fold: dict[str, Any], feature_matrix: np.ndarray) -> np.ndarray:
    """Evaluate serialized HGB trees in pure vectorized NumPy."""
    n = feature_matrix.shape[0]
    raw = np.full(n, float(hgb_fold["baseline_prediction"]), dtype=np.float64)
    row_idx = np.arange(n)

    for tree in hgb_fold["trees"]:
        is_leaf = np.asarray(tree["is_leaf"], dtype=bool)
        feat_idx = np.asarray(tree["feature_idx"], dtype=np.int64)
        thresh = np.asarray(tree["num_threshold"], dtype=np.float64)
        left = np.asarray(tree["left"], dtype=np.int64)
        right = np.asarray(tree["right"], dtype=np.int64)
        value = np.asarray(tree["value"], dtype=np.float64)
        missing_left = np.asarray(tree["missing_go_to_left"], dtype=bool)

        node_idx = np.zeros(n, dtype=np.int64)
        active = ~is_leaf[node_idx]
        while np.any(active):
            act_rows = row_idx[active]
            act_nodes = node_idx[active]
            vals = feature_matrix[act_rows, feat_idx[act_nodes]]
            is_nan = np.isnan(vals)
            go_left = np.where(is_nan, missing_left[act_nodes], vals <= thresh[act_nodes])
            node_idx[active] = np.where(go_left, left[act_nodes], right[act_nodes])
            active = ~is_leaf[node_idx]
        raw += value[node_idx]
    return raw


def _fit_monotonic_hgb(
    X: np.ndarray,
    y: np.ndarray,
    mono_flags: list[int],
    groups: np.ndarray | None = None,
) -> tuple[HistGradientBoostingClassifier, dict[str, Any]]:
    """Fit monotonic HistGradientBoostingClassifier with internal OOF Platt calibration."""
    min_leaf = max(4, min(12, X.shape[0] // 8))
    est_params = {
        "max_depth": 3,
        "max_iter": 60,
        "min_samples_leaf": min_leaf,
        "l2_regularization": 2.0,
        "monotonic_cst": mono_flags,
        "random_state": 42,
    }

    min_class = int(min((y == 1).sum(), (y == 0).sum())) if len(y) > 0 else 0
    oof_raw = np.zeros(X.shape[0], dtype=np.float64)
    has_oof = False

    if min_class >= 2 and X.shape[0] >= 9:
        inner_splits: list[tuple[np.ndarray, np.ndarray]] = []
        if groups is not None:
            n_unique_groups = len(set(groups.tolist()))
            if n_unique_groups >= 3:
                inner_splits = list(
                    GroupKFold(n_splits=min(3, n_unique_groups)).split(X, y, groups)
                )
        if not inner_splits:
            n_inner = min(3, min_class)
            if n_inner >= 2:
                inner_splits = list(
                    StratifiedKFold(n_splits=n_inner, shuffle=True, random_state=42).split(X, y)
                )

        if inner_splits:
            populated = np.zeros(X.shape[0], dtype=bool)
            for tr_i, va_i in inner_splits:
                y_in = y[tr_i]
                if min((y_in == 1).sum(), (y_in == 0).sum()) < 1:
                    continue
                inner_est = HistGradientBoostingClassifier(**est_params)
                inner_est.fit(X[tr_i], y_in, sample_weight=_balanced_sample_weights(y_in))
                oof_raw[va_i] = inner_est.decision_function(X[va_i])
                populated[va_i] = True
            has_oof = bool(np.all(populated))

    sample_w = _balanced_sample_weights(y)
    est = HistGradientBoostingClassifier(**est_params)
    est.fit(X, y, sample_weight=sample_w)
    raw_for_platt = oof_raw if has_oof else est.decision_function(X)
    cal_a, cal_b = _fit_monotone_platt(raw_for_platt, y)
    return est, _serialize_hgb_fold(est, cal_a, cal_b)


def predict_calibrated_probability(
    model_artifact: dict[str, Any],
    feature_matrix: np.ndarray,
) -> np.ndarray:
    """Evaluate serialized monotonic Logistic or HGB ensemble using pure NumPy (zero pickle)."""
    model_family = str(model_artifact.get("model_family") or "monotonic_logistic")
    if model_family == "monotonic_hgb" and model_artifact.get("hgb_folds"):
        hgb_probs: list[np.ndarray] = []
        for fold in model_artifact["hgb_folds"]:
            raw = _predict_hgb_fold_raw(fold, feature_matrix)
            cal_a = float(fold["calibrator_a"])
            cal_b = float(fold["calibrator_b"])
            exponent = np.clip(cal_a * raw + cal_b, -50.0, 50.0)
            hgb_probs.append(1.0 / (1.0 + np.exp(exponent)))
        return np.clip(np.mean(np.vstack(hgb_probs), axis=0), 0.01, 0.99)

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


def _aggregate_billing_leak_safe(
    billing_df: pl.DataFrame,
    base_ids: pl.DataFrame,
    tariff_cop_per_kwh: float,
) -> tuple[pl.DataFrame, pl.DataFrame, str]:
    """Build per-household current summary + matured cycle-lag panel strictly using <= t-1."""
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
        (
            pl.col("active_unit_cop").cast(pl.Float64)
            if "active_unit_cop" in billing_df.columns
            else pl.lit(None, dtype=pl.Float64)
        ).alias("_raw_active_unit_cop"),
        (
            pl.col("billed_kwh").cast(pl.Float64)
            if "billed_kwh" in billing_df.columns
            else pl.lit(None, dtype=pl.Float64)
        ).alias("_raw_billed_kwh"),
    ).sort(["household_id", "billing_period"])

    all_hist = sorted_all.group_by("household_id").agg(
        pl.col("bill_amount_cop").last().alias("_latest_any_bill_cop"),
        pl.col("subsidy_cop").last().alias("_latest_any_subsidy_cop"),
        pl.col("_reactive_surcharge_cop").sum().round(2).alias("reactive_surcharge_total_cop"),
        (pl.col("_mora_interest_cop") > 0.0).sum().cast(pl.Int64).alias("mora_interest_months"),
        pl.col("_raw_active_unit_cop")
        .filter(
            pl.col("_raw_active_unit_cop").is_not_null() & (pl.col("_raw_active_unit_cop") > 0.0)
        )
        .tail(3)
        .median()
        .alias("active_unit_cop"),
        pl.col("_raw_billed_kwh")
        .filter(pl.col("_raw_billed_kwh").is_not_null() & (pl.col("_raw_billed_kwh") > 0.0))
        .last()
        .alias("billed_kwh"),
    )

    if "is_matured" in sorted_all.columns:
        matured_only = sorted_all.filter(pl.col("is_matured").fill_null(True))
        sorted_bill = matured_only if not matured_only.is_empty() else sorted_all
    else:
        sorted_bill = sorted_all

    counts = sorted_bill.group_by("household_id").len()
    multi_count = int(counts.filter(pl.col("len") >= 2).height)
    use_lag = counts.height > 0 and (multi_count / counts.height) >= 0.5
    model_mode = "prospective_lag" if use_lag else "cross_sectional_fallback"

    log_denom = math.log1p(OVERDUE_LOG_REF_DAYS)
    sorted_bill = sorted_bill.with_columns(
        (
            (pl.col("days_overdue") > MORA_DAYS_THRESHOLD)
            | pl.col("payment_status")
            .str.to_lowercase()
            .is_in(["en_mora", "mora", "overdue", "vencido"])
        )
        .cast(pl.Float64)
        .alias("_is_mora_row")
    )

    last_rows = (
        sorted_bill.group_by("household_id")
        .agg(
            pl.col("bill_amount_cop").last().alias("_last_matured_bill_cop"),
            pl.col("bill_amount_cop").median().alias("_med_matured_bill_cop"),
            pl.col("days_overdue").last().alias("days_overdue"),
            pl.col("payment_status").last().alias("_last_status"),
            pl.col("subsidy_cop").last().alias("_last_subsidy"),
            pl.col("_is_mora_row").mean().fill_null(0.0).alias("_matured_mora_rate"),
            pl.len().alias("_n_periods"),
        )
        .join(all_hist, on="household_id", how="left")
        .with_columns(
            pl.when(
                pl.col("_latest_any_bill_cop").is_not_null()
                & (pl.col("_latest_any_bill_cop") > 0.0)
            )
            .then(pl.col("_latest_any_bill_cop"))
            .otherwise(pl.col("_last_matured_bill_cop"))
            .alias("current_bill_cop"),
            pl.coalesce([pl.col("_latest_any_subsidy_cop"), pl.col("_last_subsidy")]).alias(
                "_latest_subsidy"
            ),
        )
    )

    if use_lag:
        numbered = sorted_bill.with_columns(
            pl.int_range(pl.len()).over("household_id").alias("_idx"),
            pl.len().over("household_id").alias("_total_n"),
        )
        prior_only = numbered.filter(pl.col("_idx") < (pl.col("_total_n") - 1))
        prior_agg = prior_only.group_by("household_id").agg(
            pl.col("bill_amount_cop").last().alias("_pred_bill"),
            pl.col("bill_amount_cop").median().alias("_median_prior_bill"),
            pl.col("subsidy_cop").last().alias("_pred_subsidy"),
            pl.col("days_overdue").last().alias("_prior_days_overdue"),
        )
        merged = last_rows.join(prior_agg, on="household_id", how="left").with_columns(
            pl.coalesce([pl.col("_pred_bill"), pl.col("current_bill_cop")]).alias("_model_bill"),
            pl.coalesce([pl.col("_pred_subsidy"), pl.col("_latest_subsidy")]).alias(
                "_model_subsidy"
            ),
            pl.col("_prior_days_overdue").fill_null(0).alias("_prior_days"),
            pl.col("_matured_mora_rate").alias("prior_mora_rate"),
            pl.when(
                pl.col("_median_prior_bill").is_not_null()
                & (pl.col("_median_prior_bill") > 0.0)
                & pl.col("current_bill_cop").is_not_null()
            )
            .then(
                (
                    (pl.col("current_bill_cop") - pl.col("_median_prior_bill"))
                    / pl.col("_median_prior_bill")
                ).clip(-0.5, 1.0)
            )
            .otherwise(0.0)
            .alias("_bill_trend"),
        )
    else:
        merged = last_rows.with_columns(
            pl.col("current_bill_cop").alias("_model_bill"),
            pl.col("_latest_subsidy").alias("_model_subsidy"),
            pl.lit(0).cast(pl.Int64).alias("_prior_days"),
            pl.lit(0.0).alias("prior_mora_rate"),
            pl.lit(0.0).alias("_bill_trend"),
        )

    merged = merged.with_columns(
        pl.when((pl.col("current_bill_cop") + pl.col("_latest_subsidy")) > 0.0)
        .then(pl.col("_latest_subsidy") / (pl.col("current_bill_cop") + pl.col("_latest_subsidy")))
        .otherwise(0.0)
        .clip(0.0, 1.0)
        .alias("subsidy_share"),
        pl.when((pl.col("_model_bill") + pl.col("_model_subsidy")) > 0.0)
        .then(pl.col("_model_subsidy") / (pl.col("_model_bill") + pl.col("_model_subsidy")))
        .otherwise(0.0)
        .clip(0.0, 1.0)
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
        (pl.col("_prior_days").clip(lower_bound=0).cast(pl.Float64).log1p() / log_denom)
        .clip(0.0, 1.0)
        .alias("_prior_overdue_norm"),
        pl.col("prior_mora_rate").clip(0.0, 1.0).alias("_prior_mora_rate"),
    )

    bill_agg = base_ids.join(
        merged.select(
            "household_id",
            "current_bill_cop",
            "days_overdue",
            "_model_bill",
            "subsidy_share",
            "_subsidy_share",
            "_bill_trend",
            "_target_mora",
            "_prior_overdue_norm",
            "prior_mora_rate",
            "_prior_mora_rate",
            "reactive_surcharge_total_cop",
            "mora_interest_months",
            "active_unit_cop",
            "billed_kwh",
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
        pl.col("subsidy_share").fill_null(0.0).clip(0.0, 1.0),
        pl.col("_subsidy_share").fill_null(0.0).clip(0.0, 1.0),
        pl.col("_bill_trend").fill_null(0.0),
        pl.col("_target_mora").fill_null(0).cast(pl.Int64),
        pl.col("_prior_overdue_norm").fill_null(0.0),
        pl.col("prior_mora_rate").fill_null(0.0),
        pl.col("_prior_mora_rate").fill_null(0.0),
        pl.col("reactive_surcharge_total_cop").fill_null(0.0),
        pl.col("mora_interest_months").fill_null(0).cast(pl.Int64),
    )

    # Panel table across all matured cycles >= 1 using strictly <= t-1 predictors
    panel_df = (
        sorted_bill.with_columns(
            pl.col("days_overdue").shift(1).over("household_id").alias("_prev_days"),
            pl.col("bill_amount_cop").shift(1).over("household_id").alias("_prev_bill"),
            pl.col("subsidy_cop").shift(1).over("household_id").alias("_prev_sub"),
            pl.col("_is_mora_row").shift(1).fill_null(0.0).over("household_id").alias("_prev_mora"),
            pl.col("bill_amount_cop")
            .shift(1)
            .rolling_median(window_size=12, min_samples=1)
            .over("household_id")
            .alias("_med_prev_bill"),
            pl.int_range(pl.len()).over("household_id").alias("_cycle_idx"),
        )
        .with_columns(
            (
                pl.col("_prev_mora").cum_sum().over("household_id")
                / pl.col("_cycle_idx").clip(lower_bound=1)
            )
            .clip(0.0, 1.0)
            .alias("_prior_mora_rate")
        )
        .filter(pl.col("_cycle_idx") >= 1)
        .with_columns(
            (
                pl.col("_prev_days").fill_null(0).clip(lower_bound=0).cast(pl.Float64).log1p()
                / log_denom
            )
            .clip(0.0, 1.0)
            .alias("_prior_overdue_norm"),
            pl.col("_prev_bill").fill_null(0.0).alias("_model_bill"),
            pl.when(
                (pl.col("_prev_bill").fill_null(0.0) + pl.col("_prev_sub").fill_null(0.0)) > 0.0
            )
            .then(
                pl.col("_prev_sub").fill_null(0.0)
                / (pl.col("_prev_bill").fill_null(0.0) + pl.col("_prev_sub").fill_null(0.0))
            )
            .otherwise(0.0)
            .clip(0.0, 1.0)
            .alias("_subsidy_share"),
            pl.when(pl.col("_med_prev_bill").is_not_null() & (pl.col("_med_prev_bill") > 0.0))
            .then(
                (
                    (pl.col("_prev_bill").fill_null(0.0) - pl.col("_med_prev_bill"))
                    / pl.col("_med_prev_bill")
                ).clip(-0.5, 1.0)
            )
            .otherwise(0.0)
            .alias("_bill_trend"),
            pl.col("_is_mora_row").cast(pl.Int64).alias("_target_mora"),
        )
        .select(
            "household_id",
            "billing_period",
            "_model_bill",
            "_subsidy_share",
            "_bill_trend",
            "_prior_overdue_norm",
            "_prior_mora_rate",
            "_target_mora",
        )
    )
    return bill_agg, panel_df, model_mode


def _prepare_panel_training_df(
    panel_df: pl.DataFrame,
    suff_df: pl.DataFrame,
    bill_scale: float,
    ami_lf: pl.LazyFrame | pl.DataFrame | None,
    peak_hours: list[int] | tuple[int, ...],
    extra_cols: list[str],
) -> tuple[pl.DataFrame, str]:
    """Attach lag-safe AMI features (`timestamp < billing_period`) to panel cycles."""
    suff_ids = suff_df.select(["household_id", "_notifications_norm"])
    panel = panel_df.join(suff_ids, on="household_id", how="inner").with_columns(
        (pl.col("_model_bill") / bill_scale).clip(0.0, 2.0).alias("_bill_ratio")
    )
    if panel.is_empty():
        return panel, "prospective_lag"

    if ami_lf is not None:
        cutoffs = panel.select("household_id", pl.col("billing_period").alias("cycle_date"))
        ami_until = compute_ami_features_until(ami_lf, cutoffs, peak_hours=peak_hours)
        panel = (
            panel.with_columns(normalize_cycle_date_expr("billing_period").alias("cycle_date"))
            .join(ami_until, on=["household_id", "cycle_date"], how="left")
            .drop("cycle_date")
        )
    else:
        static_cols = [c for c in extra_cols if c in suff_df.columns]
        if static_cols:
            panel = panel.join(
                suff_df.select(["household_id", *static_cols]), on="household_id", how="left"
            )

    n_unique_hh = panel["household_id"].n_unique()
    mode = (
        "panel_oof_groupkfold" if (panel.height >= 24 and n_unique_hh >= 5) else "prospective_lag"
    )
    return panel, mode


def _build_signed_attributions(
    feature_names: list[str],
    X_live: np.ndarray,
    model_artifact: dict[str, Any],
    open_arrears_boost: np.ndarray,
    peak_hours: list[int] | tuple[int, ...] = (18, 19, 20, 21),
) -> list[str]:
    """Compute signed per-household local attributions from the winning ensemble."""
    n_rows, n_feats = X_live.shape
    feat_labels = _feature_labels_es(peak_hours)
    prot_labels = _protective_labels_es(peak_hours)
    model_family = str(model_artifact.get("model_family") or "monotonic_logistic")
    contribs = np.zeros((n_rows, n_feats), dtype=np.float64)

    if model_family == "monotonic_hgb" and model_artifact.get("hgb_folds"):
        medians = np.asarray(
            [float(model_artifact.get("feature_medians", {}).get(f, 0.0)) for f in feature_names],
            dtype=np.float64,
        )
        base_p = predict_calibrated_probability(model_artifact, X_live)
        for j in range(n_feats):
            X_cf = X_live.copy()
            X_cf[:, j] = medians[j]
            cf_p = predict_calibrated_probability(model_artifact, X_cf)
            contribs[:, j] = base_p - cf_p
    else:
        fold_cals = model_artifact.get("fold_calibrators") or []
        if fold_cals:
            acc = np.zeros((n_rows, n_feats), dtype=np.float64)
            for fold in fold_cals:
                mean = np.asarray(fold["scaler_mean"], dtype=np.float64)
                scale = np.asarray(fold["scaler_scale"], dtype=np.float64)
                coef = np.asarray(fold["coef"], dtype=np.float64)
                cal_a = float(fold["calibrator_a"])
                safe_scale = np.where(np.abs(scale) > 1e-12, scale, 1.0)
                # Positive cal_a is negative -> -cal_a > 0 so positive contribution increases risk
                acc += ((X_live - mean) / safe_scale) * coef[None, :] * max(0.25, -cal_a) * 0.25
            contribs = acc / len(fold_cals)

    if "_prior_overdue_norm" in feature_names:
        idx_od = feature_names.index("_prior_overdue_norm")
        contribs[:, idx_od] = np.where(
            open_arrears_boost > 0.0,
            np.maximum(contribs[:, idx_od], open_arrears_boost),
            contribs[:, idx_od],
        )

    driver_jsons: list[str] = []
    for row_idx in range(n_rows):
        row_c = contribs[row_idx]
        order = np.argsort(-np.abs(row_c))
        entries: list[dict[str, Any]] = []
        for j in order:
            val = float(row_c[j])
            if abs(val) < 0.005:
                continue
            fname = feature_names[j]
            direction = "increases_risk" if val > 0 else "reduces_risk"
            label = (
                feat_labels.get(fname, fname)
                if val > 0
                else prot_labels.get(fname, feat_labels.get(fname, fname))
            )
            entries.append(
                {
                    "feature": fname,
                    "label": label,
                    "contribution": round(val, 4),
                    "direction": direction,
                }
            )
            if len(entries) >= 4:
                break

        if not entries and len(order) > 0:
            j0 = int(order[0])
            fname = feature_names[j0]
            val0 = float(row_c[j0])
            direction0 = "increases_risk" if val0 >= 0 else "reduces_risk"
            label0 = (
                feat_labels.get(fname, fname)
                if val0 >= 0
                else prot_labels.get(fname, feat_labels.get(fname, fname))
            )
            entries.append(
                {
                    "feature": fname,
                    "label": label0,
                    "contribution": round(val0, 4),
                    "direction": direction0,
                }
            )
        driver_jsons.append(json.dumps(entries, ensure_ascii=False))
    return driver_jsons


def evaluate_supervised_tariff_risk(
    billing_df: pl.DataFrame | None,
    features_df: pl.DataFrame,
    tariff_shock_pct: float = 0.15,
    tariff_cop_per_kwh: float = DEFAULT_TARIFF_COP_PER_KWH,
    notifications_df: pl.DataFrame | None = None,
    open_arrears_df: pl.DataFrame | None = None,
    ami_lf: pl.LazyFrame | pl.DataFrame | None = None,
    peak_hours: list[int] | tuple[int, ...] = (18, 19, 20, 21),
) -> TariffRiskResult:
    """Estimate OOF-calibrated delinquency probability (GroupKFold benchmark) + tariff exposure."""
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

    panel_df = pl.DataFrame()
    if billing_df is None or billing_df.is_empty():
        model_mode = "cross_sectional_fallback"
        bill_agg = base_ids.with_columns(
            (pl.col("monthly_kwh") * tariff_cop_per_kwh).alias("current_bill_cop"),
            (pl.col("monthly_kwh") * tariff_cop_per_kwh).alias("_model_bill"),
            pl.lit(0).cast(pl.Int64).alias("days_overdue"),
            pl.lit(0.0).alias("subsidy_share"),
            pl.lit(0.0).alias("_subsidy_share"),
            pl.lit(0.0).alias("_bill_trend"),
            pl.lit(0).cast(pl.Int64).alias("_target_mora"),
            pl.lit(0.0).alias("_prior_overdue_norm"),
            pl.lit(0.0).alias("prior_mora_rate"),
            pl.lit(0.0).alias("_prior_mora_rate"),
            pl.lit(0.0).alias("reactive_surcharge_total_cop"),
            pl.lit(0).cast(pl.Int64).alias("mora_interest_months"),
            pl.lit(None, dtype=pl.Float64).alias("active_unit_cop"),
            pl.lit(None, dtype=pl.Float64).alias("billed_kwh"),
        )
    else:
        bill_agg, panel_df, model_mode = _aggregate_billing_leak_safe(
            billing_df, base_ids, tariff_cop_per_kwh
        )

    bill_agg = bill_agg.with_columns(
        effective_tariff_expr(
            default_tariff=tariff_cop_per_kwh,
            has_eff_col=False,
            has_unit_col=True,
            has_sub_col=True,
            has_bill_col=True,
        ).alias("effective_tariff_cop_per_kwh")
    )

    # Integrate active open arrears (dias_mora.csv + fecha_pago.csv) without triple-counting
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

    log_denom = math.log1p(OVERDUE_LOG_REF_DAYS)
    bill_agg = bill_agg.with_columns(
        pl.max_horizontal(pl.col("days_overdue"), pl.col("open_arrears_max_days"))
        .cast(pl.Int64)
        .alias("days_overdue"),
    ).with_columns(
        pl.max_horizontal(
            pl.col("_prior_overdue_norm"),
            (pl.col("days_overdue").clip(lower_bound=0).cast(pl.Float64).log1p() / log_denom).clip(
                0.0, 1.0
            ),
        ).alias("_live_overdue_norm")
    )

    bill_p90 = float(bill_agg["current_bill_cop"].quantile(0.90) or 300_000.0)
    bill_scale = max(bill_p90, 100_000.0)

    enriched = bill_agg.with_columns(
        (pl.col("current_bill_cop") / bill_scale).clip(0.0, 2.0).alias("_bill_ratio"),
        (pl.col("current_bill_cop") / bill_scale).clip(0.0, 2.0).alias("_current_bill_ratio"),
        pl.when(pl.col("coverage_status") != "sufficient")
        .then(0.0)
        .otherwise(
            (
                38.0 * (pl.col("current_bill_cop") / bill_scale).clip(0.0, 1.0)
                + 25.0 * pl.col("subsidy_share").clip(0.0, 1.0)
                + 20.0 * (pl.col("peak_share").fill_null(0.0) * 2.0).clip(0.0, 1.0)
                + 17.0
                * (
                    pl.col("days_overdue").clip(lower_bound=0).cast(pl.Float64).log1p() / log_denom
                ).clip(0.0, 1.0)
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
            "_prior_mora_rate" if model_mode == "prospective_lag" else None,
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
        "model_benchmark": [],
        "target_definition": TARGET_DEFINITION_ES,
        "cancelada_policy": CANCELADA_POLICY_ES,
        "mora_cop_at_risk": 0.0,
    }
    model_artifact: dict[str, Any] = {
        "supervised_model_used": False,
        "model_family": "monotonic_logistic",
        "model_mode": model_mode,
        "feature_names": candidate_features,
        "bill_scale": float(bill_scale),
        "fold_calibrators": [],
        "hgb_folds": [],
        "model_benchmark": [],
        "feature_medians": {},
        "target_definition": TARGET_DEFINITION_ES,
        "cancelada_policy": CANCELADA_POLICY_ES,
    }

    prob_df: pl.DataFrame | None = None

    # Build panel training table when multi-period billing exists
    train_df = suff_df
    use_group_cv = False
    if model_mode == "prospective_lag" and not panel_df.is_empty() and not suff_df.is_empty():
        panel_ready, resolved_mode = _prepare_panel_training_df(
            panel_df=panel_df,
            suff_df=suff_df,
            bill_scale=bill_scale,
            ami_lf=ami_lf,
            peak_hours=peak_hours,
            extra_cols=extra_cols,
        )
        if panel_ready.height >= 16:
            train_df = panel_ready
            model_mode = resolved_mode
            use_group_cv = resolved_mode == "panel_oof_groupkfold"

    if train_df.height >= 12 and candidate_features:
        y = train_df["_target_mora"].to_numpy()
        pos_count = int((y == 1).sum())
        neg_count = int((y == 0).sum())
        min_class = min(pos_count, neg_count)
        if min_class >= 4:
            X = np.nan_to_num(
                train_df.select(candidate_features).fill_null(0.0).to_numpy().astype(np.float64),
                nan=0.0,
            )
            mono_flags = [
                1 if fname in MONOTONIC_INCREASING_FEATURES else 0 for fname in candidate_features
            ]

            groups = train_df["household_id"].to_numpy()
            n_unique_groups = len(set(groups.tolist()))
            if use_group_cv and n_unique_groups >= 5:
                n_folds = min(5, n_unique_groups)
                splits = list(GroupKFold(n_splits=n_folds).split(X, y, groups))
            else:
                n_folds = int(min(5, min_class))
                splits = list(
                    StratifiedKFold(n_splits=n_folds, shuffle=True, random_state=42).split(X, y)
                )

            oof_lr = np.zeros(train_df.height, dtype=np.float64)
            oof_hgb = np.zeros(train_df.height, dtype=np.float64)
            lr_folds: list[dict[str, Any]] = []
            hgb_folds: list[dict[str, Any]] = []
            hgb_val_splits: list[tuple[np.ndarray, dict[str, Any], np.ndarray]] = []
            bill_ratio_idx = (
                candidate_features.index("_bill_ratio")
                if "_bill_ratio" in candidate_features
                else None
            )
            raw_bill_vec = (
                train_df["_model_bill"].fill_null(0.0).to_numpy().astype(np.float64)
                if "_model_bill" in train_df.columns
                else train_df["current_bill_cop"].fill_null(0.0).to_numpy().astype(np.float64)
            )

            for train_idx, val_idx in splits:
                y_tr = y[train_idx]
                tr_min = int(min((y_tr == 1).sum(), (y_tr == 0).sum()))
                if tr_min < 2:
                    fallback_p = float(y_tr.mean())
                    oof_lr[val_idx] = fallback_p
                    oof_hgb[val_idx] = fallback_p
                    continue

                X_tr_fold = X[train_idx].copy()
                X_val_fold = X[val_idx].copy()
                if bill_ratio_idx is not None and len(train_idx) > 0:
                    fold_bill_p90 = float(np.quantile(raw_bill_vec[train_idx], 0.90))
                    fold_bill_scale = max(fold_bill_p90, 100_000.0)
                    X_tr_fold[:, bill_ratio_idx] = np.clip(
                        raw_bill_vec[train_idx] / fold_bill_scale, 0.0, 2.0
                    )
                    X_val_fold[:, bill_ratio_idx] = np.clip(
                        raw_bill_vec[val_idx] / fold_bill_scale, 0.0, 2.0
                    )

                lr_fold = _fit_monotonic_logistic(X_tr_fold, y_tr, mono_flags, reg_c=0.5)
                lr_folds.append(lr_fold)
                oof_lr[val_idx] = predict_calibrated_probability(
                    {"model_family": "monotonic_logistic", "fold_calibrators": [lr_fold]},
                    X_val_fold,
                )

                _, hgb_fold = _fit_monotonic_hgb(
                    X_tr_fold, y_tr, mono_flags, groups=groups[train_idx]
                )
                hgb_folds.append(hgb_fold)
                hgb_val_splits.append((val_idx, hgb_fold, X_val_fold))
                oof_hgb[val_idx] = predict_calibrated_probability(
                    {"model_family": "monotonic_hgb", "hgb_folds": [hgb_fold]},
                    X_val_fold,
                )

            if not lr_folds:
                lr_folds.append(_fit_monotonic_logistic(X, y, mono_flags, reg_c=0.5))
            if not hgb_folds:
                _, hgb_single = _fit_monotonic_hgb(X, y, mono_flags, groups=groups)
                hgb_folds.append(hgb_single)

            oof_lr = np.clip(oof_lr, 0.01, 0.99)
            oof_hgb = np.clip(oof_hgb, 0.01, 0.99)

            lr_metrics = {
                "model_name": "LogisticRegression (L2 monotónica + CalibratedSigmoid)",
                "roc_auc": round(float(roc_auc_score(y, oof_lr)), 4),
                "pr_auc": round(float(average_precision_score(y, oof_lr)), 4),
                "brier_score": round(float(brier_score_loss(y, oof_lr)), 4),
            }
            hgb_metrics = {
                "model_name": "HistGradientBoostingClassifier (monotónico + CalibratedSigmoid)",
                "roc_auc": round(float(roc_auc_score(y, oof_hgb)), 4),
                "pr_auc": round(float(average_precision_score(y, oof_hgb)), 4),
                "brier_score": round(float(brier_score_loss(y, oof_hgb)), 4),
            }

            # Select winner by lowest Brier score (tie-break by highest PR-AUC)
            lr_wins = (lr_metrics["brier_score"], -lr_metrics["pr_auc"]) <= (
                hgb_metrics["brier_score"],
                -hgb_metrics["pr_auc"],
            )
            winner_family = "monotonic_logistic" if lr_wins else "monotonic_hgb"
            winner_metrics = lr_metrics if lr_wins else hgb_metrics
            model_benchmark = [
                {**lr_metrics, "selected": bool(lr_wins)},
                {**hgb_metrics, "selected": bool(not lr_wins)},
            ]

            feature_medians = {
                fname: round(float(np.median(X[:, idx])), 6)
                for idx, fname in enumerate(candidate_features)
            }

            model_artifact = {
                "supervised_model_used": True,
                "model_family": winner_family,
                "model_name": winner_metrics["model_name"],
                "model_mode": model_mode,
                "feature_names": candidate_features,
                "bill_scale": float(bill_scale),
                "feature_medians": feature_medians,
                "fold_calibrators": lr_folds if winner_family == "monotonic_logistic" else [],
                "hgb_folds": hgb_folds if winner_family == "monotonic_hgb" else [],
                "model_benchmark": model_benchmark,
                "target_definition": TARGET_DEFINITION_ES,
                "cancelada_policy": CANCELADA_POLICY_ES,
            }

            # Global feature importance from winning family (abs coef or OOF permutation drop)
            if winner_family == "monotonic_logistic":
                mean_abs_coefs = np.mean(
                    [np.abs(np.asarray(f["coef"], dtype=np.float64)) for f in lr_folds], axis=0
                )
                ranked_global = sorted(
                    zip(candidate_features, mean_abs_coefs, strict=True),
                    key=lambda pair: float(pair[1]),
                    reverse=True,
                )
            else:
                base_brier = float(brier_score_loss(y, oof_hgb))
                rng = np.random.default_rng(42)
                importances: list[float] = []
                for j in range(len(candidate_features)):
                    if hgb_val_splits:
                        oof_perm = oof_hgb.copy()
                        for val_idx, hgb_fold, X_val_fold in hgb_val_splits:
                            X_val_perm = X_val_fold.copy()
                            X_val_perm[:, j] = rng.permutation(X_val_perm[:, j])
                            oof_perm[val_idx] = predict_calibrated_probability(
                                {"model_family": "monotonic_hgb", "hgb_folds": [hgb_fold]},
                                X_val_perm,
                            )
                        p_perm = np.clip(oof_perm, 0.01, 0.99)
                    else:
                        X_perm = X.copy()
                        X_perm[:, j] = rng.permutation(X_perm[:, j])
                        p_perm = predict_calibrated_probability(model_artifact, X_perm)
                    importances.append(max(0.0, float(brier_score_loss(y, p_perm)) - base_brier))
                ranked_global = sorted(
                    zip(candidate_features, importances, strict=True),
                    key=lambda pair: float(pair[1]),
                    reverse=True,
                )

            feat_labels = _feature_labels_es(peak_hours)
            model_metrics = {
                "supervised_model_used": True,
                "model_name": winner_metrics["model_name"],
                "model_mode": model_mode,
                "cv_folds": n_folds,
                "positive_rate": round(float(pos_count / train_df.height), 4),
                "roc_auc": winner_metrics["roc_auc"],
                "pr_auc": winner_metrics["pr_auc"],
                "brier_score": winner_metrics["brier_score"],
                "top_features": [
                    {
                        "feature": f,
                        "label": feat_labels.get(f, f),
                        "importance": round(float(w), 4),
                    }
                    for f, w in ranked_global[:4]
                ],
                "model_benchmark": model_benchmark,
                "target_definition": TARGET_DEFINITION_ES,
                "cancelada_policy": CANCELADA_POLICY_ES,
                "mora_cop_at_risk": 0.0,
            }

            # Score live household snapshot with active open arrears consistency
            live_select_cols = [
                "_live_overdue_norm" if fname == "_prior_overdue_norm" else fname
                for fname in candidate_features
            ]
            X_live = np.nan_to_num(
                suff_df.select(live_select_cols).fill_null(0.0).to_numpy().astype(np.float64),
                nan=0.0,
            )
            live_probs = predict_calibrated_probability(model_artifact, X_live)

            oa_count = suff_df["open_arrears_count"].fill_null(0).to_numpy().astype(np.float64)
            oa_days = suff_df["open_arrears_max_days"].fill_null(0).to_numpy().astype(np.float64)
            has_active_arrears = (oa_count > 0) & (oa_days > SEVERE_OPEN_ARREARS_DAYS)
            arrears_floor = np.where(
                has_active_arrears,
                np.minimum(
                    0.92,
                    0.38
                    + 0.05 * np.minimum(oa_count, 4.0)
                    + 0.08 * (np.log1p(oa_days) / np.log1p(365.0)),
                ),
                0.0,
            )
            adjusted_probs = np.clip(np.maximum(live_probs, arrears_floor), 0.01, 0.99)
            open_arrears_boost = np.maximum(0.0, arrears_floor - live_probs)

            driver_jsons = _build_signed_attributions(
                feature_names=candidate_features,
                X_live=X_live,
                model_artifact=model_artifact,
                open_arrears_boost=open_arrears_boost,
                peak_hours=peak_hours,
            )

            prob_df = pl.DataFrame(
                {
                    "household_id": suff_df["household_id"],
                    "_oof_prob": np.round(adjusted_probs, 4),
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
        [
            {
                "feature": "payment_behavior",
                "label": "Comportamiento de pago estable dentro del rango esperado",
                "contribution": -0.05,
                "direction": "reduces_risk",
            }
        ],
        ensure_ascii=False,
    )
    insuff_drivers = json.dumps(
        [
            {
                "feature": "coverage_status",
                "label": "Cobertura horaria insuficiente (<72h o consumo cero)",
                "contribution": 0.0,
                "direction": "reduces_risk",
            }
        ],
        ensure_ascii=False,
    )

    scores = enriched.with_columns(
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
            (pl.col("_oof_prob") * 70.0 + pl.col("_tariff_vulnerability") * 0.30).clip(0.0, 100.0)
        )
        .otherwise(pl.col("_tariff_vulnerability"))
        .round(2)
        .alias("tariff_risk_score"),
    ).with_columns(
        pl.when(pl.col("tariff_risk_score") >= HIGH_RISK_THRESHOLD_SCORE)
        .then(pl.lit("alto"))
        .when(pl.col("tariff_risk_score") >= MEDIUM_RISK_THRESHOLD_SCORE)
        .then(pl.lit("medio"))
        .otherwise(pl.lit("bajo"))
        .alias("tariff_risk_level"),
        pl.when(pl.col("coverage_status") != "sufficient")
        .then(pl.lit(insuff_drivers))
        .when(pl.col("_ml_drivers_json").is_not_null())
        .then(pl.col("_ml_drivers_json"))
        .when(pl.col("days_overdue") > 0)
        .then(
            pl.lit(
                json.dumps(
                    [
                        {
                            "feature": "_prior_overdue_norm",
                            "label": "Registro de días en mora en facturación",
                            "contribution": 0.25,
                            "direction": "increases_risk",
                        }
                    ],
                    ensure_ascii=False,
                )
            )
        )
        .when(pl.col("subsidy_share") >= 0.20)
        .then(
            pl.lit(
                json.dumps(
                    [
                        {
                            "feature": "_subsidy_share",
                            "label": "Alta sensibilidad ante ajustes de subsidio o tarifa",
                            "contribution": 0.15,
                            "direction": "increases_risk",
                        }
                    ],
                    ensure_ascii=False,
                )
            )
        )
        .otherwise(pl.lit(fallback_drivers))
        .alias("risk_drivers_json"),
    )

    mora_cop_at_risk = round(
        float(
            scores.filter(
                (pl.col("coverage_status") == "sufficient")
                & (pl.col("tariff_risk_level") == "alto")
            )
            .select((pl.col("current_bill_cop") + pl.col("projected_bill_increase_cop")).sum())
            .item()
            or 0.0
        ),
        2,
    )
    model_metrics["mora_cop_at_risk"] = mora_cop_at_risk

    scores = scores.select(
        "household_id",
        pl.col("current_bill_cop").round(2),
        "days_overdue",
        "open_arrears_count",
        "open_arrears_max_days",
        pl.col("prior_mora_rate").fill_null(0.0).round(4),
        pl.col("subsidy_share").round(4),
        pl.col("_bill_trend").fill_null(0.0).round(4).alias("bill_trend"),
        pl.col("_notifications_norm").fill_null(0.0).round(4).alias("notifications_norm"),
        pl.col("reactive_surcharge_total_cop").round(2),
        "mora_interest_months",
        pl.col("active_unit_cop").round(3),
        pl.col("billed_kwh").round(3),
        pl.col("effective_tariff_cop_per_kwh").round(3),
        "tariff_risk_score",
        "tariff_risk_level",
        "projected_bill_increase_cop",
        "delinquency_probability",
        "risk_drivers_json",
    ).sort("household_id")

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
    ami_lf: pl.LazyFrame | pl.DataFrame | None = None,
    peak_hours: list[int] | tuple[int, ...] = (18, 19, 20, 21),
) -> pl.DataFrame:
    """Compute separate supervised delinquency probability and tariff exposure per household."""
    return evaluate_supervised_tariff_risk(
        billing_df=billing_df,
        features_df=features_df,
        tariff_shock_pct=tariff_shock_pct,
        tariff_cop_per_kwh=tariff_cop_per_kwh,
        notifications_df=notifications_df,
        open_arrears_df=open_arrears_df,
        ami_lf=ami_lf,
        peak_hours=peak_hours,
    ).scores
