# Changelog

## Unreleased
- [#55](https://github.com/PilotsTradeNetwork/PTN-Library/pull/55) `ErrorHandler`: log tracebacks, unwrap invoke errors, reply to unhandled text command errors, work in DMs/forums/voice channels (IndorilReborn)
- [#53](https://github.com/PilotsTradeNetwork/PTN-Library/pull/53) Add `RunningTasks` cog, `long_running` and `track_task`; `WrappedBot` now loads library cogs (`Logger`, `RunningTasks`) automatically (Conshmea)
- [#52](https://github.com/PilotsTradeNetwork/PTN-Library/pull/52) `GetOrFetch`: add `channel_type` argument to `channel()`, log through the library logger (Conshmea)
- [#54](https://github.com/PilotsTradeNetwork/PTN-Library/pull/54) **Breaking:** require Python >=3.12 and discord.py >=2.6 (Conshmea)
- [#48](https://github.com/PilotsTradeNetwork/PTN-Library/pull/48) Fix `get_logger` typing (Conshmea)
- [#51](https://github.com/PilotsTradeNetwork/PTN-Library/pull/51) Add roomba constants (affiliate trade channels, trade discussion, Contractor role) (Conshmea)
- [3da363b](https://github.com/PilotsTradeNetwork/PTN-Library/commit/3da363b) Add README and AGENTS.md (IndorilReborn)

## 1.2.2 - 2026-07-01
- [6f23f79](https://github.com/PilotsTradeNetwork/PTN-Library/commit/6f23f79) Use new prod IDs for the Booze Cruise wine carrier channels (IndorilReborn)
- [#49](https://github.com/PilotsTradeNetwork/PTN-Library/pull/49) Coerce string settings to their declared types, fix error on logs without a `logger_name` (IndorilReborn)
- [#47](https://github.com/PilotsTradeNetwork/PTN-Library/pull/47) Suppress mentions when broadcasting pagination (Eccleria)

## 1.2.1 - 2026-05-01
- [#46](https://github.com/PilotsTradeNetwork/PTN-Library/pull/46) Fix pagination page navigation (Conshmea)

## 1.2.0 - 2026-04-24
- [#43](https://github.com/PilotsTradeNetwork/PTN-Library/pull/43) Pagination fixes, allow passing new content to `refresh_page` (Conshmea)
- [#45](https://github.com/PilotsTradeNetwork/PTN-Library/pull/45) Add `BotSettings`, TOML-backed bot settings (IndorilReborn)

## 1.1.2 - 2026-04-15
- [#44](https://github.com/PilotsTradeNetwork/PTN-Library/pull/44) Add spyplane constants (faction channels, Faction Scout role, emojis) (IndorilReborn)

## 1.1.1 - 2026-03-20
- [#42](https://github.com/PilotsTradeNetwork/PTN-Library/pull/42) Add Community Team category (`CAT_CT`) and use it in `Checks` (Eccleria)

## 1.1.0 - 2026-02-27
- [#39](https://github.com/PilotsTradeNetwork/PTN-Library/pull/39) Add `CruiseSystemState` enum (axleantilles)
- [#36](https://github.com/PilotsTradeNetwork/PTN-Library/pull/36) Add `Checks`, `ErrorHandler`, `WrappedBot` and custom error classes (axleantilles)
- [#37](https://github.com/PilotsTradeNetwork/PTN-Library/pull/37) Ignore ruff star import errors in `global_constants` (axleantilles)
- [#33](https://github.com/PilotsTradeNetwork/PTN-Library/pull/33) Fix dev WCO announcements and MAB training channel IDs (axleantilles)

## 1.0.0 - 2026-02-16
- [#30](https://github.com/PilotsTradeNetwork/PTN-Library/pull/30) **Breaking:** default data directory moved from `<cwd>/data` to `<cwd>/ptn/data` (axleantilles)
- [#26](https://github.com/PilotsTradeNetwork/PTN-Library/pull/26) Add PTNRPPHTMS role (Conshmea)
- [#27](https://github.com/PilotsTradeNetwork/PTN-Library/pull/27) Add Sommelier boardroom and Connoisseur coordination channels (Conshmea)

## 0.3.0 - 2026-02-07
- [#25](https://github.com/PilotsTradeNetwork/PTN-Library/pull/25) Add `PaginationView` (Conshmea)

## 0.2.8 - 2026-02-06
- [#24](https://github.com/PilotsTradeNetwork/PTN-Library/pull/24) Fix logger failure on import, add `GetOrFetch.user` and `EMOJI_UPVOTE` (axleantilles)
- [#23](https://github.com/PilotsTradeNetwork/PTN-Library/pull/23) Fix prod `CHANNEL_DEV_STEVE_BOT` ID (axleantilles)

## 0.2.7 - 2026-01-28
- [#22](https://github.com/PilotsTradeNetwork/PTN-Library/pull/22) Type role lists and logger, default log level to `INFO` when `PTN_LOG_LEVEL` is unset (Conshmea)

## 0.2.6 - 2026-01-25
- [#21](https://github.com/PilotsTradeNetwork/PTN-Library/pull/21) Fix dev Dread Pirate Steve channel ID (axleantilles)

## 0.2.5 - 2025-12-12
- [#19](https://github.com/PilotsTradeNetwork/PTN-Library/pull/19) Derive package version from git tags (axleantilles)

## 0.2.4 - 2025-12-11
- [#17](https://github.com/PilotsTradeNetwork/PTN-Library/pull/17) Fix `CHANNEL_BC_WINE_STATUS` name, default data directory to `<cwd>/data` (axleantilles)

## 0.2.3 - 2025-12-10
- [#15](https://github.com/PilotsTradeNetwork/PTN-Library/pull/15) Filter logger autocomplete before truncating to 25 options (IndorilReborn)

## 0.2.2 - 2025-12-10
- [#14](https://github.com/PilotsTradeNetwork/PTN-Library/pull/14) Add custom logger registry for setting log levels (IndorilReborn)

## 0.2.1 - 2025-12-07
- [#13](https://github.com/PilotsTradeNetwork/PTN-Library/pull/13) Fix setting the global log level (Conshmea)

## 0.2.0 - 2025-12-07
- [#11](https://github.com/PilotsTradeNetwork/PTN-Library/pull/11) Fix setuptools not finding submodules (axleantilles)
- [#10](https://github.com/PilotsTradeNetwork/PTN-Library/pull/10) Fix loguru dependency (axleantilles)
- [#7](https://github.com/PilotsTradeNetwork/PTN-Library/pull/7) Add loguru-based logger (axleantilles)
- [#9](https://github.com/PilotsTradeNetwork/PTN-Library/pull/9) Add MissionAlertBot constants (axleantilles)
- [#4](https://github.com/PilotsTradeNetwork/PTN-Library/pull/4) Add global constants with dev/prod split (axleantilles)

## 0.1.0 - 2025-11-13
- [43021bd](https://github.com/PilotsTradeNetwork/PTN-Library/commit/43021bd) Relax discord.py dependency (IndorilReborn)
- [#1](https://github.com/PilotsTradeNetwork/PTN-Library/pull/1) Initial package with `GetOrFetch` (IndorilReborn)
