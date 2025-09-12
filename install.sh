#!/bin/bash

# Installation script for vangohear

set -e

echo "🚀 VangoHear Installation"
echo "========================"
echo ""

# Check Python version
PYTHON_VERSION=$(python3 --version 2>&1 | grep -oE '[0-9]+\.[0-9]+' | head -1)
REQUIRED_VERSION="3.11"

if [ "$(printf '%s\n' "$REQUIRED_VERSION" "$PYTHON_VERSION" | sort -V | head -n1)" != "$REQUIRED_VERSION" ]; then
    echo "❌ Python $REQUIRED_VERSION or higher is required (found $PYTHON_VERSION)"
    exit 1
fi

echo "✅ Python $PYTHON_VERSION"

# Check for uv (optional but recommended)
if command -v uv &> /dev/null; then
    echo "✅ uv is installed"
    USE_UV=true
else
    echo "📝 uv not found, using pip (consider installing uv for faster installs)"
    echo "   Install with: curl -LsSf https://astral.sh/uv/install.sh | sh"
    USE_UV=false
fi

# Create virtual environment
echo ""
echo "📦 Setting up virtual environment..."

if [ "$USE_UV" = true ]; then
    uv venv
    source .venv/bin/activate
    echo "Installing dependencies with uv..."
    uv pip install -e ".[all,dev]"
else
    python3 -m venv .venv
    source .venv/bin/activate
    pip install --upgrade pip
    echo "Installing dependencies with pip..."
    pip install -e ".[all,dev]"
fi

echo ""
echo "✅ Dependencies installed"

# Test the installation
echo ""
echo "🧪 Testing installation..."
python test_setup.py

echo ""
echo "✨ Installation complete!"
echo ""
echo "Next steps:"
echo "1. Activate the virtual environment:"
echo "   source .venv/bin/activate"
echo ""
echo "2. Set up audio (macOS):"
echo "   ./scripts/setup_aggregate_device.sh"
echo ""
echo "3. Configure Deepgram API (optional):"
echo "   export DEEPGRAM_API_KEY='your-api-key'"
echo ""
echo "4. Test the system:"
echo "   vangohear doctor"
echo ""
echo "5. Start transcribing:"
echo "   vangohear start --session 'My Meeting'"
echo ""
echo "For more help: vangohear --help"