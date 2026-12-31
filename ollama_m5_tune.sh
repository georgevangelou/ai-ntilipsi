#!/bin/zsh
set -e

usage() {
    echo "Usage: $0 [--enable | --reset | --status]"
    echo "  --enable   Unlock 20GB GPU limit and start 'ollama serve' with Flash Attention + Q8 KV cache"
    echo "  --reset    Stop Ollama, restore default GPU limit (~17.76GB), and unset env vars"
    echo "  --status   Show current GPU memory limit and active Ollama process"
    exit 1
}

stop_ollama() {
    pkill -x "Ollama" 2>/dev/null || true
    pkill -f "ollama serve" 2>/dev/null || true
    sleep 1
}

show_status() {
    local vram=$(sysctl -n iogpu.wired_limit_mb)
    echo "Current Settings:"
    echo "  • GPU Wired Limit : ${vram} MB ($(awk "BEGIN {printf \"%.2f\", $vram/1024}") GB)"
    if pgrep -f "ollama serve" > /dev/null; then
        echo "  • Ollama Server   : Running"
    else
        echo "  • Ollama Server   : Stopped"
    fi
}

case "$1" in
    --enable)
        echo "🚀 Unlocking 20GB GPU limit..."
        sudo sysctl -w iogpu.wired_limit_mb=20480 > /dev/null
        stop_ollama
        echo "🟢 Starting optimized 'ollama serve' (Press Ctrl+C to stop)..."
        exec env OLLAMA_FLASH_ATTENTION=1 OLLAMA_KV_CACHE_TYPE=q8_0 ollama serve
        ;;
    --reset)
        echo "🔄 Stopping Ollama and resetting to stock defaults..."
        stop_ollama
        sudo sysctl -w iogpu.wired_limit_mb=0 > /dev/null
        echo ""
        show_status
        ;;
    --status)
        show_status
        ;;
    *)
        usage
        ;;
esac

