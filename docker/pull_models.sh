#!/bin/bash
# Pull Ollama models on EC2 startup or Docker build
# Called from EC2 user data or docker-compose init

MODELS=${OLLAMA_MODELS:-"llama3 nomic-embed-text"}

echo "Waiting for Ollama server..."
for i in $(seq 1 60); do
    if curl -sf http://localhost:11434/api/tags > /dev/null 2>&1; then
        echo "Ollama ready!"
        break
    fi
    sleep 2
done

echo "Pulling models: $MODELS"
for model in $MODELS; do
    echo "Pulling $model..."
    ollama pull "$model" && echo "✓ $model" || echo "✗ $model failed"
done

echo "Done. Installed models:"
ollama list
