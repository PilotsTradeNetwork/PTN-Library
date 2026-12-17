from typing import Any

from discord import AllowedMentions
from discord.ext.commands import Bot, Cog

from .get_or_fetch import GetOrFetch
from .global_constants import DISCORD_GUILD, _production
from .helpers.checks import Checks
from .helpers.error_handling import ErrorHandler
from .logger.logger import Logger, get_logger
from .running_tasks import RunningTasks

logger = get_logger("ptn_utils.wrapped_bot")

_LIBRARY_COGS: tuple[type[Cog], ...] = (Logger, RunningTasks)


# Added for type hints
class WrappedBot(Bot):
    get_or_fetch: GetOrFetch
    checks: Checks
    error_handler: ErrorHandler

    def __init__(self, **kwargs: Any):
        allowed_mentions = kwargs.pop("allowed_mentions", None)
        if not _production:
            allowed_mentions = allowed_mentions or AllowedMentions.none()
        kwargs["allowed_mentions"] = allowed_mentions

        super().__init__(**kwargs)
        self.get_or_fetch = GetOrFetch(self, DISCORD_GUILD)
        self.checks = Checks(self.get_or_fetch)
        self.error_handler = ErrorHandler(self.get_or_fetch)

        self.tree.on_error = self.error_handler.on_app_command_error
        self.add_listener(self.error_handler.on_text_command_error, "on_command_error")
        self.add_listener(self._check_library_cogs, "on_ready")

    async def setup_hook(self) -> None:
        await super().setup_hook()

        logger.info("Loading library cogs...")
        for cog_cls in _LIBRARY_COGS:
            if self.get_cog(cog_cls.__cog_name__) is not None:
                logger.debug(f"{cog_cls.__cog_name__} already loaded, skipping")
                continue
            await super().add_cog(cog_cls(self))
            logger.info(f"Loaded cog: {cog_cls.__cog_name__}")

    async def add_cog(self, cog: Cog, /, *, override: bool = False, **kwargs: Any) -> None:
        name = cog.__cog_name__
        if type(cog) in _LIBRARY_COGS and not override and self.get_cog(name) is not None:
            logger.warning(f"{name} cog is loaded by WrappedBot automatically, skipping duplicate add_cog")
            return
        await super().add_cog(cog, override=override, **kwargs)

    async def _check_library_cogs(self) -> None:
        missing = [cog_cls.__cog_name__ for cog_cls in _LIBRARY_COGS if self.get_cog(cog_cls.__cog_name__) is None]
        if missing:
            logger.warning(
                f"Library cogs not loaded: {', '.join(missing)}. Did you override setup_hook without calling super()?"
            )
