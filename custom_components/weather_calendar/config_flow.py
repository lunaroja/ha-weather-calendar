"""UI configuration for a weather calendar without new provider credentials."""
import secrets
import voluptuous as vol
from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.helpers import selector
from .const import DEFAULTS, DOMAIN, CONF_FEED_TOKEN
from homeassistant.helpers.network import get_url, NoURLAvailableError
from .text import validate_template


def schema(values):
    fields = {
        vol.Required("name", default=values["name"]): str,
        vol.Required("weather_entity", default=values["weather_entity"]): selector.EntitySelector(selector.EntitySelectorConfig(domain="weather")),
        vol.Required("location", default=values["location"]): str,
        vol.Required("days", default=values["days"]): vol.All(vol.Coerce(int), vol.Range(min=1, max=16)),
        vol.Required("temperature_unit", default=values["temperature_unit"]): vol.In(["source", "°F", "°C"]),
        vol.Required("temperature_order", default=values["temperature_order"]): vol.In(["low_high", "high_low"]),
        vol.Optional("title_template", default=values["title_template"]): str,
        vol.Optional("description_template", default=values["description_template"]): selector.TextSelector(selector.TextSelectorConfig(multiline=True)),
        **{vol.Required(key, default=values[key]): bool for key in ("show_units", "show_details", "show_sun", "dashboard_details", "public_feed")},
    }
    return vol.Schema(fields)


def validate(hass, values):
    try:
        for key in ("title_template", "description_template"):
            validate_template(values.get(key, ""))
    except ValueError:
        return {"base": "invalid_template"}
    state = hass.states.get(values["weather_entity"])
    if not state or not state.entity_id.startswith("weather.") or not int(state.attributes.get("supported_features", 0)) & 1:
        return {"weather_entity": "daily_forecast_required"}
    if not values["name"].strip() or not values["location"].strip():
        return {"base": "empty_name"}
    return {}


class WeatherCalendarConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1
    MINOR_VERSION = 2

    async def async_step_user(self, user_input=None):
        errors = {}
        if user_input is not None:
            errors = validate(self.hass, user_input)
            if not errors:
                self._pending = {**user_input, CONF_FEED_TOKEN: secrets.token_urlsafe(32)}
                if user_input["public_feed"]:
                    return await self.async_step_subscription()
                return self.async_create_entry(title=user_input["name"], data=self._pending)
        return self.async_show_form(step_id="user", data_schema=schema({**DEFAULTS, **(user_input or {})}), errors=errors)

    async def async_step_subscription(self, user_input=None):
        if user_input is not None:
            return self.async_create_entry(title=self._pending["name"], data=self._pending)
        return subscription_form(self, self._pending[CONF_FEED_TOKEN])

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        return WeatherCalendarOptionsFlow()


def subscription_url(hass, token):
    try:
        origin = get_url(hass, prefer_external=True)
    except NoURLAvailableError:
        origin = ""
    return f"{origin}/api/weather_calendar/{token}.ics"


def subscription_form(flow, token):
    return flow.async_show_form(
        step_id="subscription", data_schema=vol.Schema({}),
        description_placeholders={"subscription_url": subscription_url(flow.hass, token)})


class WeatherCalendarOptionsFlow(config_entries.OptionsFlow):
    async def async_step_init(self, user_input=None):
        errors = {}
        if user_input is not None:
            errors = validate(self.hass, user_input)
            if not errors:
                self._rotate = user_input.get("rotate_feed_token", False)
                self._token = (secrets.token_urlsafe(32) if self._rotate
                               else self.config_entry.data[CONF_FEED_TOKEN])
                self._pending = {key: value for key, value in user_input.items() if key in DEFAULTS}
                if user_input["public_feed"]:
                    return await self.async_step_subscription()
                return self._save()
        values = {**DEFAULTS, **self.config_entry.data, **self.config_entry.options, **(user_input or {})}
        fields = dict(schema(values).schema)
        fields[vol.Optional("rotate_feed_token", default=False)] = bool
        return self.async_show_form(step_id="init", data_schema=vol.Schema(fields), errors=errors)

    def _save(self):
        if self._rotate:
            self.hass.config_entries.async_update_entry(
                self.config_entry, data={**self.config_entry.data, CONF_FEED_TOKEN: self._token})
        return self.async_create_entry(title="", data=self._pending)

    async def async_step_subscription(self, user_input=None):
        if user_input is not None:
            return self._save()
        return subscription_form(self, self._token)
