"""
Guarda operacional para proteção do Sybase SQL Anywhere em produção:
1. Janela de horário: bloqueia consultas analíticas/pesadas em horário comercial (07:30-18:30 Seg-Sex).
2. Circuit Breaker: suspende coletas se a latência ultrapassar o limite ou houver erro no banco.
3. Throttle: pausa configurável entre consultas por empresa para não saturar disco/CPU.
"""
import time as time_mod
from datetime import datetime, time, timedelta, timezone
from typing import Callable, Optional

try:
    from zoneinfo import ZoneInfo
    _BRT = ZoneInfo("America/Sao_Paulo")
except Exception:
    _BRT = timezone(timedelta(hours=-3))


def now_brt() -> datetime:
    """Retorna datetime atual no fuso America/Sao_Paulo (BRT)."""
    return datetime.now(_BRT)


class SybaseSafetyGuard:
    """Controla janela de execução pesada, circuit breaker por latência e throttle."""

    def __init__(
        self,
        *,
        business_start: time = time(7, 30),
        business_end: time = time(18, 30),
        max_latency_ms: int = 800,
        cooldown_seconds: int = 300,
        throttle_seconds: float = 0.75,
        allow_heavy_anytime: bool = False,
        sleep_fn: Callable[[float], None] = time_mod.sleep,
    ):
        self.business_start = business_start
        self.business_end = business_end
        self.max_latency_ms = max_latency_ms
        self.cooldown_seconds = cooldown_seconds
        self.throttle_seconds = throttle_seconds
        self.allow_heavy_anytime = allow_heavy_anytime
        self._sleep_fn = sleep_fn
        self._circuit_open_until: Optional[datetime] = None

    def is_heavy_window_open(self, now: Optional[datetime] = None) -> bool:
        """Retorna True fora do horário comercial (18:30-07:30 Seg-Sex ou fins de semana)."""
        if self.allow_heavy_anytime:
            return True
        dt = now or now_brt()
        if dt.tzinfo is not None:
            dt = dt.astimezone(_BRT)
        # Sábado (5) e Domingo (6) são liberados para carga com throttle
        if dt.weekday() >= 5:
            return True
        current_time = dt.time()
        return not (self.business_start <= current_time < self.business_end)

    def is_circuit_open(self, now: Optional[datetime] = None) -> bool:
        """Retorna True enquanto o circuit breaker estiver em cooldown."""
        if self._circuit_open_until is None:
            return False
        dt = now or now_brt()
        if dt >= self._circuit_open_until:
            self._circuit_open_until = None
            return False
        return True

    def record_health(
        self,
        status_sybase: str,
        latencia_ms: Optional[int],
        now: Optional[datetime] = None,
    ) -> bool:
        """Registra saúde do Sybase; abre circuit breaker se houver erro ou latência alta."""
        dt = now or now_brt()
        unhealthy = status_sybase != "OK" or (
            latencia_ms is not None and latencia_ms > self.max_latency_ms
        )
        if unhealthy:
            self._circuit_open_until = dt + timedelta(seconds=self.cooldown_seconds)
            return False
        return not self.is_circuit_open(now=dt)

    def throttle(self) -> None:
        """Aplica pausa entre consultas pesadas por empresa para preservar I/O e CPU."""
        if self.throttle_seconds > 0:
            self._sleep_fn(self.throttle_seconds)
