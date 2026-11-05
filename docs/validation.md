# Release 1.5.0 validation

Validated November 4, 2026 with Python 3.14.4 and Home Assistant 2026.10.4, using the pinned test requirements and synthetic fixtures. No household instance, credentials or subscription URLs were used.

| Path | Evidence |
| --- | --- |
| HA integration suite | 18 passing cases: real config/options flows, native calendar and anonymous ICS, reload/removal/staleness, new token generation, enabled/disabled legacy migration, entry-ID rejection, independent entries, invalid/Unicode tokens and identical disabled/invalid 404 bodies |
| Rotation lifecycle | Preview then cancel preserves the old URL; save revokes it even with reload delayed; normal reload keeps the new URL; rotate while disabled then re-enable preserves the replacement; event UIDs stay stable |
| Non-disclosure | Tokens and subscription paths absent from entity attributes; explicit allowlisted diagnostics exclude entry data, IDs and URLs; ICS does not contain its feed token |
| Formatter/coordinator | 10 formatter tests and 5 coordinator tests pass, including local midnight, source/supplement failures, DST, units and independent ICS parsing |
| Migration | Version 1 minor 1 becomes minor 2 with a dedicated token; saved data/options and entry identity remain intact. Old entry-ID URLs intentionally return 404; users must replace external subscriptions |
| Publishing gate | Official hassfest and HACS CI without validation ignores must pass on the release commit before publication |

The automated HA suite exercises actual HA flow and HTTP infrastructure with mocked forecast providers. This release has not repeated the manual real-provider/browser smoke test below. Apple, Google and Outlook background refresh, a real HACS installation of 1.5.0 and production adoption have not been verified here. Token rotation cannot erase existing client copies. Protect HA config-entry storage and backups.

## Previous release: 1.4.0

Validated October 27, 2026. The isolated environment uses a sample London location, no household data and a localhost-only server. Screenshot: actual Home Assistant calendar event, not a mockup.

| Path | Evidence |
| --- | --- |
| Clean manual install | Copied the integration into an empty HA 2026.10.4 config, started HA, added provider/config entries through HA APIs |
| Real providers | Official HA Met.no (six available daily dates) and Open-Meteo (seven), actual network forecast requests and native calendars; provider horizons preserved |
| UI | Opened actual config/options form; saved multiline customized description through UI; reopened native event and read back customized text |
| Restart | Stopped/restarted the isolated HA process; entries, entities, feed paths and options reloaded |
| Automated HA suite | 11 cases covering real config/options flows, unsupported sources, template rejection, provider switch, units, bundled version-1 entries, native calendar vs independently parsed anonymous ICS, stable URLs/UIDs, reload, disable, missing IDs, removal and stale/source failures |
| Formatter/coordinator | 15 cases: provider date labels, DST exclusive all-day ends, units, missing/nonfinite data, duplicate dates, stable UIDs, ICS escaping/folding, complete local-day means, supplement failures, local-today fallback validation and UTC/local midnight refresh |
| Publishing | Official hassfest and HACS CI without validation ignores; Linux and macOS test runs |

Actual calendar-client background refresh is controlled by each client. No claim is made that Google, Apple or Outlook refreshed cached content during these tests. Fixed-clock tests cover DST/midnight; the system clock was not changed and the test did not wait for future transitions. The real-provider sample is evidence for those current provider responses, not a guarantee for every HA weather provider.

HACS release installation and the production bundled-to-release upgrade are verified separately by the installation owner; preserve config-entry and entity identity and compare external ICS before and after. No physical devices need to change for this integration.
