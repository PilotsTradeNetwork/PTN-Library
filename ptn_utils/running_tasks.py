import asyncio
import itertools
from collections.abc import AsyncGenerator, Mapping
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from discord import HTTPException, Interaction, Member, User, app_commands
from discord.ext import commands
from discord.utils import format_dt, utcnow

from ptn_utils.global_constants import any_council_role
from ptn_utils.logger.logger import get_logger
from ptn_utils.pagination.pagination import PaginationView

logger = get_logger("ptn_utils.running_tasks")

CANCEL_TIMEOUT = 10
MAX_ARG_DISPLAY_LENGTH = 100


@dataclass
class _OngoingTask:
    id: int
    source: Interaction | commands.Context[Any] = field(repr=False)
    label: str
    args: dict[str, Any]
    started: datetime
    task: asyncio.Task[Any] = field(repr=False)

    @property
    def user(self) -> User | Member:
        return self.source.user if isinstance(self.source, Interaction) else self.source.author

    @property
    def channel_id(self) -> int | None:
        return self.source.channel.id if self.source.channel else None


_ongoing_tasks: dict[int, _OngoingTask] = {}
_ids = itertools.count(1)
_late_notify_tasks: set[asyncio.Task[None]] = set()


def _default_label(source: Interaction | commands.Context[Any]) -> str:
    if source.command is not None:
        return f"/{source.command.qualified_name}"
    if isinstance(source, Interaction) and source.data:
        return str(source.data.get("custom_id", "unknown"))
    return "unknown"


def _default_args(source: Interaction | commands.Context[Any]) -> dict[str, Any]:
    if isinstance(source, Interaction):
        return dict(iter(source.namespace))
    if source.command is None:
        return {}
    positional = source.args[2 if source.cog else 1 :]
    return dict(zip(source.command.clean_params, [*positional, *source.kwargs.values()], strict=False))


def _track(
    source: Interaction | commands.Context[Any], label: str | None = None, args: Mapping[str, Any] | None = None
) -> _OngoingTask:
    task = asyncio.current_task()
    assert task is not None

    task = _OngoingTask(
        id=next(_ids),
        source=source,
        label=label or _default_label(source),
        args=dict(args) if args is not None else _default_args(source),
        started=utcnow(),
        task=task,
    )
    _ongoing_tasks[task.id] = task
    logger.debug(f"Tracking {task.label} as #{task.id} for {task.user.name} ({task.user.id})")
    return task


async def _notify_stopped(task: _OngoingTask, stopped_by: User | Member) -> None:
    self_stop = task.user.id == stopped_by.id
    by = "" if self_stop else f" by {stopped_by.mention}"
    msg = f"Your task {task.label} (#{task.id}) was stopped{by}."

    try:
        if isinstance(task.source, Interaction):
            if task.source.response.is_done():
                await task.source.followup.send(msg, ephemeral=True)
            else:
                await task.source.response.send_message(msg, ephemeral=True)
        else:
            await task.source.reply(msg)
        logger.info(
            f"Notified {task.user.name} ({task.user.id}) that their task {task.label} (#{task.id}) was stopped by {stopped_by.name} ({stopped_by.id})"
        )
        return
    except HTTPException as e:
        if self_stop:
            return
        logger.debug(f"Could not notify {task.user.name} ({task.user.id}) in channel ({e}), falling back to DM")

    try:
        await task.user.send(msg)
        logger.info(
            f"Notified {task.user.name} ({task.user.id}) via DM that their task {task.label} (#{task.id}) was stopped by {stopped_by.name} ({stopped_by.id})"
        )
    except HTTPException as e:
        logger.warning(
            f"Could not notify {task.user.name} ({task.user.id}) that their task {task.label} (#{task.id}) was stopped: {e}"
        )


def _notify_late_stop(done: asyncio.Task[Any], task: _OngoingTask, stopped_by: User | Member) -> None:
    """Callback for tasks that dont finish in `CANCEL_TIMEOUT` seconds to notify the user when they complete"""
    if not done.cancelled():
        logger.warning(f"Task {task.label} (#{task.id}) ignored the cancellation and completed normally")
        return
    logger.info(f"Task {task.label} (#{task.id}) stopped after exceeding the cancellation timeout")
    notify = asyncio.create_task(_notify_stopped(task, stopped_by))
    _late_notify_tasks.add(notify)  # Keep referance so it isnt garbage collected
    notify.add_done_callback(_late_notify_tasks.discard)


@asynccontextmanager
async def track_task(
    source: Interaction | commands.Context[Any], label: str | None = None, args: Mapping[str, Any] | None = None
) -> AsyncGenerator[_OngoingTask]:
    """
    Track the wrapped block of code as a task so it is listed in /running_tasks and can be stopped.

    Args:
        source: The Interaction or Context that started the task.
        label: Task label, defaults to the command name or components custom_id.
        args: Arguments to display in the running commands list, defaults to the commands arguments.

    Note:
        Stopping the task from /running_tasks raises `asyncio.CancelledError` inside the wrapped block.
        If the task needs cleanup, catch `asyncio.CancelledError`, do the cleanup, then re-raise it.
        Without reraising the task will continue execution.
        Cleanup should finish within max 10s.

    Example:
        ```python
        async with track_task(interaction):
            try:
                await do_long_work()
            except asyncio.CancelledError:
                await undo_partial_work()
                raise
        ```
    """
    task = _track(source, label, args)
    try:
        yield task
    finally:
        _ = _ongoing_tasks.pop(task.id, None)
        logger.debug(f"Stopped tracking {task.label} (#{task.id})")


async def _track_slash_command(interaction: Interaction) -> bool:
    task = _track(interaction)
    task.task.add_done_callback(lambda _: _ongoing_tasks.pop(task.id, None))
    return True


long_running = app_commands.check(_track_slash_command)
"""
Decorator to mark a `app_commands.command` as long running, so it is listed in /running_tasks and can be stopped.

Note:
    Stopping the command from /running_tasks raises `asyncio.CancelledError` inside it.
    If the command needs cleanup, catch `asyncio.CancelledError`, do the cleanup, then re-raise it.
    Without reraising the command will continue execution.
    Cleanup should finish within max 10s.

Example:
    ```python
    @app_commands.command(name="long_command", description="A long running command")
    @long_running
    async def long_command(self, interaction: Interaction) -> None:
        await interaction.response.defer()
        try:
            await do_long_work()
        except asyncio.CancelledError:
            await undo_partial_work()
            raise
        await interaction.followup.send("Done.")
    ```
"""


class RunningTasksView(PaginationView):
    def __init__(self, owner: Member | None):
        self.page_task_ids: list[int] = []
        super().__init__(
            title="Running Tasks",
            content=self._build_content(),
            owner=owner,
            ephemeral=True,
            buttons_text="Stop",
            buttons_callback=self._stop_task,
            page_length=5,
        )

    def _build_content(self) -> list[tuple[str, str]]:
        tasks = list(_ongoing_tasks.values())
        tasks.sort(key=lambda cmd: cmd.started)
        self.page_task_ids = [
            task.id for task in tasks
        ]  # Store the task_ids to match when the user clicks the stop button
        return [self._build_entry(task) for task in tasks]

    def _build_entry(self, task: _OngoingTask) -> tuple[str, str]:
        title = f"{task.label} - {task.user.mention}"

        lines = []
        for name, value in task.args.items():
            arg_value = str(getattr(value, "mention", value))
            if len(arg_value) > MAX_ARG_DISPLAY_LENGTH:
                arg_value = arg_value[: MAX_ARG_DISPLAY_LENGTH - 3] + "..."
            lines.append(f"{name}: {arg_value}")

        if not lines:
            lines.append("*No arguments*")

        where = f" in <#{task.channel_id}>" if task.channel_id else ""
        lines.append(f"-# Started {format_dt(task.started, 'R')}{where}")

        return title, "\n".join(lines)

    async def _stop_task(self, _view: Any, interaction: Interaction, _title: str, index: int):
        task_id = self.page_task_ids[index]
        task = _ongoing_tasks.get(task_id)

        if task is None:
            await interaction.response.send_message("That task has already completed or been stopped.", ephemeral=True)
            await self.refresh_page(self._build_content())
            return

        logger.info(
            f"{interaction.user.name} ({interaction.user.id}) requested to stop task {task.label} (#{task_id}) run by {task.user.name} ({task.user.id})"
        )

        await interaction.response.defer()

        task.task.cancel()

        _, pending = await asyncio.wait({task.task}, timeout=CANCEL_TIMEOUT)

        if pending:
            logger.warning(
                f"Task {task.label} (#{task_id}) did not stop within {CANCEL_TIMEOUT}s after cancellation request"
            )
            await interaction.followup.send(
                f"Task {task.label} (#{task_id}) did not stop within {CANCEL_TIMEOUT}s after cancellation request.",
                ephemeral=True,
            )
            stopped_by = interaction.user
            task.task.add_done_callback(lambda t: _notify_late_stop(t, task, stopped_by))
        elif task.task.cancelled():
            logger.info(f"Task {task.label} (#{task_id}) stopped after cancellation request.")
            await interaction.followup.send(f"Task {task.label} (#{task_id}) was cancelled.", ephemeral=True)
            await _notify_stopped(task, interaction.user)
        else:
            logger.warning(f"Task {task.label} (#{task_id}) ignored the cancellation and completed normally")
            await interaction.followup.send(
                f"Task {task.label} (#{task_id}) ignored the cancellation and completed.", ephemeral=True
            )

        await self.refresh_page(self._build_content())


class RunningTasks(commands.Cog):
    @app_commands.command(name="running_tasks", description="List the currently running tasks")
    @app_commands.checks.has_any_role(*any_council_role)
    async def list_running_tasks(self, interaction: Interaction) -> None:
        logger.info(f"{interaction.user.name} ({interaction.user.id}) listed {len(_ongoing_tasks)} running tasks")

        view = RunningTasksView(owner=interaction.user if isinstance(interaction.user, Member) else None)
        await interaction.response.send_message(view=view, ephemeral=True)
        view.message = await interaction.original_response()
