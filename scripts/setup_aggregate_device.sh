#!/bin/bash

# Setup script for creating vangohear aggregate audio device on macOS

set -e

echo "🎤 VangoHear Audio Setup"
echo "========================"
echo ""

# Check if running on macOS
if [[ "$OSTYPE" != "darwin"* ]]; then
    echo "❌ This script is for macOS only"
    exit 1
fi

# Check for BlackHole installation
echo "🔍 Checking for BlackHole..."
if system_profiler SPAudioDataType | grep -q "BlackHole"; then
    echo "✅ BlackHole is installed"
else
    echo "❌ BlackHole not found"
    echo ""
    echo "Please install BlackHole first:"
    echo "  brew install blackhole-2ch"
    echo "OR"
    echo "  Download from: https://existential.audio/blackhole/"
    exit 1
fi

# Instructions for creating aggregate device
echo ""
echo "📝 Instructions to create Aggregate Device:"
echo "==========================================="
echo ""
echo "1. Opening Audio MIDI Setup..."
open -a "Audio MIDI Setup"

sleep 2

echo ""
echo "2. In Audio MIDI Setup window:"
echo "   a. Click the '+' button at bottom left"
echo "   b. Select 'Create Aggregate Device'"
echo ""
echo "3. Configure the Aggregate Device:"
echo "   a. Name it: vangohear-aggregate"
echo "   b. Check the boxes for:"
echo "      ✓ BlackHole 2ch"
echo "      ✓ Your microphone (e.g., MacBook Pro Microphone)"
echo ""
echo "4. Important settings:"
echo "   a. Enable 'Drift Correction' for BlackHole 2ch"
echo "   b. Set Sample Rate to 48000 Hz (or match your preference)"
echo "   c. Keep the window open during recording for monitoring"
echo ""
echo "5. When recording with vangohear:"
echo "   a. Set your system output to BlackHole 2ch"
echo "   b. This routes system audio through BlackHole"
echo "   c. The aggregate device will capture both system + mic"
echo ""

read -p "Press Enter when you've created the aggregate device..."

# Verify the aggregate device was created
echo ""
echo "🔍 Verifying aggregate device..."

if system_profiler SPAudioDataType | grep -q "vangohear-aggregate"; then
    echo "✅ Aggregate device 'vangohear-aggregate' created successfully!"
    echo ""
    echo "🎉 Setup complete! You can now use:"
    echo "   vangohear start --session 'Test' --input aggregate"
else
    echo "⚠️  Could not find 'vangohear-aggregate' device"
    echo ""
    echo "If you named it differently, you can specify it in config.yaml:"
    echo "  audio:"
    echo "    aggregate_device_name: 'your-device-name'"
    echo ""
    echo "Or use dual-input mode as fallback:"
    echo "   vangohear start --session 'Test' --input dual"
fi

echo ""
echo "📚 Additional Resources:"
echo "  - Troubleshooting: vangohear doctor"
echo "  - List devices: vangohear devices"
echo "  - Documentation: https://github.com/vangohear/vangohear"