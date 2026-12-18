from typing import Any

from discord import DiscordException, Embed, HTTPException, Interaction
from discord.abc import Messageable
from discord.app_commands import AppCommandError
from discord.app_commands.errors import CheckFailure as app_CheckFailure
from discord.app_commands.errors import CommandInvokeError as app_CommandInvokeError
from discord.ext.commands import Cog, Context
from discord.ext.commands.errors import CheckFailure as ext_CheckFailure
from discord.ext.commands.errors import CommandInvokeError as ext_CommandInvokeError
from discord.ext.commands.errors import CommandNotFound as ext_CommandNotFound
from discord.ext.commands.errors import HybridCommandError
from discord.ui import Item
from discord.ui import LayoutView as DiscordpyLayoutView
from discord.ui import Modal as DiscordpyModal
from discord.ui import View as DiscordpyView
from discord.ui.view import BaseView

from ptn_utils.classes.error_classes import (
    AsyncioTimeoutError,
    BackgroundError,
    CommandChannelError,
    CommandRoleError,
    CustomError,
    GenericError,
    SilentError,
)
from ptn_utils.get_or_fetch import GetOrFetch
from ptn_utils.global_constants import CHANNEL_BOTSPAM, EMBED_COLOUR_ERROR, EMBED_COLOUR_WARNING
from ptn_utils.logger.logger import get_logger

logger = get_logger("ptn_utils.helpers.ErrorHandler")

# Errors we raise on purpose to show the user a message. Logged without a traceback unless they wrap a cause.
EXPECTED_ERRORS = (CustomError, GenericError, AsyncioTimeoutError, SilentError, BackgroundError)


def unwrap_error(error: BaseException) -> BaseException:
    """discord.py wraps exceptions raised inside commands; return the original so our custom errors are recognised.

    Hybrid commands wrap twice (HybridCommandError -> CommandInvokeError -> original).
    """
    while isinstance(error, (app_CommandInvokeError, ext_CommandInvokeError, HybridCommandError)):
        error = error.original
    return error


def traceback_for(error: BaseException) -> BaseException | None:
    """Return the exception to log a traceback for, or None for plain user-facing errors.

    Expected errors raised on their own (validation messages etc.) and permission/channel check failures are logged
    without a traceback. If an expected error wraps an underlying exception (`raise CustomError(...) from e`), the
    traceback is logged, including the cause.
    """
    if isinstance(error, (app_CheckFailure, ext_CheckFailure)):
        return None
    if isinstance(error, EXPECTED_ERRORS) and error.__cause__ is None:
        return None
    return error


async def send_error_embed(ctx: Interaction | Context[Any], embed: Embed, ephemeral: bool = True) -> None:
    """Reply to an interaction (responding or following up as appropriate) or a text command context."""
    if isinstance(ctx, Interaction):
        if not ctx.response.is_done():
            try:
                await ctx.response.send_message(embed=embed, ephemeral=ephemeral)
                return
            except HTTPException as e:
                # Discord may already consider the interaction acknowledged even if is_done() is False
                logger.debug(f"Could not respond to interaction ({e}), falling back to followup")
        await ctx.followup.send(embed=embed, ephemeral=ephemeral)
    else:
        # ephemeral only applies to hybrid commands run as slash commands, ignored otherwise
        await ctx.send(embed=embed, ephemeral=ephemeral)


def check_failure_embed(error: CommandChannelError | CommandRoleError) -> Embed:
    """Build the user-facing message for a failed channel or role check."""
    if isinstance(error, CommandChannelError):
        description = f"Sorry, you can only run this command out of: {error.formatted_channel_list}"
    else:
        roles = "one of the following roles" if len(error.permitted_role_id) > 1 else "the following role"
        description = f"**Permission denied**: You need {roles} to use this command:\n{error.formatted_role_list}"
    return Embed(description=description, color=EMBED_COLOUR_ERROR)


"""
A primitive global error handler for all app commands (slash & ctx menus)

returns: the error message to the user and log
"""


class ErrorHandler:
    get_or_fetch: GetOrFetch

    def __init__(self, get_or_fetch: GetOrFetch):
        self.get_or_fetch = get_or_fetch

    async def _report_to_botspam(self, description: str, colour: int = EMBED_COLOUR_ERROR) -> None:
        try:
            spamchannel = await self.get_or_fetch.channel(CHANNEL_BOTSPAM)
            if not isinstance(spamchannel, Messageable):
                logger.error(f"Bot spam channel {CHANNEL_BOTSPAM} not found or not messageable")
                return
            await spamchannel.send(embed=Embed(description=description, color=colour))
        except DiscordException:
            logger.exception("Failed to report error to bot spam channel")

    async def on_text_command_error(self, ctx: Context[Any], error: BaseException) -> None:
        """An error handler for text (and hybrid) commands. Slash commands use `on_app_command_error`."""
        channel_id = ctx.channel.id
        user_id = ctx.author.id

        # Any message starting with a mention of the bot ends up here, don't report those
        if isinstance(error, ext_CommandNotFound):
            logger.debug(f"Unknown command `{ctx.invoked_with}` from <@{user_id}> in <#{channel_id}>")
            return

        err = unwrap_error(error)
        command_name = ctx.command.name if ctx.command else None

        logger.opt(exception=traceback_for(err)).error(
            f"Error from `{command_name}` in <#{channel_id}> called by <@{user_id}>: {err}"
        )

        if isinstance(err, SilentError):
            emoji = "🤫 SilentError"
        elif isinstance(err, AsyncioTimeoutError):
            emoji = "⏲ TimeoutError"
        else:
            emoji = "❌ Error"
        await self._report_to_botspam(
            f"{emoji} from `{command_name}` in <#{channel_id}> called by <@{user_id}>: ```{err}```"
        )

        try:
            if isinstance(err, (CommandChannelError, CommandRoleError)):
                await send_error_embed(ctx, check_failure_embed(err))

            elif isinstance(err, GenericError):
                await send_error_embed(ctx, Embed(description=f"❌ {err}", color=EMBED_COLOUR_ERROR), ephemeral=False)

            # this class receives custom error messages and displays either privately or publicly
            elif isinstance(err, CustomError):
                embed = Embed(description=f"❌ {err.message}", color=EMBED_COLOUR_ERROR)
                await send_error_embed(ctx, embed, ephemeral=err.isprivate)

            elif isinstance(err, AsyncioTimeoutError):
                embed = Embed(description=f"❌⏲ {err.message}", color=EMBED_COLOUR_ERROR)
                await send_error_embed(ctx, embed, ephemeral=err.isprivate)

            elif isinstance(err, SilentError):
                logger.info("🤫 SilentError called - error was not reported to user.")

            else:
                embed = Embed(description=f"❌ Unhandled Error: {err}", color=EMBED_COLOUR_ERROR)
                await send_error_embed(ctx, embed)

        except DiscordException:
            logger.exception("Failed to send error message to user")

    async def on_app_command_error(self, interaction: Interaction, error: AppCommandError) -> None:
        """An error handler for discord.py errors"""
        err = unwrap_error(error)

        command_name = interaction.command.name if interaction.command else None
        channel_name = getattr(interaction.channel, "name", None)
        logger.opt(exception=traceback_for(err)).error(
            f"❌ Error from {command_name} in {channel_name} called by {interaction.user.display_name}: {err}"
        )
        await self._send_interaction_error(interaction, err)

    async def on_interaction_view_error(
        self, interaction: Interaction, error: BaseException, view: BaseView, item: Item[Any] | None = None
    ) -> None:
        """
        Error handler for views and modals, replies to the user the same way as `on_app_command_error`.
        """
        err = unwrap_error(error)

        source = type(view).__name__
        if item is not None:
            source += f" item {type(item).__name__}"
        channel_name = getattr(interaction.channel, "name", None)
        logger.opt(exception=traceback_for(err)).error(
            f"❌ Error from {source} in {channel_name} used by {interaction.user.display_name}: {err}"
        )
        await self._send_interaction_error(interaction, err)

    async def _send_interaction_error(self, interaction: Interaction, err: BaseException) -> None:
        """Tell the user about an error from an interaction (app command, view or modal)."""
        try:
            if isinstance(err, (CommandChannelError, CommandRoleError)):
                await send_error_embed(interaction, check_failure_embed(err))

            # public messages are used for CCO commands
            elif isinstance(err, CustomError):
                embed = Embed(description=f"❌ {err.message}", color=EMBED_COLOUR_ERROR)
                await send_error_embed(interaction, embed, ephemeral=err.isprivate)

            elif isinstance(err, GenericError):
                await send_error_embed(interaction, Embed(description=f"❌ {err}", color=EMBED_COLOUR_ERROR))

            elif isinstance(err, AsyncioTimeoutError):
                embed = Embed(description=f"❌⏲ {err.message}", color=EMBED_COLOUR_ERROR)
                await send_error_embed(interaction, embed, ephemeral=err.isprivate)

            elif isinstance(err, SilentError):
                logger.info("🤫 SilentError called - error was not reported to user.")

            else:
                embed = Embed(description=f"❌ Unhandled Error: {err}", color=EMBED_COLOUR_ERROR)
                await send_error_embed(interaction, embed)

        except Exception:
            logger.exception("An error occurred in the error handler (lol)")

    async def on_background_error(self, error: BackgroundError) -> None:
        """An error handler for interactionless errors"""
        logger.opt(exception=traceback_for(error)).error(f"⚠ Handler received background error: {error}")
        await self._report_to_botspam(f":warning: {error.message}", EMBED_COLOUR_WARNING)

    async def on_task_loop_error(self, task_name: str, _cog: Cog, error: BaseException) -> None:
        """
        Error handler for `discord.ext.tasks` loops; logs the crash and reports it to bot spam.

        discord.py only calls this once the loop has stopped for good.

        Args:
            task_name: Name of the loop
            _cog: Cog the loop belongs to
            error: The exception raised by the loop
        """
        logger.opt(exception=error).error(
            f"Background task `{task_name}` has crashed and will not run again until manually restarted: {error!r}"
        )
        await self._report_to_botspam(
            "## :stop_sign: Background task crashed\n"
            + f"`{task_name}` has stopped and **will not run again until manually restarted**.\n"
            + f"```{error!r}```"
        )


def _error_handler_for(interaction: Interaction) -> ErrorHandler | None:
    handler = getattr(interaction.client, "error_handler", None)
    return handler if isinstance(handler, ErrorHandler) else None


class ErrorHandlingView(DiscordpyView):
    """
    A view that uses the bot's error handler.
    """

    async def on_error(self, interaction: Interaction, error: Exception, item: Item[Any], /) -> None:
        if handler := _error_handler_for(interaction):
            await handler.on_interaction_view_error(interaction, error, self, item)
        else:
            await super().on_error(interaction, error, item)


class ErrorHandlingLayoutView(DiscordpyLayoutView):
    """
    A layout view that uses the bot's error handler.
    """

    async def on_error(self, interaction: Interaction, error: Exception, item: Item[Any], /) -> None:
        if handler := _error_handler_for(interaction):
            await handler.on_interaction_view_error(interaction, error, self, item)
        else:
            await super().on_error(interaction, error, item)


class ErrorHandlingModal(DiscordpyModal):
    """
    A modal that uses the bot's error handler.
    """

    async def on_error(self, interaction: Interaction, error: Exception, /) -> None:
        if handler := _error_handler_for(interaction):
            await handler.on_interaction_view_error(interaction, error, self)
        else:
            await super().on_error(interaction, error)
