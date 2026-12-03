export type GlossarySectionId =
  | "epm_overview"
  | "epm_el_nino"
  | "epm_clientes"
  | "auditoria_modelos"
  | "auditoria_correlaciones"
  | "auditoria_supuestos"
  | "auditoria_escalabilidad"
  | "hogar_resumen"
  | "hogar_curva"
  | "hogar_usos"
  | "hogar_alivio";

export type GlossaryConceptId =
  | "ice"
  | "ice_subindices"
  | "peer_group"
  | "size_invariance"
  | "tariff_risk"
  | "creg_101_120"
  | "prepago_exemption"
  | "ami_sufficiency"
  | "energy_segments"
  | "five_pillars"
  | "el_nino_scenario"
  | "sin_peak_window"
  | "mw_vs_gwh"
  | "ci_90_bootstrap"
  | "rebound_65_35"
  | "potential_saving"
  | "spearman_rho"
  | "p_value"
  | "q_value_bh_fdr"
  | "oof_validation"
  | "roc_pr_brier"
  | "silhouette_k"
  | "billing_reconciliation"
  | "local_attributions"
  | "personal_peak_24h"
  | "z_mad_anomaly"
  | "layer1_ami"
  | "layer2_nilm"
  | "nilm_coherence"
  | "reactive_and_solar"
  | "vpp_portfolio"
  | "overlap_damping"
  | "kw_kwh_mw"
  | "local_explainer"
  | "dataset_mode_privacy"
  | "hydro_thermal_equiv"
  | "payback_zero_cost"
  | "mv_pilot_ipmvp"
  | "phase2_local_agent";

export interface GlossaryConcept {
  id: GlossaryConceptId;
  term: string;
  shortLabel: string;
  metricBadge: string;
  summary: string;
  rule: string;
  sections: GlossarySectionId[];
}

export const GLOSSARY_SECTIONS: Record<
  GlossarySectionId,
  { title: string; routeLabel: string }
> = {
  epm_overview: {
    title: "Resumen Ejecutivo de Cartera",
    routeLabel: "Resumen EPM",
  },
  epm_el_nino: {
    title: "Simulador El Niño y Riesgo Tarifario",
    routeLabel: "Simulador El Niño",
  },
  epm_clientes: {
    title: "Cartera Prioritaria de Hogares",
    routeLabel: "Cartera Clientes",
  },
  auditoria_modelos: {
    title: "Auditoría · Modelos y Coherencia",
    routeLabel: "Auditoría · Modelos",
  },
  auditoria_correlaciones: {
    title: "Auditoría · Correlaciones y Hallazgos",
    routeLabel: "Auditoría · Correlaciones",
  },
  auditoria_supuestos: {
    title: "Auditoría · Supuestos y Referencias",
    routeLabel: "Auditoría · Supuestos",
  },
  auditoria_escalabilidad: {
    title: "Auditoría · Escalabilidad y Fase 2",
    routeLabel: "Auditoría · Escalabilidad",
  },
  hogar_resumen: {
    title: "Ficha del Hogar · ICE, Pago y CREG",
    routeLabel: "Hogar · Resumen",
  },
  hogar_curva: {
    title: "Ficha del Hogar · Curva Horaria 24h",
    routeLabel: "Hogar · Curva 24h",
  },
  hogar_usos: {
    title: "Ficha del Hogar · Usos Finales (2 Capas)",
    routeLabel: "Hogar · Usos Finales",
  },
  hogar_alivio: {
    title: "Ficha del Hogar · Plan de Alivio y Ofertas",
    routeLabel: "Hogar · Plan de Alivio",
  },
};

export const GLOSSARY_CONCEPTS: GlossaryConcept[] = [
  {
    id: "ice",
    term: "Índice de Comportamiento Energético (ICE 0–100)",
    shortLabel: "ICE",
    metricBadge: "0–100 · Relativo a pares",
    summary:
      "Mide qué tan eficiente y estable es la forma en que un hogar usa la electricidad frente a hogares comparables.",
    rule:
      "Normalizado entre pares (P5–P95). Nunca penaliza el tamaño del hogar ni mezcla mora o atrasos de pago; devuelve N/D si la cobertura AMI es insuficiente.",
    sections: ["epm_overview", "epm_clientes", "hogar_resumen"],
  },
  {
    id: "ice_subindices",
    term: "Subíndices del ICE (4 pilares eléctricos)",
    shortLabel: "Subíndices ICE",
    metricBadge: "35% · 25% · 25% · 15%",
    summary:
      "Descomponen el ICE en Curva y punta (35%), Estabilidad diaria MAD (25%), Carga base nocturna (25%) y Calidad eléctrica (15%).",
    rule:
      "Si el medidor no reporta calidad eléctrica (voltaje/factor de potencia), los pesos se renormalizan automáticamente sobre los 3 subíndices activos.",
    sections: ["epm_overview", "auditoria_modelos", "hogar_resumen"],
  },
  {
    id: "peer_group",
    term: "Grupo par y suavizado P5–P95",
    shortLabel: "Grupo par",
    metricBadge: "Estratificación P5–P95",
    summary:
      "Compara cada hogar únicamente contra viviendas de su mismo estrato o grupo socioeconómico para que la calificación sea justa.",
    rule:
      "Se acota entre los percentiles 5 y 95 de su estrato; si el grupo tiene menos de 20 hogares suficientes, aplica respaldo global.",
    sections: ["epm_overview", "epm_clientes", "hogar_resumen"],
  },
  {
    id: "size_invariance",
    term: "Invarianza al tamaño del hogar",
    shortLabel: "Invarianza al tamaño",
    metricBadge: "Cero sesgo por m² / ocupantes",
    summary:
      "Garantiza que una familia numerosa no reciba peor ICE por consumir más kWh totales si su perfil horario es ordenado.",
    rule:
      "Se verifica estadísticamente que la correlación Spearman entre el consumo total (o tamaño) y el ICE sea baja y no punitiva.",
    sections: ["auditoria_correlaciones", "auditoria_supuestos"],
  },
  {
    id: "tariff_risk",
    term: "Riesgo Tarifario (eje separado del ICE)",
    shortLabel: "Riesgo Tarifario",
    metricBadge: "0–100 · Bajo / Medio / Alto",
    summary:
      "Estima la vulnerabilidad económica del hogar ante incrementos de tarifa o estrés de pago, completamente aparte de su eficiencia eléctrica.",
    rule:
      "Nunca altera el ICE. Combina probabilidad prospectiva de mora, peso de factura, exposición a ventana punta y banda CREG 101 120.",
    sections: ["epm_overview", "epm_el_nino", "epm_clientes", "hogar_resumen"],
  },
  {
    id: "creg_101_120",
    term: "Resolución CREG 101 120 (meta de consumo)",
    shortLabel: "CREG 101 120",
    metricBadge: "<90% · 90–110% · >110%",
    summary:
      "Regla regulatoria que premia el ahorro respecto a la meta individual y aplica recargo cuando el consumo supera el 110% de la línea base.",
    rule:
      "Bandas: <90% recibe incentivo, 90–110% se mantiene en meta sin recargo, >110% activa cobro adicional por exceso y <20% (o <15 días activos en 30d) marca baja ocupación sin incentivo artificial.",
    sections: ["epm_overview", "epm_el_nino", "hogar_resumen"],
  },
  {
    id: "prepago_exemption",
    term: "Exención de recargo en Energía Prepago",
    shortLabel: "Exención Prepago",
    metricBadge: "Modalidad PREPAGO",
    summary:
      "Los hogares en modalidad prepago quedan exentos de los recargos por exceso de meta contemplados en la regulación CREG 101 120.",
    rule:
      "En el simulador y la ficha individual, la migración a Energía Prepago actúa como escudo tarifario para hogares vulnerables.",
    sections: ["epm_el_nino", "auditoria_supuestos", "hogar_resumen"],
  },
  {
    id: "ami_sufficiency",
    term: "Cobertura AMI suficiente vs. insuficiente",
    shortLabel: "Suficiencia AMI",
    metricBadge: "≥ 72h y > 0,0 kWh",
    summary:
      "Indica si el medidor inteligente entregó suficientes lecturas horarias válidas para calcular métricas confiables.",
    rule:
      "Si un hogar tiene menos de 72 horas medidas o 0,0 kWh registrados, se marca Insuficiente y su ICE permanece en N/D para evitar falsos diagnósticos.",
    sections: ["epm_clientes", "auditoria_modelos"],
  },
  {
    id: "energy_segments",
    term: "Segmentos energéticos (K-Means 6D)",
    shortLabel: "Segmentos energéticos",
    metricBadge: "Arquetipos horarios",
    summary:
      "Agrupa los hogares según cuándo y con qué regularidad consumen energía durante las 24 horas del día.",
    rule:
      "Usa 6 rasgos de la curva horaria AMI normalizada (carga base, punta, estabilidad y forma). Si un clúster tiene menos de 20 hogares, se fusiona al perfil más cercano.",
    sections: ["epm_overview", "epm_clientes"],
  },
  {
    id: "five_pillars",
    term: "Matriz de Impacto por Pilar (5 Pilares)",
    shortLabel: "5 Pilares EPM",
    metricBadge: "Hallazgo → Decisión → COP",
    summary:
      "Traduce los hallazgos analíticos de la cartera en decisiones operativas concretas con ahorro estimado en kWh y COP.",
    rule:
      "Conecta diagnóstico técnico, priorización comercial, alivio financiero, flexibilidad en punta y retorno económico verificable.",
    sections: ["epm_overview"],
  },
  {
    id: "el_nino_scenario",
    term: "Escenario El Niño (estrés hídrico y tarifario)",
    shortLabel: "Escenario El Niño",
    metricBadge: "Cohorte 250.000 hogares",
    summary:
      "Proyecta cómo responden la demanda en hora punta y las facturas ante sequía y alzas tarifarias, escalando la muestra a toda la cohorte.",
    rule:
      "Ajusta adopción de medidas, desplazamiento de carga y choque tarifario manteniendo explícitos los supuestos de escala y física energética.",
    sections: ["epm_el_nino", "auditoria_supuestos"],
  },
  {
    id: "sin_peak_window",
    term: "Ventana punta SIN (18:00–22:00)",
    shortLabel: "Punta SIN",
    metricBadge: "18:00 a 22:00",
    summary:
      "Franja nocturna en la que coincide la mayor demanda residencial del Sistema Interconectado Nacional y cuesta más atender cada kW.",
    rule:
      "Mover consumos flexibles fuera de 18:00–22:00 reduce pérdidas en red, estrés de generación térmica y exposición a recargos.",
    sections: ["epm_el_nino", "hogar_curva"],
  },
  {
    id: "mw_vs_gwh",
    term: "MW evitados en punta vs. GWh ahorrados",
    shortLabel: "MW vs. GWh",
    metricBadge: "Potencia vs. Energía",
    summary:
      "MW mide cuánta potencia instantánea se alivia en el pico de la red; GWh mide la energía total ahorrada durante los 6 meses.",
    rule:
      "Bajar MW en punta evita sobrecargas y despacho caro; acumular GWh refleja el recorte neto de consumo sostenido en el semestre.",
    sections: ["epm_el_nino"],
  },
  {
    id: "ci_90_bootstrap",
    term: "Intervalo de confianza IC 90% (Bootstrap)",
    shortLabel: "IC 90%",
    metricBadge: "P5–P95 por remuestreo",
    summary:
      "Muestra el rango probable (banda inferior y superior) del impacto proyectado, en lugar de depender de un único número puntual.",
    rule:
      "Calculado por remuestreo bootstrap sobre los hogares de la muestra; cuanto más estrecha la banda, más consistente es la respuesta del portafolio.",
    sections: ["epm_el_nino"],
  },
  {
    id: "rebound_65_35",
    term: "Física de desplazamiento 65% valle / 35% neto",
    shortLabel: "Desplazamiento 65/35",
    metricBadge: "65% traslado · 35% ahorro",
    summary:
      "Cuando un hogar mueve una tarea fuera de la hora punta, el 65% de esa energía pasa a horas valle y el 35% se convierte en ahorro neto.",
    rule:
      "Evita sobreestimar ahorros irreales: conserva la energía útil del hogar en horas más baratas sin apagar servicios esenciales.",
    sections: ["epm_el_nino", "auditoria_supuestos"],
  },
  {
    id: "potential_saving",
    term: "Ahorro potencial mensual (kWh y COP)",
    shortLabel: "Ahorro potencial",
    metricBadge: "kWh/mes · COP/mes",
    summary:
      "Estimación de cuánta energía y dinero podría ahorrar el hogar al mes adoptando las acciones sugeridas para su perfil.",
    rule:
      "Calculado con la tarifa de referencia vigente y amortiguado cuando se combinan múltiples medidas que actúan sobre el mismo bloque horario.",
    sections: ["epm_clientes", "hogar_alivio"],
  },
  {
    id: "spearman_rho",
    term: "Correlación de Spearman (ρ)",
    shortLabel: "Spearman ρ",
    metricBadge: "-1,00 a +1,00",
    summary:
      "Mide si dos variables suben o bajan juntas en orden de rango, sin exigir que la relación sea una línea recta perfecta.",
    rule:
      "En sensibilidad del ICE, ρ ≥ 0,90 frente a pesos iguales confirma que el ranking de hogares es estable y no depende de un ajuste arbitrario.",
    sections: ["auditoria_modelos", "auditoria_correlaciones"],
  },
  {
    id: "p_value",
    term: "Valor p (significancia estadística)",
    shortLabel: "Valor p",
    metricBadge: "Umbral < 0,05",
    summary:
      "Indica qué tan probable sería observar una correlación por puro azar si en realidad no existiera relación.",
    rule:
      "Valores pequeños (p < 0,05) respaldan que el patrón observado es real en la muestra y no ruido aleatorio.",
    sections: ["auditoria_correlaciones"],
  },
  {
    id: "q_value_bh_fdr",
    term: "Valor q (corrección BH-FDR)",
    shortLabel: "q-value (BH-FDR)",
    metricBadge: "Control falsos positivos",
    summary:
      "Ajusta el valor p cuando se prueban muchas correlaciones a la vez para evitar hallazgos falsos por multiplicidad.",
    rule:
      "Usa el procedimiento Benjamini-Hochberg (FDR). Si q < 0,05, el hallazgo sobrevive al control estricto de falsos descubrimientos.",
    sections: ["auditoria_correlaciones"],
  },
  {
    id: "oof_validation",
    term: "Validación cruzada OOF / GroupKFold sin fuga",
    shortLabel: "Validación OOF",
    metricBadge: "prospective_lag (t-1→t)",
    summary:
      "Evalúa el modelo predictivo usando datos que no vio durante el entrenamiento y respetando el orden temporal.",
    rule:
      "GroupKFold evita que un mismo hogar aparezca en entrenamiento y prueba, y la escala de factura (bill_scale) se estima por fold sin fuga de datos.",
    sections: ["auditoria_modelos", "auditoria_supuestos"],
  },
  {
    id: "roc_pr_brier",
    term: "Métricas ROC-AUC, PR-AUC y Brier Score",
    shortLabel: "ROC / PR / Brier",
    metricBadge: "Discriminación y calibración",
    summary:
      "Miden qué tan bien distingue el modelo entre hogares con y sin atraso de pago, y qué tan precisas son sus probabilidades.",
    rule:
      "ROC-AUC y PR-AUC más cercanos a 1,0 indican mejor separación; Brier Score más cercano a 0,0 indica probabilidades mejor calibradas.",
    sections: ["auditoria_modelos"],
  },
  {
    id: "silhouette_k",
    term: "Coeficiente Silhouette y barrido k",
    shortLabel: "Silhouette",
    metricBadge: "-1 a +1 · Óptimo k",
    summary:
      "Mide qué tan bien agrupados quedan los hogares dentro de su segmento en comparación con los segmentos vecinos.",
    rule:
      "El barrido de k (3, 4, 5) justifica la cantidad de segmentos elegida buscando cohesión alta sin fragmentar la operación.",
    sections: ["auditoria_modelos"],
  },
  {
    id: "billing_reconciliation",
    term: "Conciliación Facturas ↔ AMI y regla «Cancelada»",
    shortLabel: "Conciliación AMI",
    metricBadge: "P25–P75 · Regla híbrida",
    summary:
      "Cruza los kWh facturados en el sistema comercial contra la suma medida por el medidor AMI e interpreta estados de recaudo.",
    rule:
      "Una factura «Cancelada» cuenta como pagada si no tiene mora (>5 días) ni facturas hermanas vencidas, evitando falsos positivos de morosidad.",
    sections: ["auditoria_modelos", "auditoria_supuestos"],
  },
  {
    id: "local_attributions",
    term: "Atribuciones locales (+ / −) del riesgo de pago",
    shortLabel: "Atribuciones locales",
    metricBadge: "Explicabilidad por hogar",
    summary:
      "Muestran qué factores concretos suben (+) o bajan (−) la probabilidad de atraso en ese hogar específico.",
    rule:
      "Permiten al asesor de EPM explicar al usuario por qué recibe una recomendación preventiva sin depender de cajas negras.",
    sections: ["hogar_resumen"],
  },
  {
    id: "personal_peak_24h",
    term: "Hora pico personal 24h vs. Régimen horario",
    shortLabel: "Pico personal 24h",
    metricBadge: "Perfil propio del hogar",
    summary:
      "Identifica la hora exacta en que este hogar alcanza su máximo consumo promedio, coincida o no con la punta del sistema (18–22h).",
    rule:
      "Distingue si el hogar tiene su pico dentro de la punta SIN o en otro bloque (diurno, madrugada o noche tardía) para personalizar la oferta.",
    sections: ["hogar_curva"],
  },
  {
    id: "z_mad_anomaly",
    term: "Anomalías recurrentes y puntaje |Z-MAD|",
    shortLabel: "|Z-MAD|",
    metricBadge: "Umbral robusto ≥ 5%",
    summary:
      "Detecta picos anormales crónicos (máx. 4 franjas por hogar) comparando cada hora contra el comportamiento mediano típico del mismo hogar.",
    rule:
      "Usa la desviación absoluta mediana (MAD), que resiste valores extremos mejor que la desviación estándar; marca eventos severos con |Z-MAD| alto.",
    sections: ["hogar_curva"],
  },
  {
    id: "layer1_ami",
    term: "Capa 1 — Bloques horarios medidos AMI (100%)",
    shortLabel: "Capa 1 AMI",
    metricBadge: "Medición exacta 100%",
    summary:
      "Divide el consumo real medido por el medidor en bloques verificables: carga base continua (24h), actividad diurna, actividad nocturna y reactiva/picos.",
    rule:
      "Los porcentajes de Capa 1 suman exactamente 100% del consumo medido y alimentan directamente los modelos analíticos y simulaciones.",
    sections: ["hogar_usos"],
  },
  {
    id: "layer2_nilm",
    term: "Capa 2 — Estimación orientativa sin submedición (NILM)",
    shortLabel: "Capa 2 NILM",
    metricBadge: "Rangos orientativos",
    summary:
      "Estimación orientativa sin submedición por electrodoméstico que traduce señales de la curva horaria en rangos probables de uso.",
    rule:
      "Se presenta siempre como rango (%) con etiqueta «Estimación orientativa sin submedición» y nunca reemplaza la medición real de Capa 1.",
    sections: ["auditoria_supuestos", "hogar_usos"],
  },
  {
    id: "nilm_coherence",
    term: "Coherencia NILM L1",
    shortLabel: "Coherencia NILM",
    metricBadge: "0%–100% ajuste",
    summary:
      "Verifica qué tan bien coinciden los rangos orientativos de Capa 2 con los bloques reales medidos por el medidor AMI.",
    rule:
      "Calculada mediante distancia L1 sobre la distribución horaria; valores altos confirman consistencia física entre el perfil medido y las señales NILM.",
    sections: ["auditoria_modelos", "hogar_usos"],
  },
  {
    id: "reactive_and_solar",
    term: "Energía reactiva y exportación solar AMI",
    shortLabel: "Reactiva y Solar",
    metricBadge: "kVArh · Excedentes kWh",
    summary:
      "La reactiva refleja cargas inductivas que sobrecargan la red; la exportación solar mide excedentes de autogeneración inyectados.",
    rule:
      "Cuando hay exceso reactivo se sugiere control de reactiva; cuando existe exportación solar AMI se habilitan recomendaciones de autoconsumo.",
    sections: ["hogar_usos"],
  },
  {
    id: "vpp_portfolio",
    term: "Portafolio EPM y Solar Comunitaria VPP",
    shortLabel: "Portafolio VPP",
    metricBadge: "6 medidas + 2 financiamiento",
    summary:
      "Catálogo de soluciones EPM (eficiencia, traslado de carga, Energía Prepago, Solar Comunitaria VPP y financiamiento en factura).",
    rule:
      "Las medidas se ordenan por impacto y ajuste al hogar; VPP agrega capacidad solar distribuida sin requerir paneles en el techo propio.",
    sections: ["hogar_alivio"],
  },
  {
    id: "overlap_damping",
    term: "Amortiguación por solapamiento",
    shortLabel: "Solapamiento",
    metricBadge: "Sin doble conteo",
    summary:
      "Evita sumar ahorros imposibles cuando el usuario activa dos o más medidas que compiten por reducir el mismo consumo.",
    rule:
      "El simulador aplica un factor de amortiguación decreciente al combinar múltiples palancas del portafolio en el mismo hogar.",
    sections: ["hogar_alivio"],
  },
  {
    id: "kw_kwh_mw",
    term: "Unidades: kW, kWh y MW",
    shortLabel: "kW / kWh / MW",
    metricBadge: "Potencia vs. Energía",
    summary:
      "kW es la potencia instantánea demandada (1 MW = 1.000 kW); kWh es la energía acumulada consumida durante el tiempo.",
    rule:
      "En el plan de alivio, «Alivio en punta (kW)» mide potencia reducida en hora pico, mientras el ahorro en factura se expresa en kWh/mes.",
    sections: ["hogar_alivio"],
  },
  {
    id: "local_explainer",
    term: "Motor determinista local (cero nube)",
    shortLabel: "Explicador local",
    metricBadge: "100% determinista",
    summary:
      "Redacta el diagnóstico del hogar en lenguaje claro usando reglas deterministas sobre sus métricas, sin enviar datos a la nube.",
    rule:
      "Cumple la política de privacidad de datos EPM: cero llamadas externas y cero modelos generativos remotos sobre información real de clientes.",
    sections: ["auditoria_supuestos", "auditoria_escalabilidad", "hogar_alivio"],
  },
  {
    id: "dataset_mode_privacy",
    term: "Modo de dataset y privacidad local",
    shortLabel: "Privacidad / dataset_mode",
    metricBadge: "synthetic_demo vs epm_real",
    summary:
      "Distingue si la plataforma opera con datos sintéticos de demostración o con el dataset real de EPM en entorno local aislado.",
    rule:
      "Los despliegues en nube sirven únicamente synthetic_demo; epm_real se procesa exclusivamente en local sin transmisión externa.",
    sections: ["auditoria_supuestos", "auditoria_escalabilidad"],
  },
  {
    id: "hydro_thermal_equiv",
    term: "Equivalencia hídrica (Nare–Guatapé) y CO₂ evitado",
    shortLabel: "Hidrología y CO₂",
    metricBadge: "3,83 GWh/Mm³ · UPME 2026",
    summary:
      "Traduce los GWh ahorrados ante El Niño a metros cúbicos de agua útil preservada en la cadena Nare–Guatapé y toneladas de CO₂eq térmicas evitadas.",
    rule:
      "Usa capacidad útil Nare–Guatapé (4.096 GWh / 1.070,21 Mm³ = 3,83 GWh/Mm³, XM/EPM/CAC) y factores UPME Res. 000085/2026 (0,607 margen eficiencia; 0,21742 promedio SIN).",
    sections: ["epm_el_nino"],
  },
  {
    id: "payback_zero_cost",
    term: "Inversión $0 (Quick Wins) y Payback",
    shortLabel: "Payback e Inversión $0",
    metricBadge: "Meses de retorno",
    summary:
      "Separa acciones sin inversión inicial ($0: Prepago, Solar Comunitaria VPP, Escudo Tarifario) de soluciones con inversión financiable y calcula sus meses de retorno.",
    rule:
      "Payback = ceil(costo_referencia / ahorro_COP_mes); priorizar acciones $0 protege primero a los hogares con mayor riesgo tarifario o CREG >110%.",
    sections: ["epm_clientes", "hogar_alivio"],
  },
  {
    id: "mv_pilot_ipmvp",
    term: "Piloto causal M&V (IPMVP Opción C / DiD)",
    shortLabel: "Piloto M&V IPMVP",
    metricBadge: "110–432 hogares",
    summary:
      "Protocolo experimental en campo (tratamiento vs. control con Diferencias en Diferencias y ajuste climático CDD/HDD) para medir ahorro observado real.",
    rule:
      "Dimensionado con el coeficiente de variación real de punta (CV = 0,17), potencia 80%, α = 0,05 y +15% atrición en horizonte de 3 a 6 meses.",
    sections: ["auditoria_escalabilidad"],
  },
  {
    id: "phase2_local_agent",
    term: "Fase 2: Copiloto IA On-Premise sobre OpenAPI",
    shortLabel: "Agente IA On-Premise",
    metricBadge: "0 bytes a la nube",
    summary:
      "Evolución arquitectónica hacia un modelo de lenguaje compacto ejecutado en infraestructura EPM que invoca exclusivamente herramientas deterministas vía OpenAPI.",
    rule:
      "Garantiza cero alucinaciones numéricas (las cifras siempre salen de src/energiq/) y cumplimiento estricto de la Sec. 13 sobre datos reales.",
    sections: ["auditoria_escalabilidad"],
  },
];

export function getConceptById(id: GlossaryConceptId): GlossaryConcept | undefined {
  return GLOSSARY_CONCEPTS.find((concept) => concept.id === id);
}

export function getConceptsForSection(sectionId: GlossarySectionId): GlossaryConcept[] {
  return GLOSSARY_CONCEPTS.filter((concept) => concept.sections.includes(sectionId));
}
