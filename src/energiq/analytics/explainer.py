"""100% local deterministic Spanish explainer — zero external LLMs, zero numeric hallucinations."""

import json
from typing import Any

from energiq.analytics.simulation import DEFAULT_COLLECTIVE_COHORT, simulate_household_actions


def build_household_explanation(
    household: dict[str, Any],
    recommendations: list[dict[str, Any]],
    question_key: str | None = None,
    selected_offer_ids: list[str] | None = None,
    collective_cohort: int = DEFAULT_COLLECTIVE_COHORT,
    payment_model: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Generate a traceable Spanish explanation grounded strictly in computed household numbers."""
    hh_id = str(household["household_id"])
    ice_raw = household.get("ice_score")
    ice = round(float(ice_raw), 1) if ice_raw is not None else 0.0
    seg_label = str(household.get("segment_label") or household.get("segment") or "Sin segmento")
    monthly_kwh = round(float(household.get("monthly_kwh") or 0.0), 1)
    curva_punta = round(float(household.get("curva_punta") or 0.0), 1)
    estabilidad = round(float(household.get("estabilidad") or 0.0), 1)
    carga_base = round(float(household.get("carga_base") or 0.0), 1)
    calidad = household.get("calidad_electrica")

    risk_score = round(float(household.get("tariff_risk_score") or 0.0), 1)
    risk_level = str(household.get("tariff_risk_level") or "bajo")
    delinquency_pct = round(
        float(household.get("delinquency_probability") or (risk_score / 100.0)) * 100.0, 1
    )
    raw_drivers = household.get("risk_drivers_json")
    drivers_parsed = json.loads(raw_drivers) if isinstance(raw_drivers, str) and raw_drivers else []
    driver_labels: list[str] = []
    if isinstance(drivers_parsed, list):
        for item in drivers_parsed:
            if isinstance(item, dict):
                if item.get("direction") == "increases_risk" and item.get("label"):
                    driver_labels.append(str(item["label"]))
            elif item is not None:
                driver_labels.append(str(item))
        if not driver_labels:
            for item in drivers_parsed:
                if isinstance(item, dict) and item.get("label"):
                    driver_labels.append(str(item["label"]))
    main_driver = driver_labels[0] if driver_labels else "comportamiento horario del medidor"

    current_bill = round(float(household.get("current_bill_cop") or 0.0), 0)
    bill_inc = round(float(household.get("projected_bill_increase_cop") or 0.0), 0)

    selected = (
        selected_offer_ids
        if selected_offer_ids
        else [str(r["offer_id"]) for r in recommendations[:2]]
    )
    sim = simulate_household_actions(
        household,
        recommendations,
        selected,
        collective_cohort=collective_cohort,
        payment_model=payment_model,
    )

    qk = question_key or "why_ice"

    if qk == "why_ice":
        sub_map = {
            "curva en horas punta": curva_punta,
            "estabilidad de consumo": estabilidad,
            "carga base nocturna": carga_base,
        }
        if calidad is not None:
            sub_map["calidad eléctrica"] = round(float(calidad), 1)
        weakest_name, weakest_val = min(sub_map.items(), key=lambda kv: kv[1])
        strongest_name, strongest_val = max(sub_map.items(), key=lambda kv: kv[1])
        headline = f"Tu ICE es {ice}/100 en el grupo '{seg_label}'"
        explanation = (
            f"Comparamos el horario de consumo de {hh_id} con hogares similares sin castigar el "
            f"tamaño de la familia. Tu punto más fuerte es {strongest_name} ({strongest_val}/100) "
            f"y la mayor oportunidad de ahorro está en {weakest_name} ({weakest_val}/100), sobre "
            f"un consumo estimado de {monthly_kwh} kWh/mes."
        )
        key_numbers: dict[str, float | int | str] = {
            "ice_score": ice,
            "monthly_kwh": monthly_kwh,
            "strongest_subindex": strongest_val,
            "weakest_subindex": weakest_val,
        }
    elif qk == "why_offers":
        top_titles = (
            ", ".join(str(r["title"]) for r in recommendations[:2])
            or "acciones preventivas básicas"
        )
        headline = (
            f"Ahorro estimado de ${sim['saving_cop_month']:,.0f} COP/mes "
            f"con {len(recommendations)} acciones"
        )
        explanation = (
            f"Priorizamos hasta {len(recommendations)} acciones ({top_titles}) porque responden a "
            f"las señales detectadas en tu medidor. Activar las seleccionadas reduce tu factura "
            f"mensual en ${sim['saving_cop_month']:,.0f} COP ({sim['saving_kwh_month']} kWh/mes) y "
            f"eleva tu ICE proyectado a {sim['projected_ice_score']}/100."
        )
        key_numbers = {
            "ice_score": ice,
            "projected_ice_score": sim["projected_ice_score"],
            "saving_kwh_month": sim["saving_kwh_month"],
            "saving_cop_month": sim["saving_cop_month"],
            "offers_count": len(recommendations),
        }
    elif qk == "el_nino_impact":
        cohort_fmt = f"{collective_cohort:,}".replace(",", ".")
        headline = f"Alivio en hora punta de {sim['peak_reduction_kw']} kW por hogar"
        explanation = (
            f"Al aplicar las {len(sim['selected_offer_ids'])} acciones elegidas, {hh_id} libera "
            f"{sim['peak_reduction_kw']} kW en el pico de 18:00–21:00. Si {cohort_fmt} hogares "
            f"comparables adoptan este plan ante El Niño, EPM evita "
            f"{sim['collective_mw_if_adopted']} MW de demanda punta."
        )
        key_numbers = {
            "ice_score": ice,
            "peak_reduction_kw": sim["peak_reduction_kw"],
            "collective_mw_if_adopted": sim["collective_mw_if_adopted"],
        }
    else:  # tariff_shock
        headline = f"Riesgo de atraso estimado: {delinquency_pct}% (nivel {risk_level})"
        explanation = (
            f"Estimamos una probabilidad de atraso de {delinquency_pct}% (nivel {risk_level}, "
            f"puntaje {risk_score}/100), aparte del ICE, impulsada por {main_driver.lower()}. "
            f"Sobre una factura de ${current_bill:,.0f} COP, un alza tarifaria sumaría "
            f"${bill_inc:,.0f} COP/mes; las acciones activadas compensan "
            f"${sim['saving_cop_month']:,.0f} COP/mes."
        )
        key_numbers = {
            "ice_score": ice,
            "delinquency_pct": delinquency_pct,
            "tariff_risk_score": risk_score,
            "current_bill_cop": current_bill,
            "projected_bill_increase_cop": bill_inc,
        }

    return {
        "household_id": hh_id,
        "question_key": qk,
        "headline": headline,
        "explanation": explanation,
        "key_numbers": key_numbers,
    }
