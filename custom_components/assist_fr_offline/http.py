"""Téléchargement du journal des phrases ratées, par un lien temporaire donné dans les options."""
from __future__ import annotations

from datetime import timedelta
from http import HTTPStatus
import json

from aiohttp import web

from homeassistant.components.http import KEY_HASS, KEY_HASS_USER, HomeAssistantView
from homeassistant.components.http.auth import async_sign_path
from homeassistant.core import HomeAssistant, callback
from homeassistant.loader import async_get_integration
from homeassistant.util import dt as dt_util

from .const import DOMAIN
from .missed import MissedLog

URL = f"/api/{DOMAIN}/missed_phrases"
LINK_LIFETIME = timedelta(minutes=10)


@callback
def async_download_link(hass: HomeAssistant) -> str:
    """Lien signé : il marche dans un nouvel onglet, sans se reconnecter, et ne vaut que dix minutes."""
    return async_sign_path(hass, URL, LINK_LIFETIME)


class MissedPhrasesView(HomeAssistantView):
    """Rend le journal dans un fichier, aux administrateurs seulement."""

    url = URL
    name = f"api:{DOMAIN}:missed_phrases"

    async def get(self, request: web.Request) -> web.Response:
        if not request[KEY_HASS_USER].is_admin:
            return self.json_message("Réservé aux administrateurs", HTTPStatus.FORBIDDEN)
        hass = request.app[KEY_HASS]
        phrases = await MissedLog(hass).async_list()
        integration = await async_get_integration(hass, DOMAIN)
        name = f"phrases_ratees_{dt_util.now():%Y-%m-%d_%H-%M}.json"
        return web.Response(
            body=json.dumps({"version": str(integration.version), "count": len(phrases), "phrases": phrases}, ensure_ascii=False, indent=2),
            content_type="application/json",
            charset="utf-8",
            headers={"Content-Disposition": f'attachment; filename="{name}"', "Cache-Control": "no-store"},
        )
