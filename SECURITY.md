# Política de Seguridad y Privacidad

## Tratamiento de datos y privacidad

EnergiQ procesa telemetría AMI horaria y registros de facturación residencial bajo un principio estricto de procesamiento local:

- **Aislamiento de datos reales:** El directorio `data/raw/` está excluido mediante `.gitignore` y `.dockerignore`. Nunca se deben subir datos reales de EPM al repositorio ni a imágenes de contenedor.
- **Sin llamadas externas sobre datos reservados:** El pipeline analítico (`src/energiq/`) y la API (`apps/api/`) no envían datos de EPM a servicios externos ni a modelos LLM en la nube.
- **Separación de modos (`dataset_mode`):** En clones limpios o entornos sin secreto, EnergiQ opera en `dataset_mode: "synthetic_demo"` con bloqueo activo `403 Forbidden` ante artefactos `epm_real`. Para la evaluación del Hackatón EPM, el despliegue en vivo ([energiq-epm.vercel.app](https://energiq-epm.vercel.app/) + [energiq-api.onrender.com/docs](https://energiq-api.onrender.com/docs)) sirve exclusivamente indicadores procesados derivados y anonimizados (`H01–H22`, ~131 KB) cargados mediante un **Secret File** en Render (`/etc/secrets/epm_artifacts.tar.gz.b64`), manteniendo **0 bytes** de datos crudos en Git y en la nube.
- **Sin fallbacks silenciosos:** La API propaga el `dataset_mode` real de los artefactos y no sustituye datos faltantes por valores simulados de forma oculta.

## Reporte de vulnerabilidades o exposición de datos

Si detectas una vulnerabilidad de seguridad, una fuga accidental de datos reales o un problema en la configuración de despliegue:

1. **No** publiques un *issue* abierto con capturas, muestras de datos reales, credenciales ni detalles explotables.
2. Reporta el hallazgo de forma privada mediante **GitHub Security Advisories** (pestaña *Security* → *Report a vulnerability*) o contactando directamente a los mantenedores del repositorio (`@JhonatanM2005` / `@H3llz07`) y al equipo organizador (`innovate@fundacionepm.org.co`).
3. Incluye una descripción clara del impacto, los archivos o rutas afectadas y los pasos para reproducirlo usando únicamente datos sintéticos.
