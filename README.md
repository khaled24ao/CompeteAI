# CompeteAI: Enterprise-Grade Strategic Intelligence Suite

![App Preview](assets/app-preview.jpeg)

**CompeteAI** is a resilient, AI-powered competitor analysis platform designed for professional strategic auditing. It transforms raw web-scale data into executive-ready SWOT reports using a sophisticated multi-source search orchestration engine.

[![GitHub Portfolio](https://img.shields.io/badge/Portfolio-Showcase-blueviolet?style=for-the-badge&logo=github)](https://github.com/khaled24ao/CompeteAI)
[![Stack](https://img.shields.io/badge/Stack-Flask_%7C_Celery_%7C_Redis_%7C_Socket.io-0052FF?style=for-the-badge)](https://github.com/khaled24ao/CompeteAI)

## 🚀 Key Features

- **Strategic Search Orchestrator**: Aggregates data from multiple search engines with automatic fallbacks and "Cold-Start" business intuition.
- **Enterprise Glassmorphism UI**: A premium, modern dashboard with skeletal loading states and micro-animations.
- **Real-time Neural Synthesis**: Granular progress tracking via WebSockets as the AI reasons through competitive moats and market trends.
- **Resilient AI Reasoning**: Powered by an orchestration layer that ensures zero-failure strategic reports even when upstream APIs are degraded.
- **Fault-Tolerant Design**: Implements Circuit Breakers and Exponential Backoff for all external dependencies.

## 📸 Analysis Insight

![Analysis Result](assets/analysis-result.jpeg)
*Example of a deep strategic audit generated for an industry leader.*

## 🏗️ Architecture

```mermaid
graph TD
    User((User)) --> WebUI[Glassmorphism Frontend]
    WebUI --> Flask[Flask API Server]
    Flask --> Redis[(Redis Queue)]
    Redis --> Celery[Celery Worker Cluster]
    Celery --> Orchestrator[Search Orchestrator]
    Orchestrator --> Web[Web Data Sources]
    Orchestrator --> AI[AI Reasoning Engine]
    AI --> Logic[Strategic Synthesis]
    Logic --> SocketIO[Socket.io Real-time Updates]
    SocketIO --> WebUI
```

## 🛠️ Stack Overview

- **Backend**: Python, Flask, SQLAlchemy
- **Async Processing**: Celery & Redis
- **Real-time**: Socket.io (WebSockets)
- **AI Intelligence**: Groq (Llama 3), OpenAI Integration
- **UI/UX**: HTML5, Vanilla CSS3 (Glassmorphism), JavaScript (ES6+)
- **Testing**: Pytest (Enterprise Integration Suite)

## 🏁 Quick Start

1. **Clone the Repo**:
   ```bash
   git clone https://github.com/khaled24ao/CompeteAI.git
   cd CompeteAI
   ```

2. **Environment Setup**:
   Create a `.env` file from the provided example:
   ```bash
   cp .env.example .env
   # Add your API Keys (Groq, OpenAI, etc.)
   ```

3. **Install Dependencies**:
   ```bash
   pip install -r requirements.txt
   ```

4. **Launch Application**:
   ```bash
   python app.py
   ```

---
*Created as a high-end portfolio project to demonstrate Enterprise-grade AI system architecture.*
