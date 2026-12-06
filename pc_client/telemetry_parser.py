#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Parseur unifié de télémétrie UART STM32 / FreeRTOS.
Supporte les formats émis par firmware/Core/Src/cpu_monitor.c et firmware/Projet_SI/Core/Src/main.c :
  - Trames d'alerte : "ALERT,<cpu>"
  - Lignes de télémétrie : "cpu=87% heap=12345 jitter_max=12 us deadline_miss=0"
    ou "cpu=1% idle=590000000 ref=279346 jitter_max=0 us miss=0"
"""

import re
from typing import Optional, Dict, Any

_KV_PATTERN = re.compile(r"([a-zA-Z_]+)=([^\s]+)")


def parse_telemetry_line(line: str) -> Optional[Dict[str, Any]]:
    """Analyse une ligne UART brute et retourne un dictionnaire structuré ou None."""
    if not line:
        return None

    stripped = line.strip()
    if not stripped:
        return None

    if stripped.startswith("ALERT"):
        parts = stripped.split(",")
        cpu_val: Optional[int] = None
        if len(parts) > 1:
            try:
                cpu_val = int(parts[1].strip().replace("%", ""))
            except ValueError:
                cpu_val = None
        return {
            "type": "alert",
            "cpu": cpu_val,
            "raw": stripped,
        }

    if "cpu=" in stripped:
        data: Dict[str, Any] = {
            "type": "telemetry",
            "raw": stripped,
        }
        for key, raw_val in _KV_PATTERN.findall(stripped):
            clean_val = raw_val.rstrip("%")
            try:
                int_val = int(clean_val)
            except ValueError:
                continue

            if key == "cpu":
                data["cpu"] = int_val
            elif key == "jitter_max":
                data["jitter"] = int_val
            elif key in ("miss", "deadline_miss"):
                data["miss"] = int_val
            elif key in ("heap", "idle", "ref"):
                data[key] = int_val

        if "cpu" in data:
            return data

    return None


def should_trigger_alert(last_alert_time: float, now: float, cooldown_seconds: float) -> bool:
    """Vérifie si la fenêtre anti-spam (cooldown) est écoulée."""
    if last_alert_time <= 0:
        return True
    return (now - last_alert_time) > cooldown_seconds
