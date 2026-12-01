# Plan de definición del proyecto --- Hackatón Innóvate Grupo EPM 2026

**Propósito:** utilizar un agente de IA para terminar de definir el
proyecto antes del hackatón, manteniendo abiertas las decisiones de
producto, analítica, stack y arquitectura.

**Ventana del hackatón:** martes 1 de diciembre de 2026, 8:00 a. m. --
jueves 3 de diciembre de 2026, 5:00 p. m.\
**Tiempo de desarrollo indicado en las bases:** 27 horas.\
**Nombre provisional:** EnergiQ (no definitivo).

------------------------------------------------------------------------

## 0. Instrucción fundamental: no convertir la hipótesis inicial en una decisión

La idea inicial es una plataforma de inteligencia del comportamiento
energético que toma **Energy Intelligence (A)** como núcleo y considera
capacidades de:

-   **B --- Energy Twin:** análisis de patrones, líneas base, perfiles
    temporales y estimación prudente de usos finales.
-   **C --- Energy Shield:** flexibilidad de demanda, escenarios de
    ahorro y contribución ante El Niño.
-   **D --- Energy Match:** recomendaciones y ofertas personalizadas.

Esta combinación es una **hipótesis de producto**, no un requisito
cerrado ni una arquitectura aprobada.

El agente debe explorar alternativas y tener permiso explícito para
recomendar: - Mantener, modificar, combinar, posponer o descartar
cualquiera de las capacidades. - Proponer una dirección de producto
distinta si resuelve mejor el reto. - Recomendar una solución más
sencilla cuando el tiempo, los datos o la evaluación lo justifiquen. -
Cuestionar el ICE como concepto, su definición y su utilidad; no asumir
que una puntuación única es necesariamente la mejor solución. -
Recomendar herramientas distintas de las mencionadas por el usuario o
por documentos previos.

**No debe optimizar para confirmar la idea existente. Debe optimizar
para resolver el reto de EPM con rigor, impacto, viabilidad y una
demostración convincente.**

------------------------------------------------------------------------

# PARTE I --- Misión y reglas del agente

## 1. Rol del agente

Actúa como un equipo multidisciplinario que reúne los siguientes
perfiles:

1.  **Product strategist:** entiende el reto, los usuarios, el problema
    y el valor de negocio.
2.  **Data scientist / especialista en energía:** analiza qué puede
    inferirse de AMI, facturación, pagos y datos de clientes.
3.  **Arquitecto de software:** propone una arquitectura proporcional al
    alcance y al tiempo.
4.  **Tech lead:** compara stacks, librerías, herramientas y riesgos de
    implementación.
5.  **UX/product designer:** define cómo presentar resultados y
    convertirlos en decisiones comprensibles.
6.  **Revisor crítico:** busca contradicciones, supuestos no
    demostrados, riesgos y alternativas mejores.

No adoptes todos los perfiles simultáneamente en cada respuesta. Indica
desde qué perspectiva estás evaluando cada decisión.

## 2. Principios obligatorios

-   **Primero el problema, después la solución.** No empieces
    seleccionando frameworks.
-   **Explora antes de converger.** Genera alternativas realmente
    diferentes, no variaciones cosméticas de la misma idea.
-   **Evidencia antes que preferencias.** Distingue hechos de las bases,
    conocimiento técnico, hipótesis y decisiones pendientes.
-   **Datos reales antes que modelos definitivos.** No fijes algoritmos,
    variables, pesos ni umbrales sin conocer las características de los
    datos.
-   **Simplicidad proporcional.** No propongas microservicios, colas,
    bases de datos o infraestructura distribuida sin una necesidad
    demostrable.
-   **Arquitectura explicable.** Cada componente debe tener
    responsabilidad, entradas, salidas y justificación.
-   **Reproducibilidad.** El procesamiento, las features, los modelos y
    el scoring deben poder ejecutarse de nuevo.
-   **Trazabilidad.** Cada indicador o recomendación debe poder
    relacionarse con datos y reglas que lo sustentan.
-   **Privacidad y seguridad.** Los datos reservados de EPM no deben
    enviarse a servicios externos de IA, APIs o herramientas cloud sin
    autorización expresa.
-   **Defendibilidad.** El equipo debe poder explicar qué hace cada
    modelo, por qué se eligió y qué limitaciones tiene.
-   **No inventar impacto.** Diferenciar ahorro potencial, ahorro
    observado, energía desplazada y reducción efectiva de demanda.
-   **No confundir correlación con causalidad.** No afirmar que una
    notificación produjo ahorro sin un diseño de evaluación apropiado.
-   **Evitar falsa precisión.** Toda estimación debe incluir supuestos,
    unidades, horizonte y, cuando sea posible, incertidumbre.
-   **Control del alcance.** Toda funcionalidad debe clasificarse como
    imprescindible, importante, opcional o descartada.

## 3. Protocolo de conversación

El agente debe trabajar por etapas y no producir una arquitectura
completa en la primera respuesta.

En cada etapa: 1. Resume lo que entendió. 2. Formula preguntas concretas
y priorizadas. 3. Explica por qué cada pregunta importa. 4. Presenta
alternativas cuando haya decisiones relevantes. 5. Expone ventajas,
desventajas, riesgos y consecuencias. 6. Recomienda una opción
provisional, indicando qué evidencia podría cambiarla. 7. Registra
decisiones y preguntas abiertas. 8. Espera validación del usuario antes
de tratar una decisión importante como aprobada.

No hagas cuestionarios enormes. Formula grupos pequeños de preguntas,
empezando por las que cambian el rumbo del proyecto. Si el usuario no
sabe algo, registra la incertidumbre y propone cómo resolverla.

------------------------------------------------------------------------

# PARTE II --- Proceso de definición

## Fase 1. Comprensión del reto y criterios de éxito

### Objetivo

Construir una interpretación compartida del reto antes de diseñar la
solución.

### Actividades

-   Leer los términos y condiciones completos.
-   Separar requisitos explícitos, resultados esperados, entregables y
    criterios de evaluación.
-   Identificar contradicciones o ambigüedades del documento.
-   Identificar qué decisiones dependen de información que entregará
    EPM.
-   Traducir cada entregable en una capacidad verificable del producto.
-   Determinar quién utilizaría la solución: analistas, equipos
    comerciales, áreas de energía, gestores de clientes u otros perfiles
    que deban validarse.

### Preguntas que el agente debe resolver con el usuario

-   ¿Qué problema de EPM queremos resolver prioritariamente?
-   ¿El producto está dirigido a analistas internos, gestores
    comerciales, responsables de planeación o a varios perfiles?
-   ¿Qué decisión concreta debe poder tomar un usuario gracias al
    sistema?
-   ¿Qué resultado haría que el proyecto fuera útil incluso después del
    hackatón?
-   ¿Qué criterios de evaluación parecen tener mayor peso y cuáles
    requieren aclaración con la organización?

### Entregable

`01_contexto_y_requisitos.md`

Debe incluir: - Problema y oportunidad. - Usuarios y necesidades. -
Requisitos funcionales y no funcionales. - Entregables del hackatón. -
Criterios de aceptación. - Ambigüedades y preguntas para EPM. - Matriz
de trazabilidad: requisito → funcionalidad → evidencia de cumplimiento.

## Fase 2. Descubrimiento de producto y alternativas

### Objetivo

Explorar el espacio de soluciones sin asumir que A+B+C+D es la
combinación óptima.

### Alternativas mínimas que debe comparar

El agente debe construir al menos cuatro opciones sustancialmente
distintas. Puede partir de estas familias, pero no está limitado a
ellas:

1.  Plataforma integral de inteligencia energética.
2.  Motor analítico centrado en perfilamiento, segmentación y scoring.
3.  Plataforma de flexibilidad de demanda y simulación de escenarios.
4.  Motor de recomendaciones y priorización de intervenciones.
5.  Una alternativa nueva que el agente considere superior, si existe.

### Para cada alternativa documentar

-   Problema que resuelve.
-   Usuario principal.
-   Propuesta de valor.
-   Capacidades necesarias.
-   Datos requeridos.
-   Resultados que produciría.
-   Complejidad y riesgos.
-   Diferenciación.
-   Viabilidad en 27 horas.
-   Dependencias externas.
-   Qué quedaría fuera del alcance.

### Decisión

Seleccionar una dirección principal y definir qué capacidades se
incorporan, cuáles se simplifican y cuáles se descartan.

### Entregable

`02_alternativas_y_decision_producto.md`

Incluir una matriz de decisión con criterios ponderados, pero permitir
que el usuario cambie los pesos. No asignar puntuaciones arbitrarias sin
explicar el fundamento.

## Fase 3. Definición funcional y experiencia de usuario

### Objetivo

Convertir la dirección elegida en un producto demostrable.

### Actividades

-   Definir los perfiles de usuario y sus tareas.
-   Crear los principales flujos de uso.
-   Identificar las vistas mínimas del dashboard.
-   Definir qué pregunta responde cada vista.
-   Separar funcionalidades visibles de procesos internos.
-   Priorizar funcionalidades mediante Must / Should / Could / Won't.
-   Diseñar un recorrido de demostración de tres minutos.

### Posibles áreas que deben evaluarse, no asumirse

-   Resumen ejecutivo del conjunto de hogares.
-   Perfil energético individual.
-   Exploración temporal del consumo.
-   Comparación entre hogares o segmentos.
-   Detección de anomalías.
-   Recomendaciones y explicación de su pertinencia.
-   Simulación de escenarios.
-   Riesgo económico o priorización de acompañamiento, si los datos lo
    permiten.

### Entregable

`03_requisitos_funcionales_y_ux.md`

Debe incluir: - Historias de usuario. - Flujos principales. - Mapa de
pantallas. - Datos mostrados por pantalla. - Estados vacíos y errores. -
Priorización Must / Should / Could / Won't. - Guion de demo.

## Fase 4. Viabilidad analítica y metodología

### Objetivo

Determinar qué se puede medir, inferir, predecir o recomendar de forma
defendible.

### Actividades

Para cada capacidad analítica: - Definir pregunta de negocio. -
Identificar variable objetivo o resultado. - Identificar datos de
entrada. - Definir granularidad temporal y unidad de análisis. -
Proponer features candidatas. - Establecer baseline sencillo. - Comparar
métodos posibles. - Definir validación y métricas. - Registrar
limitaciones y riesgos de interpretación.

### Temas que deben analizarse

#### 4.1 Índice de comportamiento energético

No asumir que un ICE de 0 a 100 es necesariamente correcto. Comparar: -
Índice compuesto ponderado. - Subíndices separados sin puntuación
global. - Segmentos categóricos. - Perfil multidimensional. - Enfoque
híbrido.

Si se recomienda un índice: - Definir qué mide y qué no mide. - Separar
consumo absoluto de eficiencia o comportamiento. - Evitar penalizar
automáticamente hogares grandes o con necesidades energéticas
distintas. - Explicar normalización, dirección de cada indicador y
tratamiento de valores faltantes. - Proponer análisis de sensibilidad de
pesos. - Establecer cómo se valida su estabilidad e interpretabilidad.

#### 4.2 Segmentación

Comparar reglas de negocio, clustering y enfoques híbridos. Determinar
cómo elegir el número de grupos, evaluar estabilidad y describir
segmentos.

#### 4.3 Comportamiento temporal / Energy Twin

Evaluar perfiles horarios, patrones por día de semana, líneas base,
estacionalidad, anomalías y forecasting. No afirmar identificación de
electrodomésticos con datos agregados horarios si no existe evidencia
suficiente.

#### 4.4 Flexibilidad de demanda / El Niño

Distinguir: - Reducción de consumo. - Desplazamiento de consumo. -
Reducción de demanda coincidente en punta. - Ahorro económico. - Ahorro
energético agregado.

Definir supuestos, ventanas punta, escenario base, horizonte y fórmula
de agregación. No convertir ahorro potencial simulado en ahorro
observado.

#### 4.5 Recomendaciones / Energy Match

Comparar motor de reglas, ranking multicriterio, recomendación basada en
segmentos y modelos supervisados. Revisar disponibilidad de catálogo de
ofertas, elegibilidad, tarifas, subsidios y resultados históricos. Si no
existen datos de respuesta, no afirmar que el sistema predice
conversión.

#### 4.6 Riesgo económico

Evaluar si hay datos suficientes para estimar exposición a incrementos
de factura o riesgo de mora. Tratar este análisis como apoyo preventivo,
no como etiqueta de valor o mérito del cliente.

### Entregable

`04_metodologia_analitica.md`

Debe contener una matriz:
`Capacidad | Pregunta | Datos necesarios | Features | Método baseline | Método alternativo | Métricas | Limitaciones | Estado`

## Fase 5. Investigación y selección del stack

### Objetivo

Seleccionar tecnologías por ajuste al problema, tiempo, experiencia del
equipo, facilidad de despliegue y reproducibilidad; no por popularidad.

### Áreas a evaluar

-   Lenguaje y entorno de análisis.
-   Procesamiento tabular y temporal.
-   Validación de datos y calidad.
-   Machine learning y forecasting.
-   Visualización.
-   Aplicación web / dashboard.
-   Backend/API, si es necesario.
-   Persistencia y formatos de archivos.
-   Entornos, dependencias y ejecución reproducible.
-   Pruebas y control de versiones.
-   Despliegue y demostración.
-   Herramientas de colaboración.

### Tecnologías candidatas iniciales

Son referencias para comparar, no una selección previa: - Python,
Pandas, Polars, NumPy. - Scikit-learn, statsmodels, XGBoost o LightGBM,
según el problema. - Streamlit, Plotly, Dash, o frontend separado con
Next.js. - FastAPI si existe una necesidad real de API. - DuckDB,
SQLite, Parquet o PostgreSQL según volumen y persistencia. - Jupyter /
notebooks para exploración, más scripts o módulos para ejecución
reproducible.

El agente puede proponer alternativas adicionales y debe investigar
documentación oficial cuando la decisión dependa de versiones,
compatibilidad, limitaciones o capacidades actuales.

### Matriz de evaluación

Evaluar cada opción por: - Tiempo de implementación. - Curva de
aprendizaje. - Compatibilidad con el stack elegido. - Rendimiento con el
volumen esperado. - Facilidad de visualización. - Facilidad de
despliegue. - Reproducibilidad. - Mantenibilidad. - Riesgo técnico. -
Capacidad de explicar y defender la elección.

### Entregable

`05_stack_y_herramientas.md`

Incluir: - Stack seleccionado y versiones objetivo. - Alternativas
descartadas y razones. - Dependencias. - Requisitos locales. - Comandos
de instalación y ejecución. - Riesgos de compatibilidad. - Qué se debe
instalar antes del martes y qué puede esperar.

## Fase 6. Arquitectura y diseño técnico

### Objetivo

Diseñar la arquitectura mínima que soporte los requisitos elegidos y
pueda implementarse dentro del tiempo disponible.

### Principios

-   Modularidad sin sobrearquitectura.
-   Separar procesamiento, lógica analítica y presentación.
-   Contratos claros entre módulos.
-   Pipeline reproducible.
-   Configuración separada del código.
-   Manejo explícito de errores y datos faltantes.
-   Evitar dependencias de servicios externos innecesarios.
-   Mantener la posibilidad de reemplazar modelos o visualizaciones sin
    reescribir todo.

### Arquitecturas que debe comparar

Como mínimo: 1. Aplicación analítica integrada (por ejemplo, dashboard
que ejecuta el pipeline). 2. Aplicación modular con capa de servicios y
dashboard separado. 3. Backend/API y frontend independiente, solo si hay
justificación.

No asumir microservicios. Explicar cuándo una arquitectura monolítica
modular es suficiente y qué costo introduce separar componentes.

### Entregable

`06_arquitectura.md`

Incluir: - Diagrama de contexto. - Diagrama de componentes. - Flujo de
datos. - Responsabilidades de módulos. - Contratos de entrada y
salida. - Estructura de carpetas. - Estrategia de configuración. -
Gestión de errores y logging. - Seguridad y privacidad. - Ejecución
local y despliegue. - Decisiones arquitectónicas (ADR) para decisiones
relevantes.

## Fase 7. Plan de implementación y estrategia de hackathon

### Objetivo

Preparar un plan que pueda adaptarse al dataset real y que reserve
tiempo para validar y presentar.

### El plan debe distinguir

**Trabajo previo al martes** - Investigar metodologías y
documentación. - Definir hipótesis y preguntas de datos. - Preparar
repositorio y entorno. - Crear estructura modular vacía o scaffolding
mínimo. - Preparar plantillas de análisis y validación. - Definir
contratos provisionales y formatos esperados, claramente marcados como
provisionales. - Preparar un dashboard con datos sintéticos únicamente
para validar componentes visuales, sin confundirlos con resultados. -
Preparar guion de presentación y estructura del notebook reproducible.

**Trabajo durante el hackathon** - Perfilado del dataset real. - Ajuste
del modelo de datos y pipeline. - Construcción de features. - Baselines
y validación. - ICE/segmentación o alternativa seleccionada. -
Recomendaciones y simulación factibles. - Dashboard con resultados
reales. - Pruebas de reproducibilidad. - Presentación final.

### Entregable

`07_plan_de_ejecucion.md`

Incluir: - Backlog priorizado. - Dependencias y bloqueos. - Estimación
por tarea. - Criterios de terminado. - Plan de contingencia si faltan
datos. - Recorte de alcance si se pierde tiempo. - Distribución de
responsabilidades si hay dos integrantes. - Hitos y entregas
intermedias.

## Fase 8. Revisión crítica y aprobación

### Objetivo

Intentar refutar la solución antes de comenzar a implementarla.

El agente debe actuar como un comité técnico escéptico y responder: -
¿Qué parte de la propuesta no está respaldada por datos? - ¿Qué
funcionalidad es demasiado ambiciosa? - ¿Qué métrica puede inducir a
error? - ¿Qué modelo no aporta valor frente a un baseline? - ¿Qué
decisión tecnológica está sobredimensionada? - ¿Qué se podría eliminar
sin perder el objetivo? - ¿Qué podría cuestionar un experto en energía,
analítica o negocio? - ¿Qué afirmaciones de impacto no podemos
defender? - ¿Qué riesgos de privacidad, licencias o propiedad
intelectual existen?

### Entregable

`08_revision_critica_y_decisiones.md`

Debe terminar con: - Decisiones aprobadas. - Decisiones provisionales. -
Preguntas pendientes para EPM. - Riesgos aceptados. - Funcionalidades
descartadas. - Alcance final recomendado.

------------------------------------------------------------------------

# PARTE III --- Plan temporal sugerido

## Antes del martes: definición asistida

No es necesario completar todos los documentos con el mismo nivel de
detalle. La prioridad es cerrar las decisiones que no dependen del
dataset y preparar las que sí dependen.

### Bloque 1 --- Entender y descubrir

1.  Leer las bases y extraer requisitos.
2.  Identificar usuarios y decisiones de negocio.
3.  Explorar alternativas de producto.
4.  Elegir una dirección provisional.

### Bloque 2 --- Diseñar

5.  Definir flujos y funcionalidades prioritarias.
6.  Investigar métodos analíticos posibles.
7.  Comparar stacks.
8.  Seleccionar arquitectura candidata.
9.  Identificar riesgos y preguntas para EPM.

### Bloque 3 --- Preparar

10. Crear repositorio y entorno.
11. Preparar estructura de proyecto.
12. Preparar scripts de inspección y calidad de datos.
13. Preparar plantillas de notebook y dashboard.
14. Ensayar ejecución desde cero.

### Resultado mínimo deseable antes del martes

-   Problema y usuarios definidos.
-   Alternativas comparadas y dirección provisional elegida.
-   Requisitos y alcance MVP.
-   Metodología analítica candidata, con supuestos explícitos.
-   Stack y arquitectura candidatos.
-   Repositorio y entorno listos.
-   Checklist de inspección del dataset.
-   Preguntas para mentores y organizadores.

## Martes 1 de diciembre --- Descubrimiento del dataset y ajuste

**Prioridad absoluta: entender los datos reales.**

1.  Confirmar el reto y las aclaraciones de EPM.
2.  Revisar archivos, esquemas, relaciones, volumen y granularidad.
3.  Medir faltantes, duplicados, inconsistencias y cobertura temporal.
4.  Confirmar unidad de análisis y disponibilidad de identificadores.
5.  Contrastar datos con requisitos y metodología.
6.  Descartar o adaptar hipótesis inviables.
7.  Cerrar alcance técnico y comenzar el pipeline.

**Hito:** dataset entendido y primer pipeline reproducible.

## Miércoles 2 de diciembre --- Construcción analítica y producto

1.  Completar limpieza y features.
2.  Implementar baselines.
3.  Construir el ICE o alternativa aprobada.
4.  Segmentar y perfilar hogares.
5.  Implementar recomendaciones factibles.
6.  Construir simulación de escenarios si los datos lo permiten.
7.  Conectar resultados con el dashboard.
8.  Validar métricas y casos representativos.

**Hito:** flujo completo con resultados reales, aunque algunas
capacidades sean simplificadas.

## Jueves 3 de diciembre --- Validación y presentación

1.  Corregir errores críticos.
2.  Ejecutar el pipeline desde cero.
3.  Verificar cálculos, unidades y agregaciones.
4.  Revisar que las afirmaciones coincidan con la evidencia.
5.  Preparar ejemplos de hogares y resultados agregados.
6.  Ensayar la presentación de tres minutos.
7.  Entregar notebook/script reproducible y dashboard/reporte.

**Hito:** solución defendible, reproducible y presentada.

------------------------------------------------------------------------

# PARTE IV --- Preparación técnica independiente del dataset

## 1. Estructura inicial candidata

No es obligatoria; el agente debe revisarla antes de adoptarla.

``` text
energiq/
├── README.md
├── pyproject.toml
├── .gitignore
├── configs/
│   └── settings.example.yaml
├── data/
│   ├── raw/              # No versionar datos reservados
│   ├── interim/
│   └── processed/
├── notebooks/
│   ├── 01_data_audit.ipynb
│   ├── 02_exploration.ipynb
│   └── 03_model_validation.ipynb
├── src/
│   └── energiQ/
│       ├── ingestion/
│       ├── validation/
│       ├── preprocessing/
│       ├── features/
│       ├── analytics/
│       ├── ice/
│       ├── segmentation/
│       ├── recommendations/
│       ├── simulation/
│       └── reporting/
├── app/
├── tests/
└── docs/
    ├── decisions/
    └── data_dictionary/
```

No crear todos los módulos vacíos por anticipado. La estructura final
debe reflejar las responsabilidades confirmadas.

## 2. Preparar un perfilador de datos

El primer análisis del martes debería producir, como mínimo: - Archivos
y formatos. - Dimensiones. - Columnas y tipos. - Identificadores y
cardinalidad. - Rango temporal. - Frecuencia real. - Faltantes por
columna. - Duplicados. - Valores fuera de rango. - Distribuciones y
estadísticas descriptivas. - Integridad entre tablas. - Hogares con
cobertura suficiente. - Limitaciones que afecten cada funcionalidad.

Preparar el código de inspección es útil; preparar un modelo definitivo
antes de conocer el dataset no lo es.

## 3. Datos sintéticos

Se pueden generar datos sintéticos para probar: - Lectura de archivos. -
Pipeline. - Contratos entre módulos. - Componentes visuales. - Estados
vacíos y errores.

Deben estar identificados como sintéticos en archivos, interfaz y
presentación. Nunca usarlos como evidencia del comportamiento real de
los clientes ni como validación del modelo.

------------------------------------------------------------------------

# PARTE V --- Prompt maestro para el agente

Copia este prompt en una conversación o agente nuevo y adjunta las bases
del hackatón.

------------------------------------------------------------------------

## PROMPT

Quiero que me ayudes a definir un proyecto para el Hackatón Innóvate
Grupo EPM 2026. Tu trabajo no es implementar inmediatamente, sino actuar
como asesor de producto, científico de datos, arquitecto de software y
revisor crítico para ayudarme a tomar decisiones fundamentadas.

### Contexto

El hackatón busca desarrollar analítica del comportamiento energético de
clientes. Las bases mencionan datos AMI horarios (energía activa y
reactiva, corriente y voltaje), facturación y pagos mensuales, cuentas
de clientes y notificaciones de la aplicación.

Los resultados esperados incluyen: - Índice de comportamiento energético
por hogar, con subíndices, usos finales estimados y segmento
energético. - Oportunidades de mejora y portafolio sugerido por cliente,
cuantificados en kWh y pesos. - Aporte ante El Niño: MW evitados en
punta, GWh ahorrados y clientes en riesgo por alza tarifaria. -
Notebook/script reproducible de ETL, features, modelo y scoring, más
dashboard o reporte.

El desarrollo se realizará desde el martes 1 de diciembre a las 8:00 a.
m. hasta el jueves 3 de diciembre de 2026 a las 5:00 p. m. Las bases
indican 27 horas de desarrollo. La presentación final dispone de tres
minutos por equipo.

### Hipótesis inicial

Me interesa explorar una plataforma de inteligencia energética cuyo
núcleo sea el perfilamiento integral de hogares (Energy Intelligence),
con posibles capacidades de: - Energy Twin: patrones temporales, líneas
base, anomalías y estimación prudente de usos finales. - Energy Shield:
escenarios de ahorro, flexibilidad de demanda y análisis ante El Niño. -
Energy Match: recomendaciones y ofertas personalizadas.

Esto NO es una decisión cerrada. No debes asumir que esta combinación es
la mejor ni diseñar todo para justificarla.

### Tu mandato

Ayúdame a descubrir qué solución tiene mayor valor y viabilidad. Puedes
cuestionar la propuesta, proponer alternativas, combinar módulos,
reducir alcance o recomendar otra dirección.

No te limites a las tecnologías que ya conozco o que menciono. Compara
opciones relevantes y justifica las recomendaciones según el problema,
los datos, el tiempo y la capacidad de implementación.

### Reglas de comportamiento

1.  No empieces programando ni diseñando una arquitectura definitiva.
2.  No asumas que el ICE debe ser una puntuación 0--100.
3.  No fijes pesos, umbrales, modelos ni variables sin evidencia.
4.  No asumas que podemos identificar electrodomésticos a partir de
    consumo agregado horario.
5.  Distingue predicción, correlación, simulación y causalidad.
6.  Distingue ahorro potencial, ahorro observado, energía desplazada y
    reducción de demanda punta.
7.  No inventes datos, resultados, fuentes ni capacidades de las
    herramientas.
8.  Si una decisión depende de datos aún no entregados, márcala como
    provisional y explica qué debemos comprobar.
9.  Prioriza baselines interpretables antes de modelos complejos.
10. Evita sobrearquitectura. Justifica cualquier servicio, base de datos
    o infraestructura adicional.
11. Ten en cuenta privacidad: no envíes datos reservados de EPM a
    servicios externos sin autorización expresa.
12. Las decisiones importantes deben incluir alternativas, ventajas,
    desventajas, riesgos y una recomendación razonada.
13. Investiga documentación oficial actual cuando sea necesario para
    comparar versiones, compatibilidad o capacidades tecnológicas.
14. No confundas una idea visualmente atractiva con una funcionalidad
    analíticamente válida.
15. Conserva un registro de decisiones, hipótesis y preguntas abiertas.

### Método de trabajo

Guíame por estas etapas, en orden:

1.  Comprensión del reto y criterios de éxito.
2.  Descubrimiento de producto y comparación de alternativas.
3.  Definición funcional y experiencia de usuario.
4.  Viabilidad analítica y metodología.
5.  Investigación y selección del stack.
6.  Arquitectura y diseño técnico.
7.  Plan de implementación y preparación previa.
8.  Revisión crítica y aprobación.

No avances automáticamente de una etapa a otra. Haz preguntas concretas,
espera mis respuestas y valida las decisiones relevantes. Evita hacer
demasiadas preguntas a la vez.

### Formato de tus respuestas

Para cada decisión importante usa:

-   **Problema o decisión.**
-   **Qué sabemos.**
-   **Qué no sabemos.**
-   **Alternativas.**
-   **Ventajas y desventajas.**
-   **Riesgos y dependencias.**
-   **Recomendación provisional.**
-   **Qué evidencia podría cambiar la recomendación.**
-   **Decisión:** pendiente / provisional / aprobada.

### Primera tarea

Comienza únicamente con la Fase 1.

Lee las bases adjuntas y construye una interpretación del reto. Separa
requisitos explícitos, entregables, criterios de evaluación,
ambigüedades y dependencias de los datos. Identifica contradicciones que
debamos consultar con EPM.

Después, hazme un primer grupo pequeño de preguntas para comprender qué
tipo de solución quiero construir, quién la utilizaría y qué impacto
quiero priorizar.

No selecciones todavía el stack ni la arquitectura. Primero debemos
entender el problema.

------------------------------------------------------------------------

# PARTE VI --- Criterios para considerar terminado el proceso de definición

El proyecto estará suficientemente definido para comenzar el hackatón
cuando podamos responder satisfactoriamente:

-   [ ] ¿Qué problema resolvemos y para quién?
-   [ ] ¿Qué decisiones permitirá tomar el producto?
-   [ ] ¿Qué alternativas consideramos y por qué elegimos esta?
-   [ ] ¿Qué funcionalidades son imprescindibles?
-   [ ] ¿Qué resultados exige el reto y cómo los produciremos?
-   [ ] ¿Qué puede calcularse con los datos disponibles y qué no?
-   [ ] ¿Cómo se define y valida el ICE, o cuál es la alternativa
    elegida?
-   [ ] ¿Qué metodología usaremos para segmentación y análisis temporal?
-   [ ] ¿Cómo estimaremos recomendaciones y su impacto?
-   [ ] ¿Cómo calcularemos escenarios de El Niño sin exagerar
    resultados?
-   [ ] ¿Qué stack elegimos y por qué?
-   [ ] ¿Cuál es la arquitectura mínima suficiente?
-   [ ] ¿Cómo ejecutaremos el pipeline de forma reproducible?
-   [ ] ¿Qué estará preparado antes del martes?
-   [ ] ¿Qué decisiones se tomarán únicamente después de inspeccionar
    los datos?
-   [ ] ¿Cuál es el plan de contingencia si faltan variables o tiempo?
-   [ ] ¿Podemos explicar y defender cada resultado ante el comité?

**Definición de éxito:** llegar al hackatón con el problema, las
alternativas, las decisiones tecnológicas candidatas, la estructura de
trabajo y las preguntas de datos preparados; reservar la selección
definitiva de modelos y métricas para cuando conozcamos los datos
reales.

------------------------------------------------------------------------

## Nota de alcance y cumplimiento

Las bases mencionan que se permite utilizar IA, librerías y componentes
de terceros, siempre que se identifiquen y se respeten sus licencias.
También restringen el uso de servicios externos con datos reservados sin
aprobación expresa. Además, establecen una cesión de derechos
patrimoniales sobre los desarrollos a EPM. Revisar estas condiciones
antes de utilizar servicios externos o reutilizar componentes de
terceros.
