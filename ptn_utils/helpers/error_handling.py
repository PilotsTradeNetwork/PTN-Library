import traceback
from io import BytesIO
from typing import override

from discord import AllowedMentions, Embed, File, HTTPException, Interaction
from discord.abc import Messageable
from discord.app_commands import AppCommandError
from discord.app_commands.errors import CheckFailure as app_CheckFailure
from discord.app_commands.errors import CommandInvokeError as app_CommandInvokeError
from discord.ext.commands import Bot, Cog, Context
from discord.ext.commands.errors import CheckFailure as ext_CheckFailure
from discord.ext.commands.errors import CommandInvokeError as ext_CommandInvokeError
from discord.ext.commands.errors import CommandNotFound as ext_CommandNotFound
from discord.ext.commands.errors import CommandOnCooldown as ext_CommandOnCooldown
from discord.ext.commands.errors import HybridCommandError, UserInputError
from discord.ui import Container, Item, TextDisplay
from discord.ui import File as FileComponent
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
    SilentError,
)
from ptn_utils.get_or_fetch import GetOrFetch
from ptn_utils.global_constants import CHANNEL_BOTSPAM, EMBED_COLOUR_ERROR
from ptn_utils.logger.logger import get_logger

logger = get_logger("ptn_utils.helpers.ErrorHandler")

# Errors we raise on purpose to show the user a message. Logged without a traceback unless they wrap a cause.
EXPECTED_ERRORS = (CustomError, AsyncioTimeoutError, SilentError, BackgroundError)
# discord.py's own errors caused by the user (missing role, cooldown, bad argument), their text is safe to show
USER_ERRORS = (app_CheckFailure, ext_CheckFailure, ext_CommandOnCooldown, UserInputError)

# Embed descriptions are capped at 4096 characters, leave room for the surrounding text
MAX_ERROR_LENGTH = 3500


def truncate_error_message(message: object) -> str:
    """Truncate a message to fit within the maximum error length."""
    text = str(message)
    if len(text) > MAX_ERROR_LENGTH:
        text = f"{text[: MAX_ERROR_LENGTH - 3]}..."
    return text


def format_error_block(error: object) -> str:
    """Put an error or its message in a code block, truncated to fit an embed and unable to close the block early."""
    text = (str(error) or repr(error)).replace("``", "`\u200b`")  # Zero width spaces to not break code block
    return f"```\n{truncate_error_message(text)}```"


def format_error_details(error: BaseException) -> str:
    """Code block with an error's class and full message. For bot spam only."""
    return format_error_block(f"{type(error).__name__}: {error}")


def traceback_file(error: BaseException) -> File:
    """Text file with an error's full traceback, including its causes. For bot spam only."""
    text = "".join(traceback.format_exception(error))
    return File(BytesIO(text.encode(errors="replace")), filename="traceback.txt")


def unwrap_error(error: BaseException) -> BaseException:
    """discord.py wraps exceptions raised inside commands; return the original so our custom errors are recognised.

    Hybrid commands wrap twice (HybridCommandError -> CommandInvokeError -> original).
    """
    while isinstance(error, (app_CommandInvokeError, ext_CommandInvokeError, HybridCommandError)):
        error = error.original
    return error


def traceback_for(error: BaseException) -> BaseException | None:
    """Return the exception to log a traceback for, or None for plain user-facing errors.

    Expected errors raised on their own (validation messages etc.) and user errors (failed checks, cooldowns, etc.) are
    logged without a traceback. If an expected error wraps an underlying exception (`raise CustomError(...) from e`),
    the traceback is logged, including the cause.
    """
    if isinstance(error, USER_ERRORS):
        return None
    if isinstance(error, EXPECTED_ERRORS) and error.__cause__ is None:
        return None
    return error


async def send_error_embed(ctx: Interaction | Context[Bot], embed: Embed, ephemeral: bool = True) -> None:
    """Reply to an interaction (responding or following up as appropriate) or a text command context."""
    if isinstance(ctx, Interaction):
        if not ctx.response.is_done():
            try:
                await ctx.response.send_message(embed=embed, ephemeral=ephemeral)
                return
            except HTTPException as e:
                # Discord may already consider the interaction acknowledged even if is_done() is False
                logger.debug(f"Could not respond to interaction, falling back to followup: {e}")
        await ctx.followup.send(embed=embed, ephemeral=ephemeral)
    else:
        # ephemeral only applies to hybrid commands run as slash commands, ignored otherwise
        await ctx.send(embed=embed, ephemeral=ephemeral)


def error_embed(title: str, message: object) -> Embed:
    """Build an error embed with a plain text description."""
    return Embed(title=title, description=truncate_error_message(message), color=EMBED_COLOUR_ERROR)


def user_error_embed(err: BaseException) -> tuple[Embed, bool]:
    """Build the embed shown to the user for an error, and whether it should be ephemeral."""
    if isinstance(err, CommandChannelError):
        message = f"Sorry, you can only run this command out of: {err.formatted_channel_list}"
        return error_embed("❌ Wrong channel", message), True

    if isinstance(err, CommandRoleError):
        roles = "one of the following roles" if len(err.permitted_role_id) > 1 else "the following role"
        message = f"You need {roles} to use this command:\n{err.formatted_role_list}"
        return error_embed("🔒 Permission denied", message), True

    if isinstance(err, CustomError):
        return error_embed("❌ Error", err.message), err.isprivate

    if isinstance(err, AsyncioTimeoutError):
        return error_embed("⏲ Timed out", err.message), err.isprivate

    if isinstance(err, USER_ERRORS):
        return error_embed("❌ Error", err), True

    message = "Something went wrong, please try again. If it still doesn't work, ask for help."
    return error_embed("❌ Unexpected Error", message), True


def botspam_error_text(
    err: BaseException, ctx: Interaction | Context[Bot], source_type: str, source: str
) -> tuple[str, str]:
    """Build the title and text of the bot spam report for an error. Unhandled errors include the full error."""
    if isinstance(err, CustomError):
        title, message = "❌ CustomError", truncate_error_message(err.message)
    elif isinstance(err, AsyncioTimeoutError):
        title, message = "⏲ Timed out", truncate_error_message(err.message)
    elif isinstance(err, SilentError):
        title, message = "🤫 SilentError", truncate_error_message(err)
    else:
        title, message = f"❌ Unhandled {type(err).__name__}", format_error_details(err)

    if isinstance(ctx, Interaction):
        channel_id, user_id = ctx.channel_id, ctx.user.id
    else:
        channel_id, user_id = ctx.channel.id, ctx.author.id
    details = f"**{source_type}:** `{source}`\n**Channel:** <#{channel_id}>\n**User:** <@{user_id}>"
    return title, f"{message}\n{details}"


def botspam_view(title: str, text: str, file: File | None = None) -> DiscordpyLayoutView:
    """Lay out a bot spam components message report."""
    container = Container[DiscordpyLayoutView](TextDisplay(f"### {title}\n{text}"), accent_colour=EMBED_COLOUR_ERROR)
    if file is not None:
        container.add_item(FileComponent(file))
    return DiscordpyLayoutView(timeout=None).add_item(container)


"""
A primitive global error handler for all app commands (slash & ctx menus)

returns: the error message to the user and log
"""


class ErrorHandler:
    get_or_fetch: GetOrFetch

    def __init__(self, get_or_fetch: GetOrFetch):
        self.get_or_fetch = get_or_fetch

    async def _report_to_botspam(self, title: str, text: str, traceback_from: BaseException | None = None) -> None:
        """Send a report to bot spam, attaching the traceback of `traceback_from` if given."""
        no_pings = AllowedMentions.none()  # component embeds don't stop pings
        try:
            spamchannel = await self.get_or_fetch.channel(CHANNEL_BOTSPAM)
            if not isinstance(spamchannel, Messageable):
                logger.error(f"Bot spam channel {CHANNEL_BOTSPAM} not found or not messageable")
                return
            if traceback_from is not None:
                try:
                    file = traceback_file(traceback_from)
                    await spamchannel.send(view=botspam_view(title, text, file), file=file, allowed_mentions=no_pings)
                    return
                except HTTPException as e:
                    logger.warning(f"Could not attach traceback to bot spam report, sending without it: {e}")
            await spamchannel.send(view=botspam_view(title, text), allowed_mentions=no_pings)
        except Exception:
            logger.exception("Failed to report error to bot spam channel")

    async def _report_error(
        self, ctx: Interaction | Context[Bot], err: BaseException, source_type: str, source: str
    ) -> None:
        """Tell the user about an error, then report it to bot spam (except for user errors)."""
        if isinstance(err, SilentError):
            logger.info("🤫 SilentError called - error was not reported to user.")
        else:
            try:
                embed, ephemeral = user_error_embed(err)
                await send_error_embed(ctx, embed, ephemeral=ephemeral)
            except Exception:
                logger.exception("Failed to send error message to user")

        if not isinstance(err, USER_ERRORS):
            title, text = botspam_error_text(err, ctx, source_type, source)
            await self._report_to_botspam(title, text, traceback_from=traceback_for(err))

    async def on_text_command_error(self, ctx: Context[Bot], error: BaseException) -> None:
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
        await self._report_error(ctx, err, "Text Command", str(command_name))

    async def on_app_command_error(self, interaction: Interaction, error: AppCommandError) -> None:
        """An error handler for discord.py errors"""
        err = unwrap_error(error)

        command_name = interaction.command.name if interaction.command else None
        channel_name = getattr(interaction.channel, "name", None)
        logger.opt(exception=traceback_for(err)).error(
            f"❌ Error from {command_name} in {channel_name} called by {interaction.user.display_name}: {err}"
        )
        await self._report_error(interaction, err, "Command", str(command_name))

    async def on_interaction_view_error(
        self, interaction: Interaction, error: BaseException, view: BaseView, item: Item[BaseView] | None = None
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
        await self._report_error(interaction, err, "View", source)

    async def on_background_error(self, error: BackgroundError) -> None:
        """An error handler for interactionless errors"""
        logger.opt(exception=traceback_for(error)).error(f"⚠ Handler received background error: {error}")
        has_traceback = error.__traceback__ is not None or error.__cause__ is not None
        await self._report_to_botspam(
            "❌ Background error", format_error_block(error.message), traceback_from=error if has_traceback else None
        )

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
            "🛑 Background task crashed",
            f"`{task_name}` has stopped and **will not run again until manually restarted**.\n"
            + format_error_details(error),
            traceback_from=error,
        )


def _error_handler_for(interaction: Interaction) -> ErrorHandler | None:
    handler = getattr(interaction.client, "error_handler", None)
    return handler if isinstance(handler, ErrorHandler) else None


class ErrorHandlingView(DiscordpyView):
    """
    A view that uses the bot's error handler.
    """

    @override
    async def on_error(self, interaction: Interaction, error: Exception, item: Item[DiscordpyView], /) -> None:
        if handler := _error_handler_for(interaction):
            await handler.on_interaction_view_error(interaction, error, self, item)
        else:
            await super().on_error(interaction, error, item)


class ErrorHandlingLayoutView(DiscordpyLayoutView):
    """
    A layout view that uses the bot's error handler.
    """

    @override
    async def on_error(self, interaction: Interaction, error: Exception, item: Item[DiscordpyLayoutView], /) -> None:
        if handler := _error_handler_for(interaction):
            await handler.on_interaction_view_error(interaction, error, self, item)
        else:
            await super().on_error(interaction, error, item)


class ErrorHandlingModal(DiscordpyModal):
    """
    A modal that uses the bot's error handler.
    """

    @override
    async def on_error(self, interaction: Interaction, error: Exception, /) -> None:
        if handler := _error_handler_for(interaction):
            await handler.on_interaction_view_error(interaction, error, self)
        else:
            await super().on_error(interaction, error)
