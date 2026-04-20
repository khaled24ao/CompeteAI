#!/bin/bash
# CompeteAI Deployment Script
# Usage: ./deploy.sh [staging|production]

set -e

ENVIRONMENT=${1:-staging}
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# Validate environment
if [[ "$ENVIRONMENT" != "staging" && "$ENVIRONMENT" != "production" ]]; then
    echo "Usage: $0 [staging|production]"
    exit 1
fi

echo "🚀 Deploying CompeteAI to $ENVIRONMENT..."

# Load environment-specific configuration
if [[ -f "$SCRIPT_DIR/config/${ENVIRONMENT}.env" ]]; then
    export $(cat "$SCRIPT_DIR/config/${ENVIRONMENT}.env" | xargs)
fi

# === PRE-DEPLOYMENT CHECKS ===
echo "🔍 Running pre-deployment checks..."

# Check Docker
if ! command -v docker &> /dev/null; then
    echo "❌ Docker is not installed"
    exit 1
fi

if ! command -v docker-compose &> /dev/null; then
    echo "❌ Docker Compose is not installed"
    exit 1
fi

# Check connectivity to server
if [[ -n "$SERVER_IP" ]]; then
    echo "📡 Checking server connectivity..."
    if ! ssh -o ConnectTimeout=10 "$DEPLOY_USER@$SERVER_IP" "echo online" &> /dev/null; then
        echo "❌ Cannot connect to server $SERVER_IP"
        exit 1
    fi
    echo "✅ Server is reachable"
fi

# === BUILD IMAGES ===
echo "🔨 Building Docker images..."
docker-compose -f docker-compose.yml build --no-cache

# === RUN DATABASE MIGRATIONS ===
echo "🗄️  Running database migrations..."
docker-compose -f docker-compose.yml run --rm web flask db upgrade

# === DEPLOY ===
echo "📦 Deploying to $ENVIRONMENT..."

if [[ "$ENVIRONMENT" == "production" ]]; then
    # Production deployment with zero-downtime strategy
    echo "⚡ Using blue-green deployment for production..."
    
    # 1. Deploy new version to green environment
    docker-compose -f docker-compose.prod.yml \
        -f docker-compose.green.yml \
        up -d --build
    
    # 2. Wait for health check
    echo "⏳ Waiting for new instance to be healthy..."
    for i in {1..30}; do
        if curl -sf "http://green.competeai.com/health" &> /dev/null; then
            echo "✅ New instance is healthy"
            break
        fi
        echo "Waiting... ($i/30)"
        sleep 10
    done
    
    # 3. Switch load balancer (nginx)
    echo "🔄 Switching traffic to new version..."
    ssh "$DEPLOY_USER@$SERVER_IP" "sudo nginx -s reload"
    
    # 4. Graceful shutdown of old version
    docker-compose -f docker-compose.prod.yml \
        -f docker-compose.blue.yml \
        down
    
else
    # Simple deployment for staging
    echo "📦 Deploying to staging..."
    docker-compose -f docker-compose.yml up -d --build
fi

# === POST-DEPLOYMENT CHECKS ===
echo "🔍 Running post-deployment checks..."

# Health check
for i in {1..10}; do
    if curl -sf "http://localhost:5000/health" &> /dev/null; then
        echo "✅ Application health check passed"
        break
    fi
    echo "Waiting for app to start... ($i/10)"
    sleep 5
done

# Check all services
echo "📊 Service status:"
docker-compose -f docker-compose.yml ps

# === NOTIFICATION ===
echo "📣 Deployment complete!"
echo "🌐 Application URL: http://localhost:5000"
echo "📊 Flower monitoring: http://localhost:5555"
echo "🗄️  Database: localhost:5432"
echo "📦 Redis: localhost:6379"

# Send notification (Slack/Email)
if [[ -n "$SLACK_WEBHOOK" ]]; then
    curl -X POST -H 'Content-type: application/json' \
        --data "{\"text\":\"✅ CompeteAI deployed to $ENVIRONMENT environment\"}" \
        "$SLACK_WEBHOOK" &> /dev/null || true
fi

echo "✨ Deployment successful!"
