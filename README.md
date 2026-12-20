# Fábrica de Contenido Minimalista ($0 / 100% automatizada)

Sistema ligero en Python + GitHub Actions que **investiga**, **modela**, **diseña tarjetas minimalistas (1080×1350 JPEG)** y **publica automáticamente 4 veces al día** sin pagar servidores, Canva ni herramientas de terceros.

## Qué incluye

- **Investigación gratis (`src/research.py`)**: lee fuentes RSS/Atom (Google News, Hacker News, TechCrunch o las que pongas en `config.json`) y guarda `history.json` para no repetir temas.
- **Modelado con IA (`src/model.py`)**: usa **Gemini API Free Tier** para convertir la noticia en un carrusel minimalista y adaptar el copy para cada red.
- **Diseño automático (`src/render.py`)**: genera imágenes editoriales limpias con Pillow en menos de 1 segundo (sin navegadores pesados).
- **Publicación oficial (`src/publishers/`)**:
  - `instagram.py` — Instagram Graph API (carrusel o imagen única).
  - `threads.py` — Threads API (imagen + texto).
  - `x.py` — X API v2 (texto).
  - `tiktok.py` — TikTok Content Posting API (modo borrador/privado hasta auditoría).
- **Hosting HTTPS gratis**: el workflow sube los `.jpg` a `media/` antes de publicar, así `raw.githubusercontent.com` los sirve gratis a Meta y TikTok (y borra automáticamente los viejos).

---

## Puesta en marcha (10 minutos, una sola vez)

### 1. Sube este proyecto a GitHub
Crea un repositorio **público** en GitHub (necesario para que Meta/TikTok puedan descargar las imágenes de `media/` gratis) y sube estos archivos.

### 2. Personaliza `config.json`
Cambia solo lo básico:
- `brand.name` y `brand.handle`
- `brand.niche` y `brand.tone`
- `research.feeds` (tus fuentes RSS)
- `visual.colors` (si quieres cambiar la paleta)
- `platforms.<red>.enabled` (`true` o `false`)

### 3. Añade tus claves gratis en GitHub
Ve a tu repo → **Settings → Secrets and variables → Actions → New repository secret**:

| Secret | Dónde conseguirlo (gratis) |
| :--- | :--- |
| `GEMINI_API_KEY` | https://aistudio.google.com/app/apikey |
| `IG_USER_ID` / `IG_ACCESS_TOKEN` | Meta for Developers (App + cuenta IG Profesional vinculada a Página de Facebook) |
| `THREADS_USER_ID` / `THREADS_ACCESS_TOKEN` | Meta for Developers (producto Threads API) |
| `X_API_KEY` / `X_API_SECRET` / `X_ACCESS_TOKEN` / `X_ACCESS_TOKEN_SECRET` | X Developer Portal (opcional) |
| `TIKTOK_ACCESS_TOKEN` | TikTok for Developers (opcional; publica en privado hasta pasar revisión) |

> `PUBLIC_MEDIA_BASE_URL` se configura automáticamente en GitHub Actions. No hace falta crearlo.

### 4. Prueba con 1 clic
Ve a la pestaña **Actions** en tu repo → **Fábrica de Contenido Minimalista** → **Run workflow**.
Después de eso se ejecutará solo 4 veces al día según los horarios cron de `.github/workflows/publish.yml`.

---

## Prueba local (sin publicar)

```bash
pip install -r requirements.txt
python3 -m src.main --dry-run
```

Esto generará las tarjetas en `media/` y el texto adaptado en `media/latest_preview.json`.
