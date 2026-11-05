"""Exercise real HA config flows, entity platform, HTTP, reload and removal."""
from datetime import timedelta
from unittest.mock import AsyncMock, patch
from urllib.parse import urlsplit
import pytest
from icalendar import Calendar
from homeassistant import config_entries
from homeassistant.core import SupportsResponse
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry
from custom_components.weather_calendar.const import DEFAULTS, CONF_FEED_TOKEN
from custom_components.weather_calendar.text import validate_template

@pytest.fixture
async def source(hass):
    from homeassistant.setup import async_setup_component
    assert await async_setup_component(hass, "weather", {})
    hass.states.async_set("weather.sample", "cloudy", {"supported_features": 1, "temperature_unit": "°C", "precipitation_unit": "mm", "wind_speed_unit": "km/h"})
    today = dt_util.now().date()
    data = [{"datetime": (today + timedelta(days=n)).isoformat() + "T00:00:00+00:00", "condition": "cloudy", "temperature": 20 + n, "templow": 10, "precipitation": 1.2} for n in range(3)]
    async def forecasts(call):
        return {entity: {"forecast": data} for entity in ([call.data["entity_id"]] if isinstance(call.data["entity_id"], str) else call.data["entity_id"])}
    hass.services.async_register("weather", "get_forecasts", forecasts, supports_response=SupportsResponse.ONLY)
    return data

def values(**kw):
    return {**DEFAULTS, "weather_entity": "weather.sample", "location": "Sample City", **kw}

async def setup(hass, **kw):
    entry = MockConfigEntry(domain="weather_calendar", title="Weather Calendar", data=values(**kw), version=1)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry

async def test_real_user_and_options_flow(hass, source):
    result = await hass.config_entries.flow.async_init("weather_calendar", context={"source": config_entries.SOURCE_USER})
    assert result["type"] == "form"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], values(weather_entity="weather.missing"))
    assert result["errors"] == {"weather_entity": "daily_forecast_required"}
    result = await hass.config_entries.flow.async_configure(result["flow_id"], values(title_template="{high.__class__}"))
    assert result["errors"] == {"base": "invalid_template"}
    with patch("custom_components.weather_calendar.async_setup_entry", return_value=True):
        result = await hass.config_entries.flow.async_configure(result["flow_id"], values(title_template="{location}: {icon} {high}{unit}"))
        assert result["type"] == "create_entry"
        entry = result["result"]
        await hass.async_block_till_done()
    flow = await hass.config_entries.options.async_init(entry.entry_id)
    assert flow["type"] == "form"
    with patch("custom_components.weather_calendar.async_options_updated", new=AsyncMock()):
        result = await hass.config_entries.options.async_configure(flow["flow_id"], values(description_template="{date}\n{details}"))
        assert result["type"] == "create_entry"
        assert entry.options["description_template"] == "{date}\n{details}"

async def test_native_and_subscribable_ics_reload_disable_uninstall(hass, source, hass_client, hass_client_no_auth):
    entry = await setup(hass, public_feed=True, show_sun=False, title_template="{location}: {icon} {high}{unit}/{low}{unit}", description_template="Forecast for {date}\n{details}")
    state = hass.states.get("calendar.weather_calendar")
    assert state.state == "on"
    client = await hass_client()
    path = f"/api/weather_calendar/{entry.data[CONF_FEED_TOKEN]}.ics"
    assert "subscription_path" not in state.attributes
    anonymous = await hass_client_no_auth()
    response = await anonymous.get(path)
    assert response.status == 200
    ics = Calendar.from_ical(await response.text())
    events = ics.walk("VEVENT")
    assert len(events) == 3  # Never invent the requested remaining horizon.
    assert str(events[0]["SUMMARY"]) == "Sample City: ☁️ 20°/10°"
    assert "Forecast for" in str(events[0]["DESCRIPTION"])
    native = await client.get("/api/calendars/calendar.weather_calendar", params={"start": dt_util.start_of_local_day().isoformat(), "end": (dt_util.start_of_local_day()+timedelta(days=7)).isoformat()})
    assert native.status == 200
    native_events = await native.json()
    assert native_events[0]["summary"] == str(events[0]["SUMMARY"])
    uid = str(events[0]["UID"])
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert f"/api/weather_calendar/{entry.data[CONF_FEED_TOKEN]}.ics" == path
    response = await client.get(path)
    assert str(Calendar.from_ical(await response.text()).walk("VEVENT")[0]["UID"]) == uid
    hass.config_entries.async_update_entry(entry, options={"public_feed": False})
    await hass.async_block_till_done()
    assert (await client.get(path)).status == 404
    assert (await client.get("/api/weather_calendar/nonexistent.ics")).status == 404
    await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()
    assert (await client.get(path)).status == 404
    assert hass.states.get("calendar.weather_calendar") is None

async def test_provider_switch_units_and_bundled_upgrade(hass, source):
    entry = await setup(hass, show_sun=False)
    identity = entry.entry_id
    hass.states.async_set("weather.second", "sunny", {"supported_features":1,"temperature_unit":"°F", "precipitation_unit":"in"})
    # Saved version-1 bundled entries lack templates; defaults preserve identity.
    hass.config_entries.async_update_entry(entry, options={"weather_entity":"weather.second", "temperature_unit":"°C", "temperature_order":"low_high", "show_units":True})
    await hass.async_block_till_done()
    state = hass.states.get("calendar.weather_calendar")
    assert entry.entry_id == identity
    assert state.attributes["weather_entity"] == "weather.second"
    assert state.attributes["message"] == "☁️ -12°C/-7°C"

async def test_failure_and_stale_data_never_served_as_fresh(hass, source, hass_client):
    entry = await setup(hass, public_feed=True, show_sun=False)
    coordinator = hass.data["weather_calendar"][entry.entry_id]
    coordinator.updated -= timedelta(hours=3)
    hass.states.async_set("weather.sample", "unavailable")
    client = await hass_client()
    response = await client.get(f"/api/weather_calendar/{entry.data[CONF_FEED_TOKEN]}.ics")
    assert response.status == 503
    assert response.headers["Retry-After"] == "300"
    assert not coordinator.fresh
    assert not hass.states.get("calendar.weather_calendar").state == "on"

@pytest.mark.parametrize("text", ["{high.__class__}", "{high[0]}", "{high!r}", "{high:>100000000}", "{unknown}", "{", "x"*2001])
def test_templates_reject_expressions(text):
    with pytest.raises(ValueError):
        validate_template(text)


async def test_new_entry_feed_flow_and_non_disclosure(hass, source):
    flow = await hass.config_entries.flow.async_init("weather_calendar", context={"source": config_entries.SOURCE_USER})
    with patch("custom_components.weather_calendar.config_flow.secrets.token_urlsafe", return_value="synthetic-feed-token") as generate:
        result = await hass.config_entries.flow.async_configure(flow["flow_id"], values(public_feed=True, show_sun=False))
    generate.assert_called_once_with(32)
    assert result["step_id"] == "subscription"
    assert result["description_placeholders"]["subscription_url"].endswith("/api/weather_calendar/synthetic-feed-token.ics")
    assert not hass.config_entries.async_entries("weather_calendar")
    result = await hass.config_entries.flow.async_configure(flow["flow_id"], {})
    await hass.async_block_till_done()
    entry = result["result"]
    assert entry.data[CONF_FEED_TOKEN] == "synthetic-feed-token"
    assert entry.minor_version == 2
    assert CONF_FEED_TOKEN not in entry.options
    state = hass.states.get("calendar.weather_calendar")
    assert "synthetic-feed-token" not in str(state.attributes)
    assert "subscription_path" not in state.attributes


@pytest.mark.parametrize("public_feed", [True, False])
async def test_legacy_migration_preserves_identity_options_and_token(hass, source, hass_client_no_auth, public_feed):
    entry = MockConfigEntry(domain="weather_calendar", title="Legacy", data=values(public_feed=public_feed, show_sun=False),
                            options={"days": 2, "location": "Example City"}, version=1, minor_version=1)
    entry.add_to_hass(hass)
    original_data, original_options, identity = dict(entry.data), dict(entry.options), entry.entry_id
    with patch("custom_components.weather_calendar.secrets.token_urlsafe", return_value="synthetic-migrated-token") as generate:
        assert await hass.config_entries.async_setup(identity)
        await hass.async_block_till_done()
    generate.assert_called_once_with(32)
    assert entry.version == 1 and entry.minor_version == 2
    assert entry.entry_id == identity
    assert entry.data == {**original_data, CONF_FEED_TOKEN: "synthetic-migrated-token"}
    assert entry.options == original_options
    client = await hass_client_no_auth()
    assert (await client.get(f"/api/weather_calendar/{identity}.ics")).status == 404
    assert (await client.get("/api/weather_calendar/synthetic-migrated-token.ics")).status == (200 if public_feed else 404)
    assert await hass.config_entries.async_reload(identity)
    await hass.async_block_till_done()
    assert entry.data[CONF_FEED_TOKEN] == "synthetic-migrated-token"


async def test_rotation_revokes_before_reload_and_cancellation_preserves_token(hass, source, hass_client_no_auth):
    entry = await setup(hass, public_feed=True, show_sun=False)
    old_token = entry.data[CONF_FEED_TOKEN]
    client = await hass_client_no_auth()
    old_path = f"/api/weather_calendar/{old_token}.ics"
    assert (await client.get(old_path)).status == 200
    flow = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(flow["flow_id"], values(public_feed=True, show_sun=False, rotate_feed_token=True))
    assert result["step_id"] == "subscription"
    assert entry.data[CONF_FEED_TOKEN] == old_token
    hass.config_entries.options.async_abort(flow["flow_id"])
    assert (await client.get(old_path)).status == 200
    flow = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(flow["flow_id"], values(public_feed=True, show_sun=False, rotate_feed_token=True))
    new_url = urlsplit(result["description_placeholders"]["subscription_url"]).path
    # A delayed reload must not preserve the old capability.
    with patch.object(hass.config_entries, "async_reload", new=AsyncMock(return_value=True)):
        await hass.config_entries.options.async_configure(flow["flow_id"], {})
        await hass.async_block_till_done()
        assert entry.data[CONF_FEED_TOKEN] != old_token
        assert (await client.get(old_path)).status == 404
        assert (await client.get(new_url)).status == 200
    assert "rotate_feed_token" not in entry.options
    assert CONF_FEED_TOKEN not in entry.options
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert (await client.get(new_url)).status == 200


async def test_invalid_disabled_unicode_and_cross_entry_tokens(hass, source, hass_client_no_auth):
    entry = await setup(hass, public_feed=True, show_sun=False)
    client = await hass_client_no_auth()
    path = f"/api/weather_calendar/{entry.data[CONF_FEED_TOKEN]}.ics"
    with patch("custom_components.weather_calendar.hmac.compare_digest", wraps=__import__("hmac").compare_digest) as compare:
        wrong = await client.get("/api/weather_calendar/wrong.ics")
        assert compare.called
    assert wrong.status == 404
    assert (await client.get("/api/weather_calendar/é.ics")).status == 404
    assert (await client.get(f"/api/weather_calendar/{entry.entry_id}.ics")).status == 404
    second = await setup(hass, public_feed=False, show_sun=False)
    assert second.data[CONF_FEED_TOKEN] != entry.data[CONF_FEED_TOKEN]
    disabled = await client.get(f"/api/weather_calendar/{second.data[CONF_FEED_TOKEN]}.ics")
    assert disabled.status == wrong.status
    assert await disabled.text() == await wrong.text()
    assert (await client.get(path)).status == 200
    # Persisted disable is authoritative even while the old coordinator is loaded.
    with patch.object(hass.config_entries, "async_reload", new=AsyncMock(return_value=True)):
        hass.config_entries.async_update_entry(entry, options={"public_feed": False})
        await hass.async_block_till_done()
        disabled = await client.get(path)
        assert disabled.status == 404
        assert await disabled.text() == await wrong.text()


async def test_diagnostics_do_not_disclose_token_or_subscription(hass, source):
    from custom_components.weather_calendar.diagnostics import async_get_config_entry_diagnostics
    entry = await setup(hass, public_feed=True, show_sun=False)
    diagnostics = await async_get_config_entry_diagnostics(hass, entry)
    assert diagnostics == {"version": 1, "minor_version": 2, "public_feed": True, "forecast_fresh": True}
    assert entry.data[CONF_FEED_TOKEN] not in str(diagnostics)
    assert entry.entry_id not in str(diagnostics)
    assert "/api/weather_calendar/" not in str(diagnostics)


async def test_options_rotation_reload_reenable_and_stable_url(hass, source, hass_client_no_auth):
    entry = await setup(hass, public_feed=True, show_sun=False)
    client = await hass_client_no_auth()
    original_token = entry.data[CONF_FEED_TOKEN]
    original_path = f"/api/weather_calendar/{original_token}.ics"
    original_ics = Calendar.from_ical(await (await client.get(original_path)).text())
    original_uid = str(original_ics.walk("VEVENT")[0]["UID"])
    for rotate in (False, True):
        flow = await hass.config_entries.options.async_init(entry.entry_id)
        form = await hass.config_entries.options.async_configure(flow["flow_id"], values(public_feed=True, show_sun=False, rotate_feed_token=rotate))
        path = urlsplit(form["description_placeholders"]["subscription_url"]).path
        await hass.config_entries.options.async_configure(flow["flow_id"], {})
        await hass.async_block_till_done()
        response = await client.get(path)
        assert response.status == 200
        assert response.headers["Cache-Control"] == "no-store"
        payload = await response.text()
        assert entry.data[CONF_FEED_TOKEN] not in payload
        assert str(Calendar.from_ical(payload).walk("VEVENT")[0]["UID"]) == original_uid
        assert (entry.data[CONF_FEED_TOKEN] != original_token) == rotate
    assert (await client.get(original_path)).status == 404
    # Rotation also works while disabled; re-enable retains the replacement.
    flow = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(flow["flow_id"], values(public_feed=False, show_sun=False, rotate_feed_token=True))
    assert result["type"] == "create_entry"
    await hass.async_block_till_done()
    assert (await client.get(path)).status == 404
    token = entry.data[CONF_FEED_TOKEN]
    assert (await client.get(f"/api/weather_calendar/{token}.ics")).status == 404
    flow = await hass.config_entries.options.async_init(entry.entry_id)
    form = await hass.config_entries.options.async_configure(flow["flow_id"], values(public_feed=True, show_sun=False))
    await hass.config_entries.options.async_configure(flow["flow_id"], {})
    await hass.async_block_till_done()
    assert entry.data[CONF_FEED_TOKEN] == token
    assert (await client.get(f"/api/weather_calendar/{token}.ics")).status == 200
