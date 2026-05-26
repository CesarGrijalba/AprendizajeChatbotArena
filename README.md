# AI Chatbot Arena Local

Plataforma local para comparar chatbots, subir documentos, consultar repositorios de aprendizaje y medir calidad/tiempo de respuesta entre modelos.

## Qué incluye

- Modo chatbot normal.
- Modo aprendizaje seleccionado con documentos propios.
- Modo comparativo o arena.
- Selector de arena: con calificación cruzada o sin calificación.
- Calificación cruzada entre modelos de 1 a 100.
- Desempate por menor tiempo de respuesta cuando la arena usa calificación.
- Historial de conversaciones y batallas en SQLite.
- Carga de archivos PDF, DOCX, XLSX, PPTX, TXT, MD, CSV, JSON y código.
- Generador de imágenes por prompt usando Pollinations.
- Tabla comparativa de modelos integrada en la interfaz.
- Preparado para migrar después a nube.


## Modos del Arena

La arena ahora tiene dos formas de ejecución:

1. **Sin calificación**: todas las IA seleccionadas responden en paralelo. El sistema guarda la pregunta, respuestas y tiempos, pero no ejecuta evaluación cruzada ni declara ganador. Este modo es más liviano y sirve para observar estilo, velocidad y diferencias de respuesta.
2. **Con calificación cruzada**: todas las IA responden y luego cada modelo evalúa las respuestas de los demás con puntaje de 1 a 100. El sistema guarda respuestas, tiempos, calificaciones, justificaciones y ganador. Este modo consume más recursos porque multiplica las llamadas a modelos.

Ambos modos quedan almacenados en el historial de arena.

## Arquitectura

```text
ai-chatbot-arena-local/
├─ backend/                 # FastAPI + SQLite + RAG ligero
│  ├─ app/
│  │  ├─ main.py            # Endpoints principales
│  │  ├─ db.py              # SQLite e historial
│  │  ├─ config.py          # Variables de entorno
│  │  └─ services/
│  │     ├─ providers.py    # Ollama, Gemini, Groq, OpenRouter, demo
│  │     ├─ document_loader.py
│  │     ├─ rag.py
│  │     ├─ evaluator.py
│  │     └─ image_service.py
│  ├─ requirements.txt
│  └─ .env.example
└─ frontend/                # React + Vite
   ├─ src/App.jsx
   ├─ src/styles.css
   └─ package.json
```

## Cómo funciona el “aprendizaje”

No se reentrena el modelo desde cero. Eso sería costoso y pesado para un equipo de 8 GB RAM.

Esta versión usa RAG:

1. Subes un archivo.
2. El backend extrae texto.
3. Divide el texto en fragmentos.
4. Guarda esos fragmentos en SQLite.
5. Cuando preguntas, busca los fragmentos más relacionados.
6. Envía esos fragmentos como contexto al modelo elegido.
7. El modelo responde con base en el documento.

Esto es más eficiente, defendible y realista para una versión local.

## Requisitos recomendados

- Windows 10/11.
- Python 3.11 o 3.12. Evita Python 3.14 para este proyecto, porque algunas librerías todavía pueden fallar.
- Node.js 20 o 22.
- Ollama opcional para modelos locales.
- Internet si usas Gemini, Groq, OpenRouter o Pollinations.

## Instalación local paso a paso

### 1. Descomprimir el proyecto

Descomprime el `.zip` en una carpeta sencilla, por ejemplo:

```powershell
C:\Users\TU_USUARIO\Desktop\ai-chatbot-arena-local
```

### 2. Crear entorno del backend

Abre PowerShell en la carpeta del proyecto:

```powershell
cd C:\Users\TU_USUARIO\Desktop\ai-chatbot-arena-local\backend
py -3.12 -m venv .venv
.\.venv\Scripts\activate
python -m pip install --upgrade pip
pip install -r requirements.txt
```

Si no tienes Python 3.12, mira versiones instaladas:

```powershell
py -0p
```

### 3. Crear archivo `.env`

Dentro de `backend`, copia el ejemplo:

```powershell
copy .env.example .env
```

Puedes dejar las llaves vacías al inicio. La app funcionará con el modelo `demo-local`.

### 4. Ejecutar backend

```powershell
uvicorn app.main:app --reload --port 8000
```

Prueba en navegador:

```text
http://127.0.0.1:8000/health
```

Debe salir algo como:

```json
{"status":"ok","env":"local"}
```

### 5. Instalar frontend

Abre otra terminal:

```powershell
cd C:\Users\TU_USUARIO\Desktop\ai-chatbot-arena-local\frontend
npm install
npm run dev
```

Abre:

```text
http://localhost:5173
```

## Activar modelos locales con Ollama

Instala Ollama desde su página oficial. Luego, en PowerShell:

```powershell
ollama pull llama3.2:1b
ollama pull gemma:2b
ollama pull qwen2.5:0.5b
```

Con 8 GB RAM conviene empezar con modelos pequeños. Si notas lentitud, usa solo `llama3.2:1b` o `qwen2.5:0.5b`.

Para probar Ollama:

```powershell
ollama run llama3.2:1b
```

La app consume Ollama en:

```text
http://localhost:11434
```

## Activar APIs externas

Edita `backend/.env` y coloca las llaves que tengas.

```env
GEMINI_API_KEY=tu_llave
GROQ_API_KEY=tu_llave
OPENROUTER_API_KEY=tu_llave
```

Reinicia el backend después de editar `.env`.

## Modos de uso

### 1. Chatbot normal

Entra en `Chat`, elige modelo y pregunta lo que quieras.

### 2. Aprendizaje seleccionado

1. Entra en `Repositorios`.
2. Crea un repositorio.
3. Sube archivos.
4. Vuelve a `Chat`.
5. Cambia modo a `Aprendizaje seleccionado`.
6. Elige repositorio y pregunta.

### 3. Arena comparativa

1. Entra en `Arena`.
2. Elige `Chatbot general` o `Aprendizaje seleccionado`.
3. Selecciona mínimo dos modelos.
4. Escribe una pregunta.
5. Ejecuta la competencia.

La app hace esto:

- Cada modelo responde.
- Se mide el tiempo en milisegundos.
- Cada modelo califica las respuestas de los demás.
- Se calcula promedio.
- Si hay empate de calidad, gana el más rápido.

## Generación de imágenes

Entra en `Imágenes`, escribe un prompt y genera.

Esta primera integración devuelve una URL de imagen generada por Pollinations.

## Tabla comparativa resumida

| Modelo | Ventajas | Desventajas | Ideal para |
|---|---|---|---|
| Demo local | No requiere internet ni llaves | No es un LLM real | Probar la app |
| Ollama Llama 3.2 1B | Privado, local, liviano | Calidad limitada | Equipo de 8 GB RAM |
| Ollama Gemma 2B | Local, aceptable para pruebas | Puede ser lento en CPU | Comparar local vs nube |
| Ollama Qwen pequeño | Muy liviano | Respuestas simples | Pruebas rápidas |
| Gemini Flash Lite | Buena calidad/velocidad | Requiere API key y cuota | Uso general fuerte |
| Groq | Muy rápido | Depende de modelos/cuotas | Arena por velocidad |
| OpenRouter Free | Muchos modelos desde una API | El modelo gratuito puede variar | Variedad comparativa |
| Pollinations imagen | Rápido para prototipos visuales | Calidad/cuotas pueden variar | Generar imágenes |

## Limitaciones honestas

- Los PDF escaneados o imágenes necesitan OCR externo para extraer texto.
- Los modelos gratuitos pueden cambiar nombres, cuotas o disponibilidad.
- SQLite sirve perfecto localmente, pero para nube conviene migrar a PostgreSQL.
- El sistema no “entrena” modelos: usa RAG, que es lo adecuado para consultar documentos.
- La evaluación cruzada no es verdad absoluta; es una aproximación útil para comparar desempeño.

## Próxima fase: nube

Cuando esta versión local esté funcionando, lo más ordenado será:

- Frontend en Netlify o Vercel.
- Backend en Render, Railway o Fly.io.
- Base de datos en Supabase PostgreSQL.
- Archivos en Supabase Storage o S3 compatible.
- Variables de entorno configuradas en el panel de la nube.

## Comandos rápidos

Backend:

```powershell
cd backend
.\.venv\Scripts\activate
uvicorn app.main:app --reload --port 8000
```

Frontend:

```powershell
cd frontend
npm run dev
```
