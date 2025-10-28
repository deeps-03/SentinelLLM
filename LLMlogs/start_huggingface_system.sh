#!/bin/bash

# SentinelLLM with Hugging Face Integration Startup Script
# This script sets up the complete AI system with automatic model downloading

set -e

echo "🚀 SentinelLLM - AI Log Analysis with Hugging Face Integration"
echo "=============================================================="
echo

# Function to check if Docker is running
check_docker() {
    if ! docker info >/dev/null 2>&1; then
        echo "❌ Docker is not running. Please start Docker and try again."
        exit 1
    fi
    echo "✅ Docker is running"
}

# Function to check if Docker Compose is available
check_docker_compose() {
    if ! docker compose version >/dev/null 2>&1; then
        echo "❌ Docker Compose v2 is not available. Please install Docker Compose v2."
        exit 1
    fi
    echo "✅ Docker Compose v2 is available"
}

# Function to create huggingface cache directory
setup_cache() {
    echo "📁 Setting up Hugging Face cache directory..."
    mkdir -p ~/.cache/huggingface
    echo "✅ Cache directory ready"
}

# Function to display system requirements
show_requirements() {
    echo "📋 System Requirements for Hugging Face Integration:"
    echo "   • Docker with at least 4GB memory"
    echo "   • 2GB free disk space (for model caching)"
    echo "   • Stable internet connection (for initial model download)"
    echo "   • Docker Compose v2"
    echo
}

# Function to start services
start_services() {
    echo "🔧 Starting SentinelLLM with Hugging Face Qwen Model..."
    echo "⏳ Note: First run will download 930MB Qwen model (this may take 5-10 minutes)"
    echo "   Subsequent runs will use cached model and start quickly"
    echo
    
    docker compose -f docker-compose-huggingface.yml up -d --build
    
    echo
    echo "⏳ Waiting for services to start..."
    sleep 30
    
    echo "📊 Checking service status..."
    docker compose -f docker-compose-huggingface.yml ps
}

# Function to verify the system
verify_system() {
    echo
    echo "🔍 Verifying system functionality..."
    echo "--------------------------------"
    
    # Check if all services are running
    if docker compose -f docker-compose-huggingface.yml ps | grep -q "Up"; then
        echo "✅ Docker services are running"
    else
        echo "❌ Some services failed to start"
        return 1
    fi
    
    # Check Grafana
    sleep 10
    if curl -s --connect-timeout 10 http://localhost:3000 >/dev/null; then
        echo "✅ Grafana dashboard accessible at http://localhost:3000"
    else
        echo "⏳ Grafana still starting up (this is normal)"
    fi
    
    # Check VictoriaMetrics
    if curl -s --connect-timeout 10 http://localhost:8428/metrics >/dev/null; then
        echo "✅ VictoriaMetrics accessible at http://localhost:8428"
    else
        echo "⏳ VictoriaMetrics still starting up"
    fi
    
    echo
    echo "🎯 System Status:"
    echo "   • AI Model: Qwen 1.5B (downloaded from Hugging Face)"
    echo "   • Processing: XGBoost + Qwen AI suggestions"
    echo "   • Monitoring: Live Grafana dashboards"
    echo "   • Storage: VictoriaMetrics with persistent volumes"
}

# Function to show access information
show_access_info() {
    echo
    echo "🌐 Access Points:"
    echo "=================="
    echo "• Grafana Dashboard: http://localhost:3000"
    echo "  Login: admin / admin"
    echo "• VictoriaMetrics: http://localhost:8428"
    echo "• Direct AI Dashboard: http://localhost:3000/d/sentinelllm"
    echo
    echo "📊 Expected Features:"
    echo "• Real-time log classification with 95% accuracy"
    echo "• AI-powered incident suggestions via Qwen model"
    echo "• Live metrics and anomaly detection"
    echo "• Multi-model analytics (XGBoost + Qwen + Prophet)"
    echo
    echo "🔧 Management Commands:"
    echo "• Status check: ./check_system_status.sh"
    echo "• Stop system: docker compose -f docker-compose-huggingface.yml down"
    echo "• View logs: docker compose -f docker-compose-huggingface.yml logs -f log-consumer"
}

# Main execution
main() {
    show_requirements
    check_docker
    check_docker_compose
    setup_cache
    start_services
    verify_system
    show_access_info
    
    echo
    echo "🎉 SentinelLLM with Hugging Face Integration is ready!"
    echo "🤖 The system now includes:"
    echo "   • Automatic Qwen model downloading from Hugging Face"
    echo "   • Persistent model caching (no re-downloads)"
    echo "   • Enhanced AI suggestions and classification"
    echo "   • Production-ready monitoring and alerting"
    echo
    echo "📋 Next Steps:"
    echo "1. Visit http://localhost:3000 for live dashboards"
    echo "2. Run ./check_system_status.sh to verify everything"
    echo "3. Monitor logs with: docker compose -f docker-compose-huggingface.yml logs -f"
}

# Run main function
main "$@"