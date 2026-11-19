# Sprint Demo · Grupo 14

Material de la presentación de la Parte 2 (máximo 10 minutos; guion medido en 8:20).

**El guion completo, con preguntas probables y checklist, está en [`GUION.md`](GUION.md).**

| Archivo | Uso |
| --- | --- |
| `sprint-demo.html` | Presentación animada. Autocontenida: funciona sin internet, con doble clic en Chrome o Edge. |
| `sprint-demo.pdf` | Respaldo estático (por si falla el navegador o el proyector). |

## Cómo presentar

| Tecla | Acción |
| --- | --- |
| `→` `Espacio` `PageDown` | Avanzar (cada clic revela el siguiente paso de la animación) |
| `←` `PageUp` | Retroceder |
| `P` | Vista del orador en otra ventana: notas, cronómetro, ventana de tiempo de cada slide y próximo paso |
| `N` | Notas debajo de la slide (para ensayar con una sola pantalla) |
| `T` | Reiniciar cronómetro (arranca solo con el primer avance) |
| `F` | Pantalla completa |
| `L` | Tema claro (si el proyector lava los colores oscuros) |
| `B` | Mostrar u ocultar las marcas de borrador (lo que todavía no está implementado, en ámbar) |

Las notas marcan `[CLIC]` donde el orador tiene que avanzar la animación. El cronómetro de la vista
del orador se pone ámbar al acercarse al fin de la ventana planificada y rojo al pasarse.

## Reparto

| Slides | Integrante | Ventana |
| --- | --- | --- |
| 1–3 · Portada, mejoras, valor | Constantino Bottero | 0:00 – 2:10 |
| 4–6 · Pipeline, registry, credenciales | Joaquín Acosta | 2:10 – 4:20 |
| 7–9 · Controles, hallazgos, política | Tomás Mina | 4:20 – 6:20 |
| 10–12 · Caídas y costo, error, cierre | Francisco Reinaudo | 6:20 – 8:20 |

## Pendientes antes de presentar

La presentación refleja el pipeline #17376 de `feat/tomi` (13 jobs, 15 min 5 s): validación,
controles (Semgrep, Hadolint, yamllint/Ruff), siete jobs de imagen con Trivy y despliegue a EC2 con
verificación HTTPS. La slide 13 queda en pantalla durante las consultas (fuera de los 10 minutos).

- El multistage de Clientes y Pagos (slide 2) está en `feature/tp2`, no en `feat/tomi`: hay que
  unirlo antes de la entrega para que la slide sea cierta en `main`.
- Si algo vuelve a quedar sin implementar, marcarlo con `draft-tag` y poner `DATA.borrador = true`.

Los valores que faltan aparecen como **X con borde punteado ámbar**. Se completan en el objeto
`DATA`, al inicio del `<script>` de `sprint-demo.html`:

- `DATA.tiempos.serie`: suma de la duración de todos los jobs del pipeline #17376 (pestaña Jobs).
- `DATA.duraciones`: validación y controles ya son reales; imágenes y despliegue son estimados.
- `DATA.negocio`: supuestos del costo de una hora sin servicio (hoy son ilustrativos).
- `DATA.hallazgos`: bloqueos de la primera ejecución real (las correcciones ya pasaron en #17376).

Además, las notas marcan con `CONFIRMAR` lo que depende de cómo quede implementado el pipeline
(herramientas finales, política de corte, autenticación de la instancia, tag por commit en el despliegue).

## Regenerar el PDF

```bash
"/c/Program Files/Google/Chrome/Application/chrome.exe" --headless=new --no-pdf-header-footer --virtual-time-budget=4000 --print-to-pdf="sprint-demo.pdf" "file:///<ruta-absoluta>/docs/presentacion/sprint-demo.html?print"
```

O abrir `sprint-demo.html?print` en el navegador e imprimir a PDF (horizontal, sin márgenes).
