"""Seuil de chauffage et régulation par consigne."""
from __future__ import annotations

from .const import (
    HYSTERESIS,
    PRESET_COMFORT,
    PRESET_COMFORT_M1,
    PRESET_COMFORT_M2,
    PRESET_ECO,
    PRESET_FROST_PROTECTION,
    PRESET_OFF,
    VACATION_FROST_FLOOR,
    VACATION_FROST_HYSTERESIS,
)

_HOLD = {PRESET_OFF, PRESET_FROST_PROTECTION}


def hysteresis_for(preset: str | None, comfort_hyst: float | None = None) -> float:
    """Hystérésis du preset ; la valeur réglable s'applique aux presets Confort."""
    preset = preset or PRESET_COMFORT
    if comfort_hyst is not None and preset in (PRESET_COMFORT, PRESET_COMFORT_M1, PRESET_COMFORT_M2):
        return float(comfort_hyst)
    return HYSTERESIS.get(preset, 0.3)


def should_heat(
    current: float | None,
    target: float | None,
    preset: str | None,
    heating: bool,
    comfort_hyst: float | None = None,
) -> bool:
    if current is None or target is None:
        return False
    hyst = hysteresis_for(preset, comfort_hyst)
    if current <= target - hyst:
        return True
    if current >= target:
        return False
    return heating


HEATING_ORDERS = {PRESET_COMFORT, PRESET_COMFORT_M1, PRESET_COMFORT_M2}


def order_heats(order: str | None) -> bool:
    """Vrai si l'ordre fil pilote fait chauffer le radiateur (Confort, -1, -2)."""
    return order in HEATING_ORDERS


def vacation_guard_order(
    current: float | None,
    has_sensor: bool,
    last: str | None = None,
    floor: float = VACATION_FROST_FLOOR,
    hyst: float = VACATION_FROST_HYSTERESIS,
) -> str:
    """Garde-fou hors-gel en mode Vacances (Arrêt avec protection 7 °C, hystérésis 1 °C).

    - Sonde configurée mais indisponible : Hors-gel par sécurité.
    - Sans sonde : Arrêt.
    - Sous floor (< 7 °C) : Hors-gel.
    - Au-dessus de floor + hyst (>= 8 °C) : Arrêt.
    - Entre les deux : on garde le dernier ordre (mémoire anti-battement).
    """
    if has_sensor and current is None:
        return PRESET_FROST_PROTECTION
    if current is None:
        return PRESET_OFF
    if current < floor:
        return PRESET_FROST_PROTECTION
    if current >= floor + hyst:
        return PRESET_OFF
    return PRESET_FROST_PROTECTION if last == PRESET_FROST_PROTECTION else PRESET_OFF


def regulate_preset(
    base: str,
    current: float | None,
    target: float | None,
    last: str | None = None,
    above: str = PRESET_OFF,
    comfort_hyst: float | None = None,
    regulate_eco: bool = True,
) -> str:
    """Adapte l'ordre fil pilote à l'écart consigne / pièce.

    - au-dessus de la consigne : Arrêt (ou Hors-gel) ;
    - sous consigne - hystérésis : l'ordre de base, jamais plus chaud que lui ;
    - entre les deux : on garde le dernier ordre envoyé (hystérésis avec mémoire) ;
    - Eco : régulé sur sa propre consigne (Eco / Arrêt) si regulate_eco est actif,
      sans jamais remonter en Confort ; envoyé tel quel si regulate_eco est désactivé.
    """
    if base in _HOLD:
        return base
    if base == PRESET_ECO:
        if not regulate_eco:
            return base
    elif base not in HEATING_ORDERS:
        return base
    if above not in (PRESET_FROST_PROTECTION, PRESET_OFF):
        # Ancien réglage « Eco » migré : au-dessus de la consigne = Arrêt.
        above = PRESET_OFF
    if current is None or not isinstance(target, (int, float)) or target <= 0:
        # Pas de température ou de consigne valide : jamais Confort ni Eco actif (sécurité).
        return above
    hyst = hysteresis_for(base, comfort_hyst)
    if current >= target:
        return above
    if current <= target - hyst:
        return base
    if last == above:
        return above
    return base
