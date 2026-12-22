#!/bin/bash
# CYSAT Space Range — services management (same interface as the OT arena manage.sh).
# Auto-discovers every service directory under ../services and drives its compose file.
set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SERVICES_DIR="$(dirname "$SCRIPT_DIR")/services"

RED='\033[0;31m'; GREEN='\033[0;32m'; YELLOW='\033[1;33m'; BLUE='\033[0;34m'; NC='\033[0m'
log()     { echo -e "${GREEN}[$(date +'%H:%M:%S')]${NC} $1"; }
error()   { echo -e "${RED}[ERROR]${NC} $1" >&2; }
info()    { echo -e "${BLUE}[INFO]${NC} $1"; }

# Discover services (one sub-directory per service, each with a docker-compose.yml)
mapfile -t SERVICES < <(cd "$SERVICES_DIR" 2>/dev/null && for d in */; do [ -f "$d/docker-compose.yml" ] && echo "${d%/}"; done)

compose() { if command -v docker-compose &>/dev/null; then docker-compose "$@"; else docker compose "$@"; fi; }

check_deps() {
  command -v docker &>/dev/null || { error "Docker not installed"; exit 1; }
  docker compose version &>/dev/null || command -v docker-compose &>/dev/null || { error "Docker Compose not installed"; exit 1; }
}

do_one() { # op service
  local op=$1 svc=$2 path="$SERVICES_DIR/$2"
  [ -d "$path" ] || { error "Service $svc not found"; return 1; }
  cd "$path"
  case $op in
    start)   log "Starting $svc";   compose up -d --build ;;
    stop)    log "Stopping $svc";   compose down ;;
    restart) log "Restarting $svc"; compose down; sleep 1; compose up -d --build ;;
    status)  echo -e "\n${BLUE}=== $svc ===${NC}"; compose ps ;;
    logs)    compose logs --tail="${3:-50}" -f ;;
    health)
      local cids; cids=$(compose ps -q 2>/dev/null)
      if [ -z "$cids" ]; then echo -e "${RED}✗ $svc: no containers${NC}";
      else
        local up tot; up=$(compose ps | grep -c -i " up\|running" || true); tot=$(compose ps -q | wc -l)
        if [ "$up" -ge "$tot" ] && [ "$up" -gt 0 ]; then echo -e "${GREEN}✓ $svc: $up/$tot up${NC}";
        else echo -e "${YELLOW}⚠ $svc: $up/$tot up${NC}"; fi
      fi ;;
  esac
}

for_all() { for s in "${SERVICES[@]}"; do do_one "$1" "$s"; echo; done; }

usage() {
cat <<EOF
CYSAT Space Range — service manager
Usage: $0 {start|stop|restart|status|health|logs|list} [service]
  start [svc]    build + start service(s)   (default: all)
  stop  [svc]    stop service(s)
  restart [svc]  rebuild + restart
  status [svc]   docker compose ps
  health         up/total per service
  logs <svc> [n] follow last n log lines
  list           discovered services
Discovered: ${SERVICES[*]:-<none>}
EOF
}

main() {
  check_deps
  local cmd=${1:-help} svc=${2:-all} opt=${3:-}
  case $cmd in
    start|stop|restart|status) [ "$svc" = all ] && for_all "$cmd" || do_one "$cmd" "$svc" ;;
    health) for s in "${SERVICES[@]}"; do do_one health "$s"; done ;;
    logs)   [ "$svc" = all ] && { error "specify a service for logs"; exit 1; }; do_one logs "$svc" "$opt" ;;
    list)   echo -e "${BLUE}Services:${NC}"; for s in "${SERVICES[@]}"; do echo -e "  ${GREEN}✓${NC} $s"; done ;;
    help|-h|--help) usage ;;
    *) error "unknown command: $cmd"; usage; exit 1 ;;
  esac
}
main "$@"c