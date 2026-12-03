# Política de Seguridad y Privacidad

## Tratamiento de datos y privacidad

EnergiQ procesa telemetría AMI horaria y registros de facturación residencial bajo un principio estricto de procesamiento local:

- **Aislamiento de datos reales:** El directorio `data/raw/` está excluido mediante `.gitignore` y `.dockerignore`. Nunca se deben subir datos reales de EPM al repositorio ni a imágenes de contenedor.
- **Sin llamadas externas sobre datos reservados:** El pipeline analítico (`src/energiq/`) y la API (`apps/api/`) no envían datos de EPM a servicios externos ni a modelos LLM en la nube.
- **Separación de modos (`dataset_mode`):** Los despliegues públicos de demostración (Vercel / Render) operan exclusivamente con `dataset_mode: "synthetic_demo"`, salvo autorización expresa de EPM.
- **Sin fallbacks silenciosos:** La API propaga el `dataset_mode` real de los artefactos y no sustituye datos faltantes por valores simulados de forma oculta.

## Reporte de vulnerabilidades o exposición de datos

Si detectas una vulnerabilidad de seguridad, una fuga accidental de datos reales o un problema en la configuración de despliegue:

1. **No** publiques un *issue* abierto con capturas, muestras de datos reales, credenciales ni detalles explotables.
2. Reporta el hallazgo de forma privada mediante **GitHub Security Advisories** (pestaña *Security* → *Report a vulnerability*) o contactando directamente a los mantenedores del repositorio (`@JhonatanM2005` / `@H3llz07`) y al equipo organizador (`innovate@fundacionepm.org.co`).
3. Incluye una descripción clara del impacto, los archivos o rutas afectadas y los pasos para reproducirlo usando únicamente datos sintéticos.
