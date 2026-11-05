"""Weather Calendar constants."""
DOMAIN = "weather_calendar"
CONF_FEED_TOKEN = "feed_token"
DEFAULTS = {
    "name": "Weather Calendar", "weather_entity": "",
    "location": "", "days": 7, "temperature_unit": "source",
    "temperature_order": "high_low", "show_units": False,
    "dashboard_details": False,
    "title_template": "", "description_template": "",
    "show_details": True, "show_sun": True, "public_feed": False,
}
