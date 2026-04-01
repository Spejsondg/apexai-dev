# ApexAI Dev

**Autonomous Multi-Agent AI Development Assistant for ApexOS (.NET/C#)**

ApexAI Dev to w pelni autonomiczny, wieloagentowy system sztucznej inteligencji, zintegrowany ze srodowiskiem VS Code, pelniacy role "Cyfrowego Wspolnika" i zespolu programistycznego dla ekosystemu ApexOS.

## Architektura

System sklada sie z trzech filarow:

### 1. Zmysly (Frontend) - Wtyczka VS Code
- **Centrum Dowodzenia** - panel WebView w sidebar VS Code
- **Integracja DAP** - automatyczne przechwytywanie wyjatkow podczas debugowania
- **Nasluchiwanie LSP** - monitorowanie bledow i ostrzezen w czasie rzeczywistym
- **Interfejs Diff** - podglad zmian AI z opcjami Akceptuj/Odrzuc/Komentarz
- **WebSocket** - dwukierunkowa komunikacja na zywo z backendem

### 2. Mozg (Backend AI) - Serwer Python/FastAPI
- **System Wieloagentowy (LangGraph):**
  - **Architekt** - planuje zadania, analizuje kontekst (Gemini 1.5 Pro)
  - **Senior Developer** - generuje kod C# (Ollama/DeepSeek-Coder lub Gemini)
  - **Inzynier QA** - weryfikuje kompilacje w Docker sandbox
  - **Inspektor UI/UX** - analizuje interfejs uzytkownika (Vision model)
- **System Pamieci:**
  - **Neo4j** - baza grafowa przechowujaca AST projektu (dziedziczenie, DI, zaleznosci)
  - **ChromaDB** - baza wektorowa do semantycznego wyszukiwania kodu
  - **Redis** - przechowywanie stanu rozmowy i pracy agentow
- **Uslugi:**
  - **Tree-sitter Parser** - szybki parser kodu C#
  - **Git Manager** - automatyczne branche i commity
  - **Project Indexer** - skanowanie i indeksowanie projektow

### 3. Rece (Srodowisko Wykonawcze) - Docker Sandbox
- Izolowany kontener z .NET SDK 8.0
- Bezpieczna kompilacja bez wplywu na system hosta
- Petla samonaprawy (Self-Healing): QA -> Koder -> QA (max 3 proby)

## Stos Technologiczny

| Warstwa | Technologia |
|---------|-------------|
| Backend AI | Python 3.11+, FastAPI, LangGraph, LangChain |
| Modele AI | Google Gemini 1.5 Pro, Ollama + DeepSeek-Coder-V2 |
| Bazy Danych | Neo4j (graf), ChromaDB (wektory), Redis (sesje) |
| Parser | Tree-sitter (C#) |
| Frontend | TypeScript, VS Code Extension API |
| Komunikacja | WebSockets, REST API |
| Sandbox | Docker, .NET SDK 8.0 |

## Szybki Start

### Wymagania
- Python 3.11+
- Node.js 18+
- Docker & Docker Compose
- VS Code

### 1. Uruchom uslugi (Neo4j, ChromaDB, Redis)

```bash
cd docker
docker compose up -d
```

### 2. Uruchom backend

```bash
cd backend
poetry install
cp .env.example .env  # Skonfiguruj klucze API
poetry run uvicorn app.main:app --reload
```

### 3. Zainstaluj wtyczke VS Code

```bash
cd vscode-extension
npm install
npm run compile
# Uruchom VS Code z F5 (Extension Development Host)
```

### 4. Zaindeksuj projekt

W VS Code: `Ctrl+Shift+P` -> `ApexAI: Index Project`

## Konfiguracja

Skopiuj `.env.example` do `.env` i ustaw:

```env
APEXAI_GEMINI_API_KEY=your-api-key
APEXAI_OLLAMA_BASE_URL=http://localhost:11434
APEXAI_PROJECT_ROOT=/path/to/ApexOS
```

## Przykladowy Workflow (Self-Healing)

1. Piszesz: *"Dodaj do ClientsController metode usuwania wielu klientow naraz"*
2. **Architekt** analizuje projekt, tworzy plan 3 krokow
3. System tworzy branch: `feature/bulk-delete-clients`
4. **Koder** generuje kod C#
5. **QA** kompiluje w Docker - blad: brak `using System.Collections.Generic;`
6. **Koder** naprawia, **QA** kompiluje ponownie - sukces!
7. Dostajesz powiadomienie z podgladem zmian (Diff)
8. Klikasz "Akceptuj" -> automatyczny commit

## Bezpieczenstwo

- **Zero Broken Commits** - zakaz commitowania nieskompilowanego kodu
- **Kontrola Niszczaca** - blokada DROP TABLE/DELETE z podwojnym potwierdzeniem
- **Virtual File System** - AI pracuje na kopii plikow, nie na oryginale
- **Docker Sandbox** - izolowane srodowisko wykonawcze

## Struktura Projektu

```
apexai-dev/
├── backend/                    # Serwer AI (Python/FastAPI)
│   ├── app/
│   │   ├── agents/             # System wieloagentowy
│   │   │   ├── architect.py    # Agent Architekt (Planer)
│   │   │   ├── coder.py        # Agent Koder (DeepSeek/Gemini)
│   │   │   ├── qa.py           # Agent QA (Docker build)
│   │   │   ├── ui_inspector.py # Agent Inspektor UI
│   │   │   ├── workflow.py     # LangGraph orchestration
│   │   │   └── prompts.py      # System prompts
│   │   ├── memory/             # Systemy pamieci
│   │   │   ├── graph_store.py  # Neo4j (AST/graf kodu)
│   │   │   ├── vector_store.py # ChromaDB (semantyczne)
│   │   │   └── session_store.py# Redis (sesje)
│   │   ├── models/             # Modele danych
│   │   ├── services/           # Uslugi
│   │   │   ├── parser.py       # Tree-sitter C# parser
│   │   │   ├── sandbox.py      # Docker sandbox manager
│   │   │   └── git_manager.py  # Git operations
│   │   ├── utils/              # Narzedzia
│   │   └── main.py             # FastAPI entry point
│   ├── tests/                  # Testy
│   └── pyproject.toml
├── vscode-extension/           # Wtyczka VS Code (TypeScript)
│   ├── src/
│   │   ├── extension.ts        # Entry point
│   │   ├── providers/          # UI providers
│   │   │   ├── chat-view-provider.ts  # Centrum Dowodzenia
│   │   │   └── diff-provider.ts       # Diff view
│   │   └── services/           # Uslugi klienckie
│   │       ├── api-client.ts          # REST client
│   │       ├── websocket-client.ts    # WebSocket client
│   │       ├── diagnostics-watcher.ts # LSP watcher
│   │       └── debug-watcher.ts       # DAP watcher
│   └── package.json
├── docker/                     # Konfiguracja Docker
│   ├── sandbox/                # .NET build sandbox
│   ├── services/               # Backend Dockerfile
│   └── docker-compose.yml      # Wszystkie uslugi
└── README.md
```

## API Endpoints

| Endpoint | Metoda | Opis |
|----------|--------|------|
| `/health` | GET | Health check |
| `/status` | GET | Status systemu |
| `/api/chat` | POST | Wyslij polecenie do AI |
| `/api/diff/response` | POST | Odpowiedz na diff (accept/reject) |
| `/api/diagnostics` | POST | Odbierz diagnostyki LSP |
| `/api/debug/event` | POST | Odbierz zdarzenia debuggera |
| `/api/project/index` | POST | Zaindeksuj projekt |
| `/ws` | WebSocket | Komunikacja real-time |

## Licencja

Proprietary - All rights reserved.
