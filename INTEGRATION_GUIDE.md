# Integration and Testing Guide

This guide ensures you can fully demonstrate the capabilities of the CompeteAI Enterprise Suite.

## 1. Automated Testing
We use `pytest` to verify the reliability of the API and the Search Orchestrator.

```powershell
# Run the enterprise suite tests
pytest tests/test_enterprise.py
```

## 2. Running the Full Stack
To see the real-time WebSocket updates and AI analysis in action:

### A. Start Redis (Requirement for Tasks)
```powershell
docker run -p 6379:6379 redis:alpine
```

### B. Start Celery Worker
```powershell
celery -A backend.tasks worker --loglevel=info
```

### C. Start Flask Backend
```powershell
python app.py
```

## 3. High-End Portfolio Demo (No Setup Needed)
If you are presenting this project and don't want to wait for live API calls:
1. Open the app in your browser.
2. Click the **"Demo Mode"** button in the top-right corner.
3. Observe the:
   - **Skeletal Loading**: Pre-analysis visual feedback.
   - **Glassmorphism UI**: Modern transparency and blur effects.
   - **Strategic SWOT Matrix**: Professional business layout.
   - **Staggered Animations**: Smooth entry of results.

## 4. Health Diagnostics
Visit `http://localhost:5000/api/v1/analyze/status` to see the new professional diagnostic output that checks:
- Database connectivity
- Redis availability
- AI Provider status
- Search Engine health
