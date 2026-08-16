#!/bin/bash
set -e
echo "Starting AI Labs (mock profile, zero keys)..."
# Backend
cd backend
export APP_PROFILE=mock
export DATABASE_URL=sqlite:///./ai_labs.db
export SECRET_KEY=dev-secret-key-change-in-prod-32chars!
python3 -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload &
BACKEND_PID=$!
cd ..
# Frontend
cd frontend
npm run dev &
FRONTEND_PID=$!
echo "Backend PID $BACKEND_PID on http://localhost:8000/docs"
echo "Frontend PID $FRONTEND_PID on http://localhost:5173"
wait
