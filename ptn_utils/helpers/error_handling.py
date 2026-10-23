from typing import Any

from discord import DiscordException, Embed, Interaction
from discord.abc import Messageable
from discord.app_commands import AppCommandError, CheckFailure
from discord.app_commands.errors import CommandInvokeError as app_CommandInvokeError
from discord.ext.commands.errors import CommandInvokeError as ext_CommandInvokeError
from discord.ext.commands import Context
from ptn_utils.get_or_fetch import GetOrFetch
from ptn_utils.global_constants import CHANNEL_BOTSPAM, EMBED_COLOUR_ERROR, EMBED_COLOUR_WARNING
from ptn_utils.logger.logger import get_logger
from ptn_utils.classes.ErrorClasses import (
    BackgroundError,
    CommandChannelError,
    CommandRoleError,
    SilentError,
    AsyncioTimeoutError,
    GenericError,
    CustomError,
)

logger = get_logger("ptn_utils.helpers.ErrorHandler")

# Errors we raise on purpose to show the user a message. Logged without a traceback unless they wrap a cause.
EXPECTED_ERRORS = (CustomError, GenericError, AsyncioTimeoutError, SilentError, BackgroundError)


def unwrap_error(error: BaseException) -> BaseException:
    """discord.py wraps exceptions raised inside commands; return the original so our custom errors are recognised."""
    if isinstance(error, (app_CommandInvokeError, ext_CommandInvokeError)):
        return error.original
    return error


def traceback_for(error: BaseException) -> BaseException | None:
    """Return the exception to log a traceback for, or None for plain user-facing errors.

    Expected errors raised on their own (validation messages etc.) and permission/channel check failures are logged
    without a traceback. If an expected error wraps an underlying exception (`raise CustomError(...) from e`), the
    traceback is logged, including the cause.
    """
    if isinstance(error, CheckFailure):
        return None
    if isinstance(error, EXPECTED_ERRORS) and error.__cause__ is None:
        return None
    return error


async def send_error_embed(ctx: Interaction | Context[Any], embed: Embed, ephemeral: bool = True) -> None:
    """Reply to an interaction (responding or following up as appropriate) or a text command context."""
    if isinstance(ctx, Interaction):
        if ctx.response.is_done():
            await ctx.followup.send(embed=embed, ephemeral=ephemeral)
        else:
            await ctx.response.send_message(embed=embed, ephemeral=ephemeral)
    else:
        await ctx.send(embed=embed)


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

    async def on_generic_error(self, ctx: Interaction | Context[Any], error: BaseException) -> None:
        """An error handler for our custom errors. Also registered as the text command error listener."""
        err = unwrap_error(error)

        command_name = ctx.command.name if ctx.command else None
        channel_id = ctx.channel.id if ctx.channel else None
        user_id = ctx.user.id if isinstance(ctx, Interaction) else ctx.author.id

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
            if isinstance(err, GenericError):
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
                logger.error(f"❌ Error {err} was not caught by on_generic_error")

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

        try:
            if isinstance(err, CommandChannelError):
                embed = Embed(
                    description=f"Sorry, you can only run this command out of: {err.formatted_channel_list}",
                    color=EMBED_COLOUR_ERROR,
                )
                await send_error_embed(interaction, embed)

            elif isinstance(err, CommandRoleError):
                if len(err.permitted_role_id) > 1:
                    description = f"**Permission denied**: You need one of the following roles to use this command:\n{err.formatted_role_list}"
                else:
                    description = f"**Permission denied**: You need the following role to use this command:\n{err.formatted_role_list}"
                await send_error_embed(interaction, Embed(description=description, color=EMBED_COLOUR_ERROR))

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
