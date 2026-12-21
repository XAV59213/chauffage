"""Enregistre la carte Lovelace et le panneau latéral « Chauffage » livrés avec l'intégration."""
from __future__ import annotations

import hashlib
import logging
from pathlib import Path

from homeassistant.components import frontend, panel_custom
from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import StaticPathConfig  # type: ignore[attr-defined]  # réexport HA non déclaré
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from ..building import default_central
from ..const import (
    CARD_FILENAME,
    CARD_URL_BASE,
    CENTRAL,
    CONF_PANEL_ADMIN_ONLY,
    CONF_PANEL_ENABLED,
    CONF_PANEL_TITLE,
    DEFAULT_PANEL_ADMIN_ONLY,
    DEFAULT_PANEL_ENABLED,
    DEFAULT_PANEL_TITLE,
    DOMAIN,
    NO_OPTIONS,
    PANEL_COMPONENT_NAME,
    PANEL_FILENAME,
    PANEL_ICON,
    PANEL_URL_PATH,
    VERSION,
)

_LOGGER = logging.getLogger(__name__)


async def _ensure_static_path(hass: HomeAssistant) -> None:
    domain_data = hass.data.setdefault(DOMAIN, {})
    if domain_data.get("_static_registered") or getattr(hass, "http", None) is None:
        return
    try:
        await hass.http.async_register_static_paths(
            [StaticPathConfig(CARD_URL_BASE, str(Path(__file__).parent), False)]
        )
    except RuntimeError:
        _LOGGER.debug("Chemin statique déjà enregistré : %s", CARD_URL_BASE)
    domain_data["_static_registered"] = True


async def _asset_version(hass: HomeAssistant, filename: str) -> str:
    """« 3.2.2-1a2b3c4d » : version de l'intégration + empreinte du JS livré."""
    path = Path(__file__).parent / filename
    try:
        content = await hass.async_add_executor_job(path.read_bytes)
    except OSError:
        return VERSION
    return f"{VERSION}-{hashlib.sha256(content).hexdigest()[:8]}"


async def card_version(hass: HomeAssistant) -> str:
    """Version + empreinte de la carte Lovelace."""
    return await _asset_version(hass, CARD_FILENAME)


async def panel_version(hass: HomeAssistant) -> str:
    """Version + empreinte du panneau latéral."""
    return await _asset_version(hass, PANEL_FILENAME)


async def async_register_card(hass: HomeAssistant) -> None:
    """Sert le JS depuis le paquet de l'intégration et le charge dans le frontend."""
    await _ensure_static_path(hass)
    add_extra_js_url(hass, f"{CARD_URL_BASE}/{CARD_FILENAME}?v={await card_version(hass)}")


def async_unregister_panel(hass: HomeAssistant) -> None:
    """Retire le panneau latéral s'il a été enregistré par cette intégration."""
    domain_data = hass.data.setdefault(DOMAIN, {})
    if not domain_data.get("_panel_registered"):
        return
    frontend.async_remove_panel(hass, PANEL_URL_PATH)
    domain_data["_panel_registered"] = False
    domain_data.pop("_panel_config", None)


async def async_register_panel(
    hass: HomeAssistant,
    *,
    enabled: bool = DEFAULT_PANEL_ENABLED,
    title: str = DEFAULT_PANEL_TITLE,
    require_admin: bool = DEFAULT_PANEL_ADMIN_ONLY,
) -> bool:
    """Enregistre ou retire le panneau latéral « Chauffage » selon les options."""
    if not enabled:
        async_unregister_panel(hass)
        return False
    if getattr(hass, "http", None) is None:
        return False
    await _ensure_static_path(hass)
    clean_title = str(title or DEFAULT_PANEL_TITLE).strip() or DEFAULT_PANEL_TITLE
    ver = await panel_version(hass)
    desired = (clean_title, bool(require_admin), ver)
    domain_data = hass.data.setdefault(DOMAIN, {})
    if domain_data.get("_panel_registered"):
        if domain_data.get("_panel_config") == desired:
            return True
        frontend.async_remove_panel(hass, PANEL_URL_PATH)
        domain_data["_panel_registered"] = False
    try:
        await panel_custom.async_register_panel(
            hass,
            webcomponent_name=PANEL_COMPONENT_NAME,
            frontend_url_path=PANEL_URL_PATH,
            sidebar_title=clean_title,
            sidebar_icon=PANEL_ICON,
            module_url=f"{CARD_URL_BASE}/{PANEL_FILENAME}?v={ver}",
            require_admin=bool(require_admin),
            embed_iframe=False,
            config={},
        )
    except ValueError:
        _LOGGER.warning("Impossible d'enregistrer le panneau latéral /%s", PANEL_URL_PATH)
        return False
    domain_data["_panel_registered"] = True
    domain_data["_panel_config"] = desired
    return True


async def async_sync_panel(
    hass: HomeAssistant,
    *,
    excluding_entry_id: str | None = None,
    including_entry: ConfigEntry | None = None,
) -> None:
    """Synchronise le panneau latéral avec le thermostat central principal chargé.

    `including_entry` : entrée en cours de setup, pas encore renvoyée par
    `async_loaded_entries` (sinon le panneau serait retiré au démarrage).
    """
    loaded = list(hass.config_entries.async_loaded_entries(DOMAIN))
    if including_entry is not None and all(e.entry_id != including_entry.entry_id for e in loaded):
        loaded.append(including_entry)
    loaded_centrals = [
        e for e in loaded
        if e.data.get("type") == CENTRAL and e.entry_id != excluding_entry_id
    ]
    if not loaded_centrals:
        async_unregister_panel(hass)
        return
    primary = default_central(hass)
    entry = primary if primary in loaded_centrals else loaded_centrals[0]
    opts = entry.options or NO_OPTIONS
    enabled = bool(opts.get(CONF_PANEL_ENABLED, entry.data.get(CONF_PANEL_ENABLED, DEFAULT_PANEL_ENABLED)))
    title = str(opts.get(CONF_PANEL_TITLE, entry.data.get(CONF_PANEL_TITLE, DEFAULT_PANEL_TITLE)))
    admin_only = bool(opts.get(CONF_PANEL_ADMIN_ONLY, entry.data.get(CONF_PANEL_ADMIN_ONLY, DEFAULT_PANEL_ADMIN_ONLY)))
    await async_register_panel(hass, enabled=enabled, title=title, require_admin=admin_only)
